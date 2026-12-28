"""Welcome messages — posts a greeting when a member joins the server.

Mirrors farewell.py's design exactly. Route with /setwelcome, check with
/welcome, stop with /stopwelcome, preview with /testwelcome. Custom messages
support placeholders:
  {mention} — @mention of the member who joined
  {name}    — display name of the member who joined
  {user}    — username (e.g. bril584)
  {server}  — server name
  {count}   — member count after they joined

Default message reuses Dyno's existing welcome wording/branding (same
"arena"/"Penta Family" voice members are used to), fixed from the live
version: two blank "drop in <channel>" spots that never had a channel
filled in, and a tryout-ping role that no longer exists.
"""

import json
import os

import discord
from discord import app_commands
from discord.ext import commands

from statepath import state_file

STATE_FILE = state_file("welcome_state.json")

DEFAULT_MESSAGE = (
    "\U0001F680 Welcome to Pentathlete Esports, {mention}!\n\n"
    "Hey {user}, glad you made it to the arena.\n\n"
    "We're **Pentathlete Esports** — a Rocket League competitive team grinding through the "
    "leagues. Whether you're here to spectate, support, or compete, you're now part of the "
    "Penta Family.\n\n"
    "\U0001F4CB **Get started:**\n"
    "• Head to <#1514479896456593429> and read up before anything else\n"
    "• Grab your roles in <#1514477079113109565>\n"
    "• Introduce yourself in <#1514479962210439239>\n\n"
    "\U0001F3C6 **Want to compete?** Open a ticket in <#1547784961346510968> to start your tryout process.\n"
    "\U0001F4E3 **Stay in the loop** — all server news drops in <#1527803375142441072>"
)
# The default message links to channels, so each extra server needs its own links.
CHANNEL_LINKS = {
    1586951195157733551: {  # new server
        "1514479896456593429": "1586952732600832212",  # rules
        "1514477079113109565": "customize",  # roles are picked in Channels & Roles
        "1514479962210439239": "1586952736233230398",  # introductions
        "1547784961346510968": "1586952734979129375",  # tickets
        "1527803375142441072": "1586952877853909085",  # news
    },
}
WELCOME_COLOR = 0x57F287  # discord green

# Self-seeded on startup if missing, same reasoning as vc.py's LEGACY_HUBS /
# queue_system.py's DEFAULT_QUEUES: there was no join-message system at all
# (no Discord system channel configured, no bot handling it), so this
# activates it in the Welcome category's channel without a manual command.
DEFAULT_CHANNEL = {
    1480654325817540731: 1514458088793444362,  # Pentathlete Esports -> #welcome-penta
    1586951195157733551: 1586952731384483981,  # new server -> #👋・welcome
}


def default_message(guild_id: int) -> str:
    text = DEFAULT_MESSAGE
    for old, new in CHANNEL_LINKS.get(guild_id, {}).items():
        text = text.replace(f"<#{old}>", "<id:customize>" if new == "customize" else f"<#{new}>")
    return text


def render_message(template: str, name: str, user: str, server: str, count: int,
                   mention: str = "") -> str:
    """Substitute placeholders without str.format so stray braces can't crash."""
    return (template
            .replace("{mention}", mention)
            .replace("{name}", name)
            .replace("{user}", user)
            .replace("{server}", server)
            .replace("{count}", str(count)))


