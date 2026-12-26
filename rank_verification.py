# -*- coding: utf-8 -*-
"""Auto-verification for the SSL (Super Sonic Legend) onboarding rank claim.

Onboarding can't gate a role behind proof, so instead: the moment a member
picks "SSL" in the peak-rank prompt and gets the role, this opens a private
ticket asking for proof (tracker + a screenshot of peak MMR) and pings
staff - same pattern/category as ticket_system.py's tickets.
"""

import re

import discord
from discord.ext import commands

from ticket_system import TICKET_CATEGORY_ID, STAFF_ROLE_IDS

SSL_ROLE_ID = 1514480672507433020


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "member"


class RankVerification(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        had_ssl = any(r.id == SSL_ROLE_ID for r in before.roles)
        has_ssl = any(r.id == SSL_ROLE_ID for r in after.roles)
        if has_ssl and not had_ssl:
            await self._open_verification(after)

    async def _open_verification(self, member: discord.Member):
        guild = member.guild
        category = guild.get_channel(TICKET_CATEGORY_ID)
        topic = f"ssl-verify:{member.id}"
        existing = discord.utils.find(
            lambda c: isinstance(c, discord.TextChannel) and (c.topic or "") == topic,
            category.channels,
        )
        if existing:
            return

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
                f"ssl-verify-{_slug(member.display_name)}",
                category=category, overwrites=overwrites, topic=topic,
                reason=f"SSL rank claim by {member} needs verification")
        except discord.Forbidden:
            return

        staff_mentions = " ".join(f"<@&{rid}>" for rid in STAFF_ROLE_IDS)
        embed = discord.Embed(
            title="\U0001F3C6 SSL Rank Verification",
            description=(
                f"{member.mention} selected **Super Sonic Legend** as their peak rank during "
                "onboarding. Since that's our highest/most exploitable claim, we ask for quick proof "
                "before it's treated as confirmed for league eligibility:\n\n"
                "• TRN Tracker link\n"
                "• Epic ID\n"
                "• A screenshot of your peak MMR this calendar year\n\n"
                "A staff member will review and confirm shortly."
            ),
            color=0xF1C40F,
        )
        await channel.send(content=f"{member.mention} {staff_mentions}", embed=embed)

        try:
            await member.send(
                "You picked **SSL** as your peak rank in onboarding on Pentathlete Esports — "
                f"head to {channel.mention} and drop your tracker/proof so staff can confirm it."
            )
        except discord.Forbidden:
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(RankVerification(bot))
    print("Loaded rank_verification extension")
