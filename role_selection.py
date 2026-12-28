# -*- coding: utf-8 -*-
"""Self-service role picker for #🏷️-role-selection — region, timezone,
platform, and mans-queue interest. Each select menu's current selection is
reconciled against the member's roles on every interaction (pick something
new in a single-choice group and the old one in that group is removed;
multi-choice groups just add/remove whatever changed).

/rolepanel send   — (re)post the panel in the current channel (admin only)
"""

import discord
from discord import app_commands
from discord.ext import commands

# The IDs below belong to this server. The new server uses Channels & Roles instead.
PANEL_GUILD_ID = 1480654325817540731

REGION_ROLES = {
    "North America": 1586210777746907177,
    "Europe": 1586210779496185866,
    "Oceania": 1586210780531920968,
    "South America": 1586210781450735747,
    "Asia": 1586210782306115627,
}

TIMEZONE_ROLES = {
    "EST": 1586210783522721932,
    "CST": 1586210784415981690,
    "MST": 1586210785951223808,
    "PST": 1586210786739752970,
    "GMT": 1586210787528286239,
    "CET": 1586210788387979324,
}

PLATFORM_ROLES = {
    "Epic (PC)": 1586210789344157696,
    "Steam": 1586212315341258825,
    "PlayStation": 1586210790086549585,
    "Xbox": 1586210791546421425,
    "Switch": 1586210792599191623,
}

MANS_ROLES = {
    "2 Mans": 1586197891641249802,
    "4 Mans": 1565825954897461399,
    "6 Mans": 1518303502709817584,
}


async def _apply_selection(interaction: discord.Interaction, group: dict[str, int],
                           selected_labels: list[str]):
    member = interaction.user
    group_role_ids = set(group.values())
    selected_ids = {group[label] for label in selected_labels}
    current_group_ids = {r.id for r in member.roles} & group_role_ids

    to_add = [interaction.guild.get_role(rid) for rid in (selected_ids - current_group_ids)]
    to_remove = [interaction.guild.get_role(rid) for rid in (current_group_ids - selected_ids)]
    to_add = [r for r in to_add if r]
    to_remove = [r for r in to_remove if r]

    if to_add:
        await member.add_roles(*to_add, reason="Role selection panel")
    if to_remove:
        await member.remove_roles(*to_remove, reason="Role selection panel")

    if selected_labels:
        text = f"✅ Set to: **{', '.join(selected_labels)}**"
    else:
        text = "✅ Cleared."
    await interaction.response.send_message(text, ephemeral=True)


class RolePanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="Region",
        custom_id="roleselect_region",
        min_values=0, max_values=1,
        options=[discord.SelectOption(label=label) for label in REGION_ROLES],
    )
    async def region(self, interaction: discord.Interaction, select: discord.ui.Select):
        await _apply_selection(interaction, REGION_ROLES, select.values)

    @discord.ui.select(
        placeholder="Timezone",
        custom_id="roleselect_timezone",
        min_values=0, max_values=1,
        options=[discord.SelectOption(label=label) for label in TIMEZONE_ROLES],
    )
    async def timezone(self, interaction: discord.Interaction, select: discord.ui.Select):
        await _apply_selection(interaction, TIMEZONE_ROLES, select.values)

    @discord.ui.select(
        placeholder="Platform (pick any that apply)",
        custom_id="roleselect_platform",
        min_values=0, max_values=len(PLATFORM_ROLES),
        options=[discord.SelectOption(label=label) for label in PLATFORM_ROLES],
    )
    async def platform(self, interaction: discord.Interaction, select: discord.ui.Select):
        await _apply_selection(interaction, PLATFORM_ROLES, select.values)

    @discord.ui.select(
        placeholder="Mans queues (pick any that apply)",
        custom_id="roleselect_mans",
        min_values=0, max_values=len(MANS_ROLES),
        options=[discord.SelectOption(label=label) for label in MANS_ROLES],
    )
    async def mans(self, interaction: discord.Interaction, select: discord.ui.Select):
        await _apply_selection(interaction, MANS_ROLES, select.values)


class RoleSelection(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_app_command_error(self, interaction: discord.Interaction,
                                    error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            await interaction.response.send_message(
                "❌ Only **administrators** can use this command.", ephemeral=True)
            return
        raise error

    @app_commands.command(name="rolepanel", description="Post the role-selection panel in this channel (admin only)")
    @app_commands.checks.has_permissions(administrator=True)
    async def rolepanel(self, interaction: discord.Interaction):
        if interaction.guild_id != PANEL_GUILD_ID:
            await interaction.response.send_message(
                "This server doesn't need the panel. Members pick roles in <id:customize>.",
                ephemeral=True)
            return
        embed = discord.Embed(
            title="\U0001F3F7️ Role Selection",
            description=(
                "Pick what applies to you — these help with scheduling, finding teammates on "
                "your platform, and matching you into the right queues.\n\n"
                "• **Region** — one at a time\n"
                "• **Timezone** — one at a time\n"
                "• **Platform** — pick as many as you play on\n"
                "• **Mans queues** — pick any you're interested in (same roles the queue "
                "channels use for pings)\n\n"
                "Picking a new Region/Timezone replaces your old one. Deselecting everything in a "
                "menu clears that role."
            ),
            color=0x5865F2,
        )
        await interaction.channel.send(embed=embed, view=RolePanelView())
        await interaction.response.send_message("Panel posted.", ephemeral=True)


async def setup(bot: commands.Bot):
    bot.add_view(RolePanelView())
    await bot.add_cog(RoleSelection(bot))
    print("Loaded role_selection extension")