class Welcome(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.state = self._load_state()
        self._seed_default()

    # ── state ────────────────────────────────────────────────────────────────

    def _load_state(self) -> dict:
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded.get("guilds"), dict):
                    return loaded
            except (json.JSONDecodeError, OSError) as e:
                print(f"[welcome] Could not read state file, starting fresh: {e}")
        return {"guilds": {}}

    def _save_state(self):
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)

    def _config_for(self, guild_id: int) -> dict | None:
        return self.state["guilds"].get(str(guild_id))

    def _seed_default(self):
        changed = False
        for gid, cid in DEFAULT_CHANNEL.items():
            if str(gid) not in self.state["guilds"]:
                self.state["guilds"][str(gid)] = {"channel_id": cid, "message": None}
                changed = True
                print(f"[welcome] seeded default welcome channel {cid} for guild {gid}")
        if changed:
            self._save_state()

    # ── embed ────────────────────────────────────────────────────────────────

    def _welcome_embed(self, member: discord.Member | discord.User,
                       guild: discord.Guild, template: str) -> discord.Embed:
        count = guild.member_count or 0
        text = render_message(template, member.display_name, member.name,
                              guild.name, count, mention=member.mention)
        embed = discord.Embed(title="\U0001F44B Welcome", description=text, color=WELCOME_COLOR)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"Pentathletes • {count} members now")
        return embed

    # ── event ────────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        config = self._config_for(member.guild.id)
        if not config:
            return
        channel = self.bot.get_channel(config["channel_id"])
        if not channel:
            return
        try:
            await channel.send(embed=self._welcome_embed(
                member, member.guild, config.get("message") or default_message(member.guild.id)))
        except discord.HTTPException as e:
            print(f"[welcome] Could not post welcome for {member}: {e}")

    # ── slash commands ───────────────────────────────────────────────────────

    @app_commands.command(name="setwelcome", description="Post a welcome message here whenever someone joins")
    @app_commands.describe(
        channel="Channel to post welcomes in",
        message="Optional custom message — placeholders: {name} {user} {server} {count}",
    )
    @app_commands.default_permissions(manage_guild=True)
    async def set_welcome(self, interaction: discord.Interaction,
                         channel: discord.TextChannel,
                         message: str | None = None):
        self.state["guilds"][str(interaction.guild_id)] = {
            "channel_id": channel.id,
            "message": message,
        }
        self._save_state()
        note = f"\nCustom message: `{message}`" if message else ""
        await interaction.response.send_message(
            f"✅ Welcome messages will now post in {channel.mention}.{note}\n"
            f"Preview with `/testwelcome`."
        )

    @app_commands.command(name="welcome", description="Show the current welcome setup")
    async def show_welcome(self, interaction: discord.Interaction):
        config = self._config_for(interaction.guild_id)
        if not config:
            await interaction.response.send_message(
                "Welcome messages are **off**. Set them up with `/setwelcome`.")
            return
        channel = self.bot.get_channel(config["channel_id"])
        embed = discord.Embed(
            title="\U0001F44B Welcome Setup",
            description=(
                f"**Channel:** {channel.mention if channel else '*deleted channel — re-run /setwelcome*'}\n"
                f"**Message:** `{config.get('message') or default_message(interaction.guild_id)}`"
            ),
            color=WELCOME_COLOR,
        )
        embed.set_footer(text="Change with /setwelcome • Stop with /stopwelcome")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="stopwelcome", description="Stop posting welcome messages")
    @app_commands.default_permissions(manage_guild=True)
    async def stop_welcome(self, interaction: discord.Interaction):
        removed = self.state["guilds"].pop(str(interaction.guild_id), None)
        self._save_state()
        msg = "\U0001F6D1 Welcome messages stopped." if removed else "Welcome messages weren't set up."
        await interaction.response.send_message(msg)

    @app_commands.command(name="testwelcome", description="Preview the welcome message using you as the joiner")
    @app_commands.default_permissions(manage_guild=True)
    async def test_welcome(self, interaction: discord.Interaction):
        config = self._config_for(interaction.guild_id)
        if not config:
            await interaction.response.send_message(
                "Welcome messages aren't set up yet — run `/setwelcome` first.")
            return
        target = self.bot.get_channel(config["channel_id"]) or interaction.channel
        await target.send(embed=self._welcome_embed(
            interaction.user, interaction.guild,
            config.get("message") or default_message(interaction.guild_id)))
        await interaction.response.send_message(f"✅ Test welcome posted to {target.mention}.")


async def setup(bot: commands.Bot):
    await bot.add_cog(Welcome(bot))
    print("Loaded welcome extension")
