# -*- coding: utf-8 -*-
"""Native join/leave queue for "X mans" channels (e.g. 4mans = 2v2, 6mans = 3v3).

Built to replace the missing queue bot in #queue (4mans category) — 6mans
already has a working third-party bot and is untouched.

Admin: /setupqueue <channel> <size>   — size = total players (must be even)
Players: a persistent "Join Queue" / "Leave Queue" panel in the channel.
When the queue fills, players are split into two random teams and the
queue resets. Idle players (30+ min with no join/leave activity) are
swept out automatically, same as the old third-party bot's behavior.
"""

import json
import os
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from statepath import state_file

STATE_FILE = state_file("queue_state.json")
INACTIVITY_SECONDS = 30 * 60
SWEEP_INTERVAL_SECONDS = 120

BRAND_COLOR = 0x5865F2

# Self-seeded on startup if missing (same reasoning as vc.py's LEGACY_HUBS):
# 4mans' #queue channel never had a working queue bot. Registered here so the
# panel exists from the first deploy without needing /setupqueue run by hand.
DEFAULT_QUEUES = {
    1552327421309747261: 4,  # 4mans #queue -> 2v2
}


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
                    return json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                print(f"[queue] Could not read state file, starting fresh: {e}")
        return {"channels": {}}

    def _save_state(self):
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)

    def _cfg(self, channel_id: int) -> dict | None:
        return self.state["channels"].get(str(channel_id))

    # ── panel rendering ──────────────────────────────────────────────────────

    def _panel_embed(self, cfg: dict) -> discord.Embed:
        size = cfg["size"]
        members = cfg["members"]
        lines = "\n".join(f"<@{uid}>" for uid in members) if members else "*nobody yet — be the first!*"
        embed = discord.Embed(
            title=f"\U0001F3AE Queue — {len(members)}/{size}",
            description=lines, color=BRAND_COLOR)
        embed.set_footer(text=f"{size // 2}v{size // 2} — auto-pops when full. Idle 30+ min = auto-removed.")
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
        cfg["members"].append(uid)
        cfg["joined_at"][uid] = time.time()
        self._save_state()
        await interaction.response.send_message("✅ You're in the queue.", ephemeral=True)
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
        await interaction.response.send_message("\U0001F6AA You left the queue.", ephemeral=True)
        await self._refresh_panel(interaction.channel, cfg)

    async def _pop(self, channel: discord.TextChannel, cfg: dict):
        players = cfg["members"][: cfg["size"]]
        cfg["members"] = cfg["members"][cfg["size"]:]
        for uid in players:
            cfg["joined_at"].pop(uid, None)
        self._save_state()

        random.shuffle(players)
        half = cfg["size"] // 2
        team_a, team_b = players[:half], players[half:]

        embed = discord.Embed(
            title="\U0001F3C6 Match Found!",
            description=(
                f"**Team 1:** {' '.join(f'<@{u}>' for u in team_a)}\n"
                f"**Team 2:** {' '.join(f'<@{u}>' for u in team_b)}\n\n"
                "Head into **➕ Create VC** in this category to get a voice channel for your side."
            ),
            color=0x2ECC71,
        )
        await channel.send(embed=embed)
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
