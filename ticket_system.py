# -*- coding: utf-8 -*-
"""Ticket system — private support channels opened from a panel in #tickets.

Replaces the old third-party ticket panel (stale wording, truncated option
text, no org branding) with a Penta-Bot-native one so it's guaranteed to
work and stays easy to maintain from this codebase.

/ticketpanel send   — post the panel in the current channel (admin only)

Panel categories: tryout, support, dispute, complaint. Selecting one opens a
private channel under the "Open Tickets" category, visible only to the
member who opened it and server staff. A Close Ticket button on the welcome
message lets staff (or the opener) close it, with a confirmation step.
"""

import re

import discord
from discord import app_commands
from discord.ext import commands

from mirror import NEW_GUILD_ID

# guild -> category that ticket channels open under
TICKET_CATEGORY_IDS = {
    1480654325817540731: 1586187085277040722,  # original server
    1586951195157733551: 1586952727865598092,  # new server
}

STAFF_ROLE_IDS = {
    1547766130506989678,  # Penta-Admin
    1514778608583839786,  # Penta-Mod
    1521263015716982834,  # Penta-Co Founder
    1514299132829896804,  # Penta-Owner
    1521262937900322847,  # Penta-Founder
    # new server
    1586952475234279514,  # Owner
    1586952476370804916,  # Founder
    1586952477486350379,  # Co-Founder
    1586952478585397418,  # Admin
    1586952480254861495,  # Moderator
}

BRAND_COLOR = 0x5865F2

CATEGORIES = {
    "tryout": dict(
        label="Try Out for Pentathlete Esports",
        emoji="\U0001F3AE",
        description="Apply to play for one of our teams",
        welcome=(
            "Thanks for your interest in playing for **Pentathlete Esports**! "
            "To get your tryout started, please provide:\n\n"
            "• TRN Tracker link\n"
            "• Epic ID\n"
            "• Peak MMR for the current calendar year\n"
            "• Which league/division you're interested in (Rocket Rivals or "
            "Neon Nights Series, and which division)\n"
            "• Region\n\n"
            "A staff member will follow up with you here shortly."
        ),
    ),
    "support": dict(
        label="General Support",
        emoji="\U0001F6E0️",
        description="Questions about the team, league, or server",
        welcome=(
            "Let us know what you need help with and a staff member will be "
            "with you shortly."
        ),
    ),
    "dispute": dict(
        label="Match Dispute / Appeal",
        emoji="⚖️",
        description="Rocket Rivals or Neon Nights Series rulings, results, or penalties",
        welcome=(
            "To help us review your dispute or appeal, please include:\n\n"
            "• The match/series in question (teams + date)\n"
            "• What happened\n"
            "• Evidence — video clips, screenshots, match replays, "
            "Ballchasing links, or relevant Discord messages\n\n"
            "League administration will review and follow up here."
        ),
    ),
    "complaint": dict(
        label="Report a Complaint",
        emoji="\U0001F6A9",
        description="Report a staff member or org participant — handled confidentially",
        welcome=(
            "This ticket is **confidential** — only server staff can see this "
            "channel. Please include:\n\n"
            "• Who the complaint concerns\n"
            "• What happened\n"
            "• Any evidence (screenshots, messages, etc.)\n\n"
            "A staff member will review this discreetly."
        ),
    ),
    "staff_app": dict(
        label="Apply for Staff",
        emoji="\U0001F6E1️",
        description="Apply to join the Pentathlete Esports staff team",
        welcome=(
            "Thanks for your interest in joining **staff**! To get your application started, "
            "please provide:\n\n"
            "• Your age\n"
            "• How long you've been a member here, and which leagues/teams you're involved in\n"
            "• Prior moderation/staff/community-management experience (if any)\n"
            "• Your timezone and typical weekly availability\n"
            "• Why you want to join staff, and what you'd bring to the team\n"
            "• Any relevant links (Discord profile, other servers you've staffed, etc.)\n\n"
            "Staff will review your application and follow up here."
        ),
    ),
}


def localize(guild_id: int, text: str) -> str:
    """The new server covers four leagues and uses Rocket Rivals' current name."""
    if guild_id == NEW_GUILD_ID:
        text = text.replace("Rocket Rivals or Neon Nights Series",
                            "Zephyr, Neon Nights, Full Boost or Rivalry")
    return text


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "member"


def ticket_category(guild: discord.Guild) -> discord.CategoryChannel | None:
    return guild.get_channel(TICKET_CATEGORY_IDS.get(guild.id, 0))


def staff_mentions(guild: discord.Guild) -> str:
    """Pings for this server's staff roles only."""
    return " ".join(r.mention for r in guild.roles if r.id in STAFF_ROLE_IDS)


def is_staff(member: discord.Member) -> bool:
    return any(r.id in STAFF_ROLE_IDS for r in member.roles)


