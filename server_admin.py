"""Server admin — create/rename/delete channels, categories, and roles (admin only).

/server subcommands, registered alphabetically so they list in ABC order:
  addcategory   — create a category
  addchannel    — create a text or voice channel, optionally inside a category
  addrole       — create a role with an optional color and permission preset
  deletechannel — delete any channel or category
  rename        — rename any channel, category, or role

Administrator-only: hidden from non-admins AND hard-checked in code, so
permission overrides can't expose it. The bot itself needs Manage Channels
(channel commands) and Manage Roles (role commands) — toggle those on the
bot's role in Server Settings > Roles if a command reports missing perms.
"""

import discord
from discord import app_commands
from discord.ext import commands

ROLE_PRESETS = {
    "none": discord.Permissions.none(),
    "moderator": discord.Permissions(
        kick_members=True,
        moderate_members=True,
        manage_messages=True,
        manage_nicknames=True,
        mute_members=True,
        deafen_members=True,
        move_members=True,
    ),
    "admin": discord.Permissions(administrator=True),
}


def admin_only():
    return app_commands.checks.has_permissions(administrator=True)


class ServerAdmin(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_app_command_error(self, interaction: discord.Interaction,
                                    error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            msg = "❌ Only **administrators** can use this command."
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
            return
        raise error

    server = app_commands.Group(
        name="server",
        description="Create/rename/delete channels, categories, and roles (admin only)",
        default_permissions=discord.Permissions(administrator=True),
    )

    @server.command(name="addcategory", description="Create a category")
    @app_commands.describe(name="Category name")
    @admin_only()
    async def addcategory(self, interaction: discord.Interaction, name: str):
        try:
            category = await interaction.guild.create_category(
                name, reason=f"/server addcategory by {interaction.user}")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ I need **Manage Channels** to do that.", ephemeral=True)
            return
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Failed: {e}", ephemeral=True)
            return
        await interaction.response.send_message(f"📁 Created category **{category.name}**.")

    @server.command(name="addchannel", description="Create a text or voice channel")
    @app_commands.describe(
        name="Channel name",
        type="Text or voice",
        category="Optional category to put it in",
    )
    @app_commands.choices(type=[
        app_commands.Choice(name="Text", value="text"),
        app_commands.Choice(name="Voice", value="voice"),
    ])
    @admin_only()
    async def addchannel(self, interaction: discord.Interaction, name: str,
                         type: app_commands.Choice[str],
                         category: discord.CategoryChannel = None):
        reason = f"/server addchannel by {interaction.user}"
        try:
            if type.value == "text":
                channel = await interaction.guild.create_text_channel(
                    name, category=category, reason=reason)
            else:
                channel = await interaction.guild.create_voice_channel(
                    name, category=category, reason=reason)
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ I need **Manage Channels** to do that.", ephemeral=True)
            return
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Failed: {e}", ephemeral=True)
            return
        await interaction.response.send_message(f"✅ Created {type.value} channel {channel.mention}.")

    @server.command(name="addrole", description="Create a role")
    @app_commands.describe(
        name="Role name",
        color="Hex color, e.g. #e74c3c (optional)",
        permissions="Permission preset (default: none)",
        hoist="Show this role separately in the member list",
        mentionable="Let anyone @mention this role",
    )
    @app_commands.choices(permissions=[
        app_commands.Choice(name="None (color/mention only)", value="none"),
        app_commands.Choice(name="Moderator (kick, timeout, manage messages/voice)", value="moderator"),
        app_commands.Choice(name="Administrator (full access)", value="admin"),
    ])
    @admin_only()
    async def addrole(self, interaction: discord.Interaction, name: str,
                      color: str = None, permissions: app_commands.Choice[str] = None,
                      hoist: bool = False, mentionable: bool = False):
        discord_color = discord.Color.default()
        if color:
            try:
                discord_color = discord.Color(int(color.lstrip("#"), 16))
            except ValueError:
                await interaction.response.send_message(
                    "❌ Color must be a hex code like `#e74c3c`.", ephemeral=True)
                return
        perms = ROLE_PRESETS[permissions.value if permissions else "none"]
        try:
            role = await interaction.guild.create_role(
                name=name, color=discord_color, permissions=perms,
                hoist=hoist, mentionable=mentionable,
                reason=f"/server addrole by {interaction.user}")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ I need **Manage Roles** to do that.", ephemeral=True)
            return
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Failed: {e}", ephemeral=True)
            return
        await interaction.response.send_message(f"✅ Created role {role.mention}.")

    @server.command(name="deletechannel", description="Delete a channel or category")
    @app_commands.describe(channel="The channel or category to delete")
    @admin_only()
    async def deletechannel(self, interaction: discord.Interaction,
                            channel: discord.abc.GuildChannel):
        name = channel.name
        try:
            await channel.delete(reason=f"/server deletechannel by {interaction.user}")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ I need **Manage Channels** to do that.", ephemeral=True)
            return
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Failed: {e}", ephemeral=True)
            return
        await interaction.response.send_message(f"🗑️ Deleted **{name}**.")

    @server.command(name="rename", description="Rename a channel, category, or role")
    @app_commands.describe(
        channel="The channel or category to rename (leave blank if renaming a role)",
        role="The role to rename (leave blank if renaming a channel)",
        new_name="The new name",
    )
    @admin_only()
    async def rename(self, interaction: discord.Interaction, new_name: str,
                     channel: discord.abc.GuildChannel = None,
                     role: discord.Role = None):
        target = channel or role
        if target is None or (channel and role):
            await interaction.response.send_message(
                "❌ Pass exactly one of `channel` or `role`.", ephemeral=True)
            return
        old_name = target.name
        try:
            await target.edit(name=new_name, reason=f"/server rename by {interaction.user}")
        except discord.Forbidden:
            needed = "Manage Roles" if role else "Manage Channels"
            await interaction.response.send_message(
                f"❌ I need **{needed}** to do that.", ephemeral=True)
            return
        except discord.HTTPException as e:
            await interaction.response.send_message(f"❌ Failed: {e}", ephemeral=True)
            return
        await interaction.response.send_message(f"✏️ Renamed **{old_name}** → **{new_name}**.")


async def setup(bot: commands.Bot):
    await bot.add_cog(ServerAdmin(bot))
    print("Loaded server_admin extension")
