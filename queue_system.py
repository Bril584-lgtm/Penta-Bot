# -*- coding: utf-8 -*-
"""Native join/leave queue for "X mans" channels (e.g. 4mans = 2v2, 6mans = 3v3),
with MMR-based team balancing and rating tracking — feature parity with the
3rd-party "Private 6 Mans" bot.

Admin: /setupqueue <channel> <size>   — size = total players (must be even)
Players: a persistent "Join Queue" / "Leave Queue" panel in the channel.
When the queue fills, players are split into two MMR-balanced teams (snake
draft by rating) and a "Match Found" message posts with Team 1 Won / Team 2
Won buttons. Whichever side reports updates both teams' Elo ratings and
win/loss records. /leaderboard and /rank expose the tracked stats.
Idle players (30+ min with no join/leave activity) are swept out
automatically, same as the old third-party bot's behavior.
"""

import json
import os
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from statepath import save_json, set_aside, state_file
from ticket_system import is_staff, staff_mentions

STATE_FILE = state_file("queue_state.json")
INACTIVITY_SECONDS = 30 * 60
SWEEP_INTERVAL_SECONDS = 120

BRAND_COLOR = 0x5865F2
DEFAULT_RATING = 1000
K_FACTOR = 32

# Self-seeded on startup if missing (same reasoning as vc.py's LEGACY_HUBS):
# neither channel had a *working* native queue bot in #queue - 4mans had none
# at all, 6mans ran a 3rd-party bot with no MMR tied into this bot's stats.
DEFAULT_QUEUES = {
    1552327421309747261: 4,  # 4mans #queue -> 2v2
    1514433770390949918: 6,  # 6mans #queue -> 3v3
    1586193930951594095: 2,  # 2mans #queue -> 1v1
    # new server
    1586952764569944186: 4,  # 4mans-queue -> 2v2
    1586952765740159167: 6,  # 6mans-queue -> 3v3
    1586952763412054187: 2,  # 2mans-queue -> 1v1
}

# Interest/ping roles - pinged when a queue starts from empty, and
# auto-granted to anyone who joins that queue so the role's membership
# reflects who's actually active (also selectable at onboarding).
QUEUE_ROLES = {
    1552327421309747261: 1565825954897461399,  # 4mans #queue -> "Penta - 4 mans"
    1514433770390949918: 1518303502709817584,  # 6mans #queue -> "Penta - 6 mans"
    1586193930951594095: 1586197891641249802,  # 2mans #queue -> "Penta - 2 mans"
    # new server
    1586952764569944186: 1586952553252388915,  # 4mans-queue -> "4 Mans"
    1586952765740159167: 1586952555416518656,  # 6mans-queue -> "6 Mans"
    1586952763412054187: 1586952552170397817,  # 2mans-queue -> "2 Mans"
}


def _expected(rating: float, opponent_rating: float) -> float:
    return 1 / (1 + 10 ** ((opponent_rating - rating) / 400))


def _balance_teams(player_ids: list[str], ratings: dict[str, int]):
    """Snake draft by rating: highest and lowest pair up for a balanced split."""
    ordered = sorted(player_ids, key=lambda u: ratings[u], reverse=True)
    team_a, team_b = [], []
    for i, uid in enumerate(ordered):
        round_num, pos = i // 2, i % 2
        team_idx = pos if round_num % 2 == 0 else 1 - pos
        (team_a if team_idx == 0 else team_b).append(uid)
    return team_a, team_b


class QueuePanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Join Queue", style=discord.ButtonStyle.success,
                       emoji="✅", custom_id="queue_join_button")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog: "QueueSystem" = interaction.client.get_cog("QueueSystem")
        await cog.handle_join(interaction)

    @discord.ui.button(label="Leave Queue", style=discord.ButtonStyle.secondary,
                       emoji="\U0001F6AA", custom_id="queue_leave_button")
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog: "QueueSystem" = interaction.client.get_cog("QueueSystem")
        await cog.handle_leave(interaction)