class ConfirmCloseView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=30)
        self.author_id = author_id
        self.confirmed = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author_id

    @discord.ui.button(label="Yes, close it", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.confirmed = True
        self.stop()
        await interaction.response.edit_message(content="Closing ticket…", view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="Cancelled — ticket stays open.", view=None)


class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.danger,
                       emoji="\U0001F512", custom_id="ticket_close_button")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        topic = channel.topic or ""
        opener_id = None
        m = re.match(r"ticket:(\d+):", topic)
        if m:
            opener_id = int(m.group(1))
        if not (is_staff(interaction.user) or interaction.user.id == opener_id):
            # SSL claims stay open until staff decide, so nobody can skip the proof.
            who = "staff" if topic.startswith("ssl-verify:") else "the ticket opener or staff"
            await interaction.response.send_message(
                f"Only {who} can close this.", ephemeral=True)
            return
        view = ConfirmCloseView(interaction.user.id)
        await interaction.response.send_message(
            "Close this ticket? The channel will be deleted.", view=view, ephemeral=True)
        await view.wait()
        if view.confirmed:
            await channel.send("\U0001F512 Ticket closed — this channel will be deleted shortly.")
            await channel.delete(reason=f"Ticket closed by {interaction.user}")


class TicketPanelView(discord.ui.View):
    def __init__(self, guild_id: int = 0):
        super().__init__(timeout=None)
        for option in self.select_category.options:
            option.description = localize(guild_id, option.description)

    @discord.ui.select(
        placeholder="Select a ticket type…",
        custom_id="ticket_panel_select",
        options=[
            discord.SelectOption(
                label=spec["label"], value=key, description=spec["description"],
                emoji=spec["emoji"])
            for key, spec in CATEGORIES.items()
        ],
    )
    async def select_category(self, interaction: discord.Interaction,
                              select: discord.ui.Select):
        key = select.values[0]
        spec = CATEGORIES[key]
        guild = interaction.guild
        category = ticket_category(guild)
        member = interaction.user
        if category is None:
            await interaction.response.send_message(
                "❌ Tickets aren't set up in this server yet. Please message a staff member.",
                ephemeral=True)
            return

        topic_marker = f"ticket:{member.id}:{key}"
        existing = discord.utils.find(
            lambda c: isinstance(c, discord.TextChannel) and (c.topic or "").startswith(f"ticket:{member.id}:"),
            category.channels,
        )
        if existing:
            await interaction.response.send_message(
                f"You already have an open ticket: {existing.mention}", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True,
                                                read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True,
                                                  manage_channels=True, manage_messages=True),
        }
        for role in guild.roles:
            if role.id in STAFF_ROLE_IDS:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, manage_messages=True)

        try:
            channel = await guild.create_text_channel(
                f"ticket-{_slug(member.display_name)}-{key}",
                category=category, overwrites=overwrites, topic=topic_marker,
                reason=f"Ticket opened by {member} ({key})")
        except discord.Forbidden:
            await interaction.followup.send(
                "❌ I need **Manage Channels** to open tickets.", ephemeral=True)
            return

        embed = discord.Embed(
            title=f"{spec['emoji']} {spec['label']}", description=localize(guild.id, spec["welcome"]),
            color=BRAND_COLOR)
        embed.set_footer(text=f"Opened by {member.display_name}")
        await channel.send(content=member.mention, embed=embed, view=TicketControlView())
        await interaction.followup.send(f"Ticket opened: {channel.mention}", ephemeral=True)


class TicketSystem(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_app_command_error(self, interaction: discord.Interaction,
                                    error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            await interaction.response.send_message(
                "❌ Only **administrators** can use this command.", ephemeral=True)
            return
        raise error

    ticketpanel = app_commands.Group(
        name="ticketpanel", description="Manage the support ticket panel (admin only)",
        default_permissions=discord.Permissions(administrator=True))

    @ticketpanel.command(name="send", description="Post the ticket panel in this channel")
    @app_commands.checks.has_permissions(administrator=True)
    async def send_panel(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="\U0001F3AB Pentathlete Esports — Support Tickets",
            description=localize(interaction.guild_id, (
                "Need to reach staff? Select the option below that matches what you need, "
                "and a private ticket channel will open just for you.\n\n"
                "• **Try Out** — apply to play for one of our teams\n"
                "• **General Support** — anything else about the team, league, or server\n"
                "• **Match Dispute / Appeal** — Rocket Rivals or Neon Nights Series rulings\n"
                "• **Report a Complaint** — confidential, staff-only\n"
                "• **Apply for Staff** — join the Pentathlete Esports staff team"
            )),
            color=BRAND_COLOR,
        )
        await interaction.channel.send(embed=embed, view=TicketPanelView(interaction.guild_id))
        await interaction.response.send_message("Panel posted.", ephemeral=True)


async def setup(bot: commands.Bot):
    bot.add_view(TicketPanelView())
    bot.add_view(TicketControlView())
    await bot.add_cog(TicketSystem(bot))
    print("Loaded ticket_system extension")
