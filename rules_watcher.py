# -*- coding: utf-8 -*-
"""Watches external league rule pages for changes and alerts staff.

Only Zephyr Series is watchable this way — its rules live on a real webpage
(zephyrseries.com/rules). Neon Night Series and Full Boost Frontier were
sourced from PDFs with no live URL, so there's nothing to poll for those;
when either publishes an update, send Claude the new PDF/link and the
#rules-info channel gets refreshed the same way it was built the first time.

/checkrules   — force an immediate check right now (admin only)
"""

import hashlib
import json
import os
import re
from datetime import datetime, timezone

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from statepath import state_file
from ticket_system import STAFF_ROLE_IDS

STATE_FILE = state_file("rules_watch_state.json")
CHECK_INTERVAL_HOURS = 6

WATCHED_PAGES = {
    "zephyr_series": {
        "label": "Zephyr Series",
        "url": "https://zephyrseries.com/rules",
        "channel_id": 1586220043270754435,  # #rules-info in 🌬️ Zephyr Series
    },
}

_TAG_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_ANY_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t]+")


def _html_to_text(html: str) -> str:
    text = _TAG_RE.sub(" ", html)
    text = _ANY_TAG_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text)
    lines = [ln.strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)


class RulesWatcher(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.state = self._load_state()
        self.check_pages.start()

    def cog_unload(self):
        self.check_pages.cancel()

    def _load_state(self) -> dict:
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                print(f"[rules_watcher] Could not read state file, starting fresh: {e}")
        return {}

    def _save_state(self):
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)

    async def _check_one(self, key: str, info: dict) -> str:
        """Returns a short status string for logging/command replies."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(info["url"], timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status != 200:
                        return f"HTTP {resp.status}"
                    html = await resp.text()
        except aiohttp.ClientError as e:
            return f"fetch failed: {e}"

        text = _html_to_text(html)
        new_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        prev = self.state.get(key)
        now = datetime.now(timezone.utc).isoformat()

        if prev is None:
            self.state[key] = {"hash": new_hash, "text": text, "last_checked": now, "last_changed": None}
            self._save_state()
            return "seeded (first check, no alert)"

        self.state[key]["last_checked"] = now
        if prev["hash"] == new_hash:
            self._save_state()
            return "unchanged"

        # changed - post an alert with a short diff
        import difflib
        old_lines = prev["text"].splitlines()
        new_lines = text.splitlines()
        diff = list(difflib.unified_diff(old_lines, new_lines, lineterm="", n=1))
        diff_text = "\n".join(diff)[:1500] or "(diff too large to summarize — review the page directly)"

        channel = self.bot.get_channel(info["channel_id"])
        staff_mentions = " ".join(f"<@&{rid}>" for rid in STAFF_ROLE_IDS)
        if channel:
            embed = discord.Embed(
                title=f"⚠️ {info['label']} rules page changed",
                description=(
                    f"[{info['url']}]({info['url']}) looks different from the last check.\n"
                    f"This channel's posted rulebook is now **out of date** until someone reviews "
                    f"and reposts it.\n\n```diff\n{diff_text}\n```"
                ),
                color=0xE74C3C,
            )
            embed.set_footer(text=f"Last checked: {now}")
            try:
                await channel.send(content=staff_mentions, embed=embed)
            except discord.HTTPException as e:
                print(f"[rules_watcher] couldn't post alert for {key}: {e}")

        self.state[key] = {"hash": new_hash, "text": text, "last_checked": now, "last_changed": now}
        self._save_state()
        return "CHANGED — alert posted"

    @tasks.loop(hours=CHECK_INTERVAL_HOURS)
    async def check_pages(self):
        for key, info in WATCHED_PAGES.items():
            result = await self._check_one(key, info)
            print(f"[rules_watcher] {info['label']}: {result}")

    @check_pages.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="checkrules", description="Force an immediate check of watched external rule pages")
    @app_commands.checks.has_permissions(administrator=True)
    async def checkrules(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        lines = []
        for key, info in WATCHED_PAGES.items():
            result = await self._check_one(key, info)
            lines.append(f"**{info['label']}**: {result}")
        lines.append(
            "\nNeon Night Series and Full Boost Frontier have no live page to watch (PDF-sourced) — "
            "send an updated PDF/link to refresh those."
        )
        await interaction.followup.send("\n".join(lines), ephemeral=True)

    async def cog_app_command_error(self, interaction: discord.Interaction,
                                    error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            await interaction.response.send_message(
                "❌ Only **administrators** can use this command.", ephemeral=True)
            return
        raise error


async def setup(bot: commands.Bot):
    await bot.add_cog(RulesWatcher(bot))
    print("Loaded rules_watcher extension")