class MatchResultView(discord.ui.View):
    """Per-match report buttons, requiring a majority of the match's players
    to agree before a result is applied (so one player can't just claim a
    win). Lives only as long as the bot process does, same as the other
    confirm-style views in this codebase (moderation.py, ticket_system.py) -
    a redeploy mid-vote needs the result re-created by staff, an acceptable
    edge case for a casual scrim queue."""

    def __init__(self, cog: "QueueSystem", team_a: list[str], team_b: list[str],
                team_a_lines: str, team_b_lines: str):
        super().__init__(timeout=None)
        self.cog = cog
        self.team_a = team_a
        self.team_b = team_b
        self.team_a_lines = team_a_lines
        self.team_b_lines = team_b_lines
        self.votes: dict[str, str] = {}  # uid -> "a" | "b"
        self.total_players = len(team_a) + len(team_b)
        self.majority = self.total_players // 2 + 1
        self.finalized = False

    def _status_text(self) -> str:
        a_votes = sum(1 for v in self.votes.values() if v == "a")
        b_votes = sum(1 for v in self.votes.values() if v == "b")
        return (f"Votes — Team 1: **{a_votes}**, Team 2: **{b_votes}** "
                f"(needs **{self.majority}**/{self.total_players} to confirm)")

    def _base_embed(self) -> discord.Embed:
        return discord.Embed(
            title="\U0001F3C6 Match Found!",
            description=(
                f"**Team 1**\n{self.team_a_lines}\n\n"
                f"**Team 2**\n{self.team_b_lines}\n\n"
                "Head into **➕ Create VC** in this category to get a voice channel for your side.\n"
                "Players in this match (or staff) vote below once it's done — "
                f"{self._status_text()}"
            ),
            color=0x2ECC71,
        )

    async def _eligible(self, interaction: discord.Interaction) -> bool:
        if is_staff(interaction.user):
            return True
        if interaction.user.id in {int(u) for u in self.team_a + self.team_b}:
            return True
        await interaction.response.send_message(
            "Only players in this match (or staff) can vote on the result.", ephemeral=True)
        return False

    async def _finalize(self, interaction: discord.Interaction, winner: str):
        self.finalized = True
        deltas = self.cog.apply_result(self.team_a, self.team_b, winner)
        for child in self.children:
            child.disabled = True
        self.stop()

        def fmt(team, won):
            lines = []
            for uid in team:
                d = deltas[uid]
                sign = f"+{d}" if d >= 0 else str(d)
                lines.append(f"<@{uid}> ({sign})")
            return ("\U0001F3C6 " if won else "") + "  ".join(lines)

        embed = discord.Embed(
            title="\U0001F3C6 Match Result — Confirmed",
            description=(
                f"**Team 1** {fmt(self.team_a, winner == 'a')}\n"
                f"**Team 2** {fmt(self.team_b, winner == 'b')}\n\n"
                f"Confirmed by majority vote ({self.majority}/{self.total_players})."
            ),
            color=0x2ECC71,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    async def _dispute(self, interaction: discord.Interaction):
        self.finalized = True
        for child in self.children:
            child.disabled = True
        self.stop()
        embed = discord.Embed(
            title="⚠️ Match Result Disputed",
            description=(
                "Everyone voted but the result was split evenly — no automatic result. "
                "Please open a **Match Dispute / Appeal** ticket so staff can sort it out."
            ),
            color=0xE74C3C,
        )
        await interaction.response.edit_message(embed=embed, view=self)
        try:
            await interaction.channel.send(f"{staff_mentions(interaction.guild)} — match result dispute above needs a look.")
        except discord.HTTPException:
            pass

    async def _vote(self, interaction: discord.Interaction, choice: str):
        if self.finalized:
            await interaction.response.send_message("This match's result is already settled.", ephemeral=True)
            return
        if not await self._eligible(interaction):
            return
        self.votes[str(interaction.user.id)] = choice
        a_votes = sum(1 for v in self.votes.values() if v == "a")
        b_votes = sum(1 for v in self.votes.values() if v == "b")
        if a_votes >= self.majority:
            await self._finalize(interaction, "a")
            return
        if b_votes >= self.majority:
            await self._finalize(interaction, "b")
            return
        if len(self.votes) >= self.total_players and a_votes != b_votes:
            await self._finalize(interaction, "a" if a_votes > b_votes else "b")
            return
        if len(self.votes) >= self.total_players:
            await self._dispute(interaction)
            return
        await interaction.response.edit_message(embed=self._base_embed(), view=self)

    @discord.ui.button(label="Team 1 Won", style=discord.ButtonStyle.success)
    async def team_a_won(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._vote(interaction, "a")

    @discord.ui.button(label="Team 2 Won", style=discord.ButtonStyle.primary)
    async def team_b_won(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._vote(interaction, "b")


class QueueSystem(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.state = self._load_state()
        self._seed_default_queues()
        self.sweep_inactive.start()

    def cog_unload(self):
        self.sweep_inactive.cancel()

    def _seed_default_queues(self):
        changed = False
        for cid, size in DEFAULT_QUEUES.items():
            if str(cid) not in self.state["channels"]:
                self.state["channels"][str(cid)] = {
                    "size": size, "members": [], "joined_at": {}, "panel_message_id": None}
                changed = True
                print(f"[queue] seeded default queue for channel {cid} (size {size})")
        if changed:
            self._save_state()

    @commands.Cog.listener()
    async def on_ready(self):
        """Make sure every registered queue channel has a live panel message."""
        for cid, cfg in list(self.state["channels"].items()):
            channel = self.bot.get_channel(int(cid))
            if channel:
                await self._refresh_panel(channel, cfg)

    # ── state ────────────────────────────────────────────────────────────────

    def _load_state(self) -> dict:
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    data.setdefault("channels", {})
                    data.setdefault("players", {})
                    return data
            except ValueError as e:
                # Never overwrite a damaged file: it holds everyone's MMR.
                kept = set_aside(STATE_FILE)
                print(f"[queue] State file unreadable, kept as {kept}, starting fresh: {e}")
        return {"channels": {}, "players": {}}

    def _save_state(self):
        save_json(STATE_FILE, self.state)

    def _cfg(self, channel_id: int) -> dict | None:
        return self.state["channels"].get(str(channel_id))

    # ── player stats ─────────────────────────────────────────────────────────

    def _player(self, uid: str) -> dict:
        return self.state["players"].setdefault(
            uid, {"rating": DEFAULT_RATING, "wins": 0, "losses": 0, "games": 0})

    def rating_of(self, uid: str) -> int:
        return self._player(uid)["rating"]

    def apply_result(self, team_a: list[str], team_b: list[str], winner: str) -> dict:
        ratings = {uid: self.rating_of(uid) for uid in team_a + team_b}
        avg_a = sum(ratings[u] for u in team_a) / len(team_a)
        avg_b = sum(ratings[u] for u in team_b) / len(team_b)
        deltas = {}
        for uid in team_a:
            actual = 1.0 if winner == "a" else 0.0
            deltas[uid] = round(K_FACTOR * (actual - _expected(ratings[uid], avg_b)))
        for uid in team_b:
            actual = 1.0 if winner == "b" else 0.0
            deltas[uid] = round(K_FACTOR * (actual - _expected(ratings[uid], avg_a)))
        for uid, delta in deltas.items():
            p = self._player(uid)
            p["rating"] += delta
            p["games"] += 1
            won = (uid in team_a and winner == "a") or (uid in team_b and winner == "b")
            p["wins" if won else "losses"] += 1
        self._save_state()
        return deltas

    # ── panel rendering ──────────────────────────────────────────────────────

    def _panel_embed(self, cfg: dict) -> discord.Embed:
        size = cfg["size"]
        members = cfg["members"]
        lines = "\n".join(f"<@{uid}> — {self.rating_of(uid)}" for uid in members) \
            if members else "*nobody yet — be the first!*"
        embed = discord.Embed(
            title=f"\U0001F3AE Queue — {len(members)}/{size}",
            description=lines, color=BRAND_COLOR)
        embed.set_footer(text=f"{size // 2}v{size // 2} — auto-pops when full, MMR-balanced teams. "
                              f"Idle 30+ min = auto-removed.")
        return embed

    async def _refresh_panel(self, channel: discord.TextChannel, cfg: dict):
        msg = None
        if cfg.get("panel_message_id"):
            try:
                msg = await channel.fetch_message(cfg["panel_message_id"])
            except discord.NotFound:
                msg = None
        if msg:
            await msg.edit(embed=self._panel_embed(cfg))
        else:
            msg = await channel.send(embed=self._panel_embed(cfg), view=QueuePanelView())
            cfg["panel_message_id"] = msg.id
            self._save_state()

    # ── join/leave/pop ───────────────────────────────────────────────────────

    async def _ensure_role(self, member: discord.Member, channel_id: int):
        role_id = QUEUE_ROLES.get(channel_id)
        if not role_id:
            return
        role = member.guild.get_role(role_id)
        if role and role not in member.roles:
            try:
                await member.add_roles(role, reason="Joined this queue")
            except discord.Forbidden:
                pass

    async def handle_join(self, interaction: discord.Interaction):
        cfg = self._cfg(interaction.channel_id)
        if not cfg:
            await interaction.response.send_message(
                "This channel isn't set up as a queue.", ephemeral=True)
            return
        uid = str(interaction.user.id)
        if uid in cfg["members"]:
            await interaction.response.send_message("You're already in the queue.", ephemeral=True)
            return
        was_empty = len(cfg["members"]) == 0
        cfg["members"].append(uid)
        cfg["joined_at"][uid] = time.time()
        self._player(uid)  # make sure they have a rating entry
        self._save_state()
        await interaction.response.defer()
        await self._ensure_role(interaction.user, interaction.channel_id)

        if was_empty:
            role_id = QUEUE_ROLES.get(interaction.channel_id)
            ping = f"<@&{role_id}> — " if role_id else ""
            await interaction.channel.send(
                f"{ping}{interaction.user.mention} started a new queue! ({len(cfg['members'])}/{cfg['size']})")
        else:
            await interaction.channel.send(
                f"{interaction.user.mention} joined the queue! ({len(cfg['members'])}/{cfg['size']})")

        await self._refresh_panel(interaction.channel, cfg)
        if len(cfg["members"]) >= cfg["size"]:
            await self._pop(interaction.channel, cfg)

    async def handle_leave(self, interaction: discord.Interaction):
        cfg = self._cfg(interaction.channel_id)
        if not cfg:
            await interaction.response.send_message(
                "This channel isn't set up as a queue.", ephemeral=True)
            return
        uid = str(interaction.user.id)
        if uid not in cfg["members"]:
            await interaction.response.send_message("You're not in the queue.", ephemeral=True)
            return
        cfg["members"].remove(uid)
        cfg["joined_at"].pop(uid, None)
        self._save_state()
        await interaction.response.defer()
        await interaction.channel.send(
            f"{interaction.user.mention} left the queue. ({len(cfg['members'])}/{cfg['size']})")
        await self._refresh_panel(interaction.channel, cfg)

    async def _pop(self, channel: discord.TextChannel, cfg: dict):
        players = cfg["members"][: cfg["size"]]
        cfg["members"] = cfg["members"][cfg["size"]:]
        for uid in players:
            cfg["joined_at"].pop(uid, None)
        self._save_state()

        ratings = {uid: self.rating_of(uid) for uid in players}
        team_a, team_b = _balance_teams(players, ratings)

        def fmt(team):
            return "\n".join(f"<@{u}> — {ratings[u]} MMR" for u in team)

        team_a_lines, team_b_lines = fmt(team_a), fmt(team_b)
        view = MatchResultView(self, team_a, team_b, team_a_lines, team_b_lines)
        await channel.send(embed=view._base_embed(), view=view)
        await self._refresh_panel(channel, cfg)

    # ── inactivity sweep ─────────────────────────────────────────────────────

    @tasks.loop(seconds=SWEEP_INTERVAL_SECONDS)
    async def sweep_inactive(self):
        now = time.time()
        for cid, cfg in list(self.state["channels"].items()):
            stale = [uid for uid, ts in cfg["joined_at"].items() if now - ts > INACTIVITY_SECONDS]
            if not stale:
                continue
            channel = self.bot.get_channel(int(cid))
            for uid in stale:
                if uid in cfg["members"]:
                    cfg["members"].remove(uid)
                cfg["joined_at"].pop(uid, None)
            self._save_state()
            if channel:
                mentions = " ".join(f"<@{u}>" for u in stale)
                embed = discord.Embed(
                    description=f"Removed from the queue after inactivity: {mentions}",
                    color=0x95A5A6)
                await channel.send(embed=embed)
                await self._refresh_panel(channel, cfg)

    @sweep_inactive.before_loop
    async def before_sweep(self):
        await self.bot.wait_until_ready()

    # ── stats commands ───────────────────────────────────────────────────────

    @app_commands.command(name="rank", description="Show queue MMR and record for yourself or someone else")
    @app_commands.describe(user="Whose rank to show (default: you)")
    async def rank(self, interaction: discord.Interaction, user: discord.Member | None = None):
        target = user or interaction.user
        p = self._player(str(target.id))
        embed = discord.Embed(
            title=f"\U0001F3AE {target.display_name}'s Queue Rank",
            color=BRAND_COLOR,
        )
        embed.add_field(name="MMR", value=str(p["rating"]))
        embed.add_field(name="Record", value=f"{p['wins']}W – {p['losses']}L")
        embed.add_field(name="Games Played", value=str(p["games"]))
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="leaderboard", description="Top queue players by MMR")
    async def leaderboard(self, interaction: discord.Interaction):
        ranked = sorted(self.state["players"].items(), key=lambda kv: kv[1]["rating"], reverse=True)
        ranked = [(uid, p) for uid, p in ranked if p["games"] > 0][:10]
        if not ranked:
            await interaction.response.send_message("No games reported yet.")
            return
        lines = []
        for i, (uid, p) in enumerate(ranked, start=1):
            lines.append(f"**{i}.** <@{uid}> — {p['rating']} MMR ({p['wins']}W-{p['losses']}L)")
        embed = discord.Embed(title="\U0001F3C6 Queue Leaderboard", description="\n".join(lines),
                              color=BRAND_COLOR)
        await interaction.response.send_message(embed=embed)

    # ── admin ────────────────────────────────────────────────────────────────

    async def cog_app_command_error(self, interaction: discord.Interaction,
                                    error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            await interaction.response.send_message(
                "❌ Only **administrators** can use this command.", ephemeral=True)
            return
        raise error

    @app_commands.command(name="setupqueue", description="Set up a join/leave player queue in a channel")
    @app_commands.describe(channel="Channel to post the queue panel in",
                           size="Total players per match (even number, e.g. 4 for 2v2, 6 for 3v3)")
    @app_commands.checks.has_permissions(administrator=True)
    async def setup_queue(self, interaction: discord.Interaction,
                          channel: discord.TextChannel,
                          size: app_commands.Range[int, 2, 20]):
        if size % 2 != 0:
            await interaction.response.send_message(
                "Size must be an even number (so it splits into two equal teams).", ephemeral=True)
            return
        cfg = {"size": size, "members": [], "joined_at": {}, "panel_message_id": None}
        msg = await channel.send(embed=self._panel_embed(cfg), view=QueuePanelView())
        cfg["panel_message_id"] = msg.id
        self.state["channels"][str(channel.id)] = cfg
        self._save_state()
        await interaction.response.send_message(
            f"✅ Queue panel posted in {channel.mention} — {size // 2}v{size // 2}.", ephemeral=True)

    @app_commands.command(name="clearqueue", description="Force-reset a channel's queue")
    @app_commands.describe(channel="The queue channel to reset")
    @app_commands.checks.has_permissions(administrator=True)
    async def clear_queue(self, interaction: discord.Interaction, channel: discord.TextChannel):
        cfg = self._cfg(channel.id)
        if not cfg:
            await interaction.response.send_message(f"{channel.mention} isn't a queue channel.", ephemeral=True)
            return
        cfg["members"] = []
        cfg["joined_at"] = {}
        self._save_state()
        await self._refresh_panel(channel, cfg)
        await interaction.response.send_message(f"\U0001F9F9 Cleared the queue in {channel.mention}.", ephemeral=True)


async def setup(bot: commands.Bot):
    bot.add_view(QueuePanelView())
    await bot.add_cog(QueueSystem(bot))
    print("Loaded queue_system extension")
