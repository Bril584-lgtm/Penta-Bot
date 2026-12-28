# -*- coding: utf-8 -*-
"""Copies the shared feeds (news, RLCS, results) into the new server.

Each feed has one main channel, set with /setannouncements, /setresults or
/setpentaresults in the original server. Whatever is posted there is also
posted to the channel below. A failed copy never affects the main channel.
"""

import discord

NEW_GUILD_ID = 1586951195157733551

MIRROR_CHANNELS = {
    "rlcs": 1586952892152291378,
    "updates": 1586952889245368442,
    "news": 1586952890788872292,
    "results": 1586952893494468620,
    "penta_results": 1586952882400272626,
}


async def mirror(bot: discord.Client, feed: str, embed: discord.Embed) -> None:
    channel = bot.get_channel(MIRROR_CHANNELS[feed])
    if channel is None:
        return
    try:
        await channel.send(embed=embed)
    except discord.HTTPException as e:
        print(f"[mirror] could not copy {feed}: {e}")


async def feeds_locked(interaction: discord.Interaction) -> bool:
    """Stop feed commands in the new server, which would move the main channel."""
    if interaction.guild_id != NEW_GUILD_ID:
        return False
    await interaction.response.send_message(
        "Feeds are already set up here: this server gets a copy of the original server's feeds. "
        "Run this command in the original server to change them.", ephemeral=True)
    return True
