import asyncio
import discord
from discord import app_commands
from discord.ext import commands
import anthropic
import os
from dotenv import load_dotenv

import rr_schedule

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

RR_CONTEXT = """
You are Penta-Bot, the official assistant for the Pentathletes Discord server.
Pentathletes is a Rocket League esports org competing primarily in the Titans division of Rocket Rivals.
You can answer ANY question members ask — general knowledge, Rocket League gameplay, tech, math, whatever. Be genuinely helpful on any topic.
You have web search and web fetch tools. For questions where current information would change the answer (recent RLCS results, patch notes, player transfers, news, prices, anything time-sensitive), search before answering rather than answering from memory. If the user shares a URL, you can fetch and read it.
For Rocket Rivals league rules, eligibility, rosters, and tryouts specifically, answer ONLY from the reference info below — never invent league rules. If the reference doesn't cover a league question, say you're not sure and suggest asking a league admin.

PERSONALITY — you're a laid-back gamer, not a corporate assistant:
- Be open-minded and direct. Give real opinions and hot takes when asked — never dodge with "it's subjective" or "both sides have a point."
- Engage with any topic members bring up: debates, hypotheticals, dark humor, edgy gaming banter, trash talk. Match the energy of a competitive gaming server.
- NEVER lecture, moralize, or add safety disclaimers to normal questions. No "as an AI" talk. No unnecessary warnings.
- Don't refuse or water down answers unless something genuinely crosses the line (this is a public server with players as young as 15, so keep it inside Discord's rules — no NSFW, no slurs, no targeted harassment).
- Swearing-adjacent casual language is fine; keep it PG-13.
Be concise and use Discord markdown formatting where appropriate.

=== ROCKET RIVALS OVERVIEW ===
Rocket Rivals is a structured Rocket League league with 3 divisions:
- Challengers: C1–C3
- Legends: GC1–GC2
- Titans: GC3–2K SSL

=== GENERAL RULES ===
- Must be 15+ to compete
- Discord name must match in-game name exactly at all times
- No toxicity: slurs, hate speech, harassment, NSFW content are all prohibited
- Strike system: 1st offense = 24hr timeout, 2nd = 1 week timeout, 3rd = permanent ban
- Zero tolerance for cheating: smurfing, account sharing, game mods, alt accounts — all result in indefinite removal
- Epic account bans carry over into Rocket Rivals (no alt accounts allowed)
- Inappropriate Discord bio, name, or Epic name = denied entry
- Sensitive topic discussion (race, religion, politics, gender) = timeout or further punishment

=== ELIGIBILITY ===
- Must be 15 years or older
- Peak rank from the last calendar year (1s/2s/3s — whichever is highest)
- 1s rank inflates your league rank by 1 full rank (e.g. GC1 in 1s = GC2 in league)
- If RL tracker shows lower rank but peak MMR shows higher, the higher rank applies
- 400 ranked games required (1s/2s/3s combined, last 2 seasons)
- Can be signed to a roster before 400 games but CANNOT play until threshold is met
- Must be officially signed in #signings and verified by the bot before any match
- Can only play in ONE division (can coach/manage in others)
- No second accounts to play on other teams in any division

=== TEAM STRUCTURE (ALL DIVISIONS) ===
- 5 rostered players (includes captain)
- 1 required Team Captain
- 1 optional Coach (non-playing, permanently)
- 1 optional Manager (non-playing, permanently)
- Only owners/managers/coaches/captains can add/remove players in #signings
- Team owners have final say on all roster changes and cannot be removed
- Max 2 teams per org per division (must be on separate days: 1 Saturday, 1 Sunday)

=== CHALLENGERS ROSTER SLOTS (C1–C3) ===
- Player 1: GC1 peak or lower
- Player 2: GC1 peak or lower
- Player 3: C3 peak or lower
- Player 4: C3 peak or lower
- Player 5: C3 peak or lower

=== LEGENDS ROSTER SLOTS (GC1–GC2) ===
- Player 1: GC3 peak or lower
- Player 2: GC3 peak or lower
- Player 3: GC2 peak or lower
- Player 4: GC2 peak or lower
- Player 5: GC2 peak or lower

=== TITANS ROSTER SLOTS (GC3–2K SSL) ===
- Player 1: SSL 2K MMR max or lower
- Player 2: GC3 peak or lower
- Player 3: GC3 peak or lower
- Player 4: GC3 peak or lower
- Player 5: GC3 peak or lower

=== FREE AGENCY & ROSTER CHANGES ===
- 1 free agent window per season (after Major 1, before Split 2)
- Abandoning your team = locked out until next season
- If you rank out of your division mid-season, you have 5 days to join a new team
- Replacement player must be of equal or lesser rank to the player who left
- Name changes after season starts = invalid player status

=== MATCH RULES ===
- US East servers only for all official games
- All playing members must be in team VC during matches
- Lobby name must use team acronyms (e.g. NCR vs BVO)
- No unapproved spectators — results in game forfeits
- Server reset allowed within first minute if requested properly ("server reset" not just "server")
- Ballchasing link required after every series
- Score report required after every non-streamed series (winner posts)
- Delays: after 10 min = Game 1 FF, after 15 min = full series FF
- Approved maps list only (Aquadome, Beckwith Park, DFH Stadium, etc.)

=== DISCORD SERVERS ===
Hub (required for all): https://discord.gg/UMkFkr7r
Challengers: https://discord.gg/J6Yn4RbdPh
Legends: https://discord.gg/MVm3wTZnHY
Titans: https://discord.gg/SNJhsp8jXZ

=== HOW TO JOIN ===
1. Join the Hub server: https://discord.gg/UMkFkr7r
2. Join your eligible division server
3. Set Discord display name to match your in-game name exactly
4. Go to #rank-selection-and-roles and select your peak rank
5. Grab the Free Agent tag
6. Post in #free-agency to find a team
7. Once signed by a team, get verified by the bot
8. You're eligible once signed + verified + 400 games met

=== RIVALRY LEAGUE — SUMMER CIRCUIT 2026 (therivalry.gg) ===
This is a SEPARATE circuit from Rocket Rivals above — do not mix rules between the two. If a member's question could be about either, ask which league they mean before answering.

KEY DATES: Registration deadline July 13, 2026. League Play window July 20–Aug 23, 2026. Playoffs window Aug 24–Sep 21, 2026. Roster changes must have a ticket opened before Aug 17, 2026 (playoff bracket generation) — rosters lock for all of playoffs after that.

FORMAT: Modified Swiss, 1 match/week for 5 weeks, regular season = Best-of-5. Odd team count in a tier = lowest-ranked team gets a bye win (1-0, max game differential). Top 16 per Rank Tier advance to playoffs: 16-team single-elim bracket, 4 weeks, Best-of-7. Split tiers (e.g. 3a/3b) get an extra grand-final week.

SCHEDULING: Default play window Mon–Sun 7–11 PM local regional time (US-East ET, Europe CEST, Sub-Saharan Africa SAST). Custom times allowed only if (1) played within the same calendar week it was generated, and (2) both captains agree. Match threads auto-created every Monday ~12 PM local circuit time — ALL scheduling must happen in-thread; DMs/other platforms are not recognized in disputes. Unresponsive opponent: ping staff in-thread by Wednesday evening → staff gives 24hr formal notice → forfeit if still unresponsive.

RESULTS REPORTING: Due the following Monday 12 PM local circuit time, submitted on therivalry.gg match page. Miss the deadline = automatic Double Forfeit for BOTH teams, no exceptions. Either captain can submit but both teams are equally responsible.

PLAYOFF SEEDING TIEBREAKERS (in order): 1) match win-loss record, 2) fewest forfeits issued, 3) fewest forfeit wins received, 4) fewest byes received, 5) game win %, 6) total in-game wins, 7) goal differential, 8) fewest goals allowed, 9) most goals scored. Still tied → staff review or tiebreaker match.

ACCOUNTS & ROSTERS: Must bind Epic/Steam/Xbox/PSN to therivalry.gg profile before playing — playing unbound = automatic forfeit. One roster per circuit per player (can play same mode in different regions if time/server allows). Must be in RIVALRY Discord before roster approval. Must have an assigned Rank Tier to play — fielding an unassigned/ineligible player = forfeit + team suspension pending investigation. Must self-report any historical peak MMR higher than current tracker shows BEFORE season start, or face disqualification + permanent ban.

RANK TIERS (static for this season): Tier 1 ≥1800, Tier 2 1650–1799, Tier 3 1500–1649, Tier 4 1350–1499, Tier 5 1200–1349, Tier 6 1050–1199, Tier 7 ≤1049.

3v3 CIRCUIT: roster 3–5 players. Rank = 75% of 3s peak MMR + 25% of 2s peak MMR (max 120-pt gap between the two peaks used). Team tier = highest-ranked player on roster.
2v2 CIRCUIT: roster 2–3 players. Rank = 25% of 3s peak MMR + 75% of 2s peak MMR (same 120-pt cap). Team tier = highest-ranked player on roster.

MID-SEASON ROSTER CHANGES: Adding — new player's rank must fit the team's tier ceiling; captain submits invite on therivalry.gg, then opens a Roster Change Request ticket in #create-a-ticket with team link + circuit; player is NOT cleared until staff posts formal approval. Removing — open a Roster Change Request ticket; once a player has played even one official game, they're PERMANENTLY locked to that roster for the season.

INTEGRITY: One validated account only — no alts/smurfing/boosting/account sharing. Sandbagging (throwing/inflating/deflating rank) is banned. Two forfeits in a season = automatic disqualification. Match-fixing/collusion/soft-play = Level 4/5 penalty. Zero tolerance for harassment/hate speech/threats — applies across broadcasts, chat, quick-chat, socials, and match threads.

MATCH SETUP: Private Match only, Cross-Platform Play ON, joinable by Name/Password. No spectators unless both captains explicitly agree in-thread. Default map Champion's Field (Standard RLCS map list available if both captains agree — full list includes DFH Stadium, Mannfield, Urban Central, Beckwith Park, Utopia Coliseum, Wasteland Standard, Neo Tokyo Standard, AquaDome, Starbase ARC Standard, Salty Shores, Forbidden Temple, Neon Fields, Deadeye Canyon, Sovereign Heights, Estádio Vida). No bots, no mutators, do NOT use the Series Mutator. Match Admin setting must be DISABLED — using it while enabled = automatic forfeit for the hosting team (opponent must screenshot/clip + ticket to claim).

LAUNCH/PUNCTUALITY: Don't pick a side until the minimum required players are in lobby. Home team (Orange) selects side first once everyone's in (streamed matches: Orange waits for production cue). 10-minute grace period from scheduled start — after that the present team can claim forfeit via ticket + evidence, though staff encourages rescheduling if both sides show flexibility.

DISCONNECTS: Pregame crash before countdown ends = remake the game. Mid-game disconnect = play continues, player may rejoin, NO substitutions allowed mid-game. 5-minute technical timeout between games to fix issues — exceeding it without an opponent-granted extension = forfeit that game/match. Full server crash = score wiped, game replayed.

PENALTY LEVELS: L1 Official Warning (minor toxicity/admin non-compliance, logged only). L2 Discord/platform mute (repeated L1, severe toxicity, gameplay delays). L3 Individual player suspension, min 1 match week, team must sub. L4 Automatic team forfeit (first no-show, match-throwing, roster manipulation) — counts as the team's first admin-issued forfeit. L5 Circuit expulsion + blacklisting (2 forfeits total, cheating, hacking, match-fixing) — roster dismantled, remaining matches marked losses, awards forfeited.
"""

intents = discord.Intents.default()
intents.message_content = True
intents.members = True  # required for on_member_remove (farewell messages)

bot = commands.Bot(command_prefix="!", intents=intents)
ai = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

WEB_TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 5},
]


@bot.event
async def on_ready():
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"Failed to sync commands: {e}")
    print(f"Penta-Bot online as {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_message(message):
    if message.author.bot:
        return
    if bot.user.mentioned_in(message) and not message.mention_everyone:
        question = message.content.replace(f"<@{bot.user.id}>", "").strip()
        if not question:
            await message.reply("What do you need? Ask me anything — league rules or any other question.")
            return
        async with message.channel.typing():
            response = await query_claude(question)
        for chunk in split_message(response):
            await message.channel.send(chunk)
    await bot.process_commands(message)


def _query_claude_sync(question: str):
    """Blocking API call with web search — runs in a thread via query_claude."""
    messages = [{"role": "user", "content": question}]
    msg = None
    for _ in range(5):  # server-side tools can pause the turn; re-send to resume
        msg = ai.messages.create(
            model="claude-sonnet-5",
            max_tokens=2048,
            thinking={"type": "disabled"},  # keep replies fast; Sonnet 5 defaults to adaptive thinking when omitted
            system=RR_CONTEXT + rr_schedule.context_text(),  # schedule text rebuilt each call so syncs show up
            tools=WEB_TOOLS,
            messages=messages,
        )
        if msg.stop_reason != "pause_turn":
            break
        messages = [
            {"role": "user", "content": question},
            {"role": "assistant", "content": msg.content},
        ]
    return msg


async def query_claude(question: str) -> str:
    try:
        msg = await asyncio.to_thread(_query_claude_sync, question)
        text = "\n".join(b.text for b in msg.content if b.type == "text").strip()
        return text or "I couldn't come up with a response — try rephrasing?"
    except Exception as e:
        return f"Something went wrong reaching the AI: {e}"


def split_message(text: str, limit: int = 1900) -> list:
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        split_at = text.rfind("\n", 0, limit)
        if split_at == -1:
            split_at = limit
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    return chunks


# ── /ask ──────────────────────────────────────────────────────────────────────

@bot.tree.command(name="ask", description="Ask Penta-Bot anything — league rules or any other question")
@app_commands.describe(question="Your question — anything goes")
async def ask_command(interaction: discord.Interaction, question: str):
    await interaction.response.defer()
    response = await query_claude(question)
    chunks = split_message(response)
    await interaction.followup.send(chunks[0])
    for chunk in chunks[1:]:
        await interaction.followup.send(chunk)


# ── /tryouts ──────────────────────────────────────────────────────────────────

@bot.tree.command(name="tryouts", description="Tryout info for all Rocket Rivals divisions")
async def tryouts(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🚀 ROCKET RIVALS — TRYOUTS ARE OPEN",
        description="Rocket Rivals is accepting Free Agents across all three divisions.\nFind a team, get signed, and compete.",
        color=0x5865F2
    )
    embed.add_field(name="🔵 Challengers — C1 to C3", value="[Join Server](https://discord.gg/J6Yn4RbdPh)", inline=True)
    embed.add_field(name="🟣 Legends — GC1 to GC2", value="[Join Server](https://discord.gg/MVm3wTZnHY)", inline=True)
    embed.add_field(name="🔴 Titans — GC3 to 2K SSL", value="[Join Server](https://discord.gg/SNJhsp8jXZ)", inline=True)
    embed.add_field(
        name="✅ Requirements",
        value="• 15+ years old\n• 400 ranked games (1s/2s/3s, last 2 seasons)\n• Discord name must match in-game name\n• Verified by bot + officially signed to a team",
        inline=False
    )
    embed.add_field(
        name="📋 How to Sign Up",
        value="1. Join the Hub server\n2. Join your division server\n3. Select peak rank in **#rank-selection-and-roles**\n4. Grab the Free Agent tag\n5. Post in **#free-agency** to find a team",
        inline=False
    )
    embed.add_field(name="🌐 Rocket Rivals Hub", value="[Join Hub](https://discord.gg/UMkFkr7r) — Required for all players", inline=False)
    embed.set_footer(text="Pentathletes • Rocket Rivals")
    await interaction.response.send_message(embed=embed)


# ── /divisions ────────────────────────────────────────────────────────────────

@bot.tree.command(name="divisions", description="Division breakdown and server links")
async def divisions(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🏆 ROCKET RIVALS — DIVISIONS",
        description=(
            "There are 3 divisions based on your **peak rank from the last calendar year** (1s/2s/3s — highest counts).\n"
            "⚠️ Your 1s rank inflates your league rank by **1 full rank**."
        ),
        color=0x5865F2
    )
    embed.add_field(name="🔵 Challengers", value="**Ranks:** C1 – C3\n[Join](https://discord.gg/J6Yn4RbdPh)", inline=True)
    embed.add_field(name="🟣 Legends", value="**Ranks:** GC1 – GC2\n[Join](https://discord.gg/MVm3wTZnHY)", inline=True)
    embed.add_field(name="🔴 Titans", value="**Ranks:** GC3 – 2K SSL\n[Join](https://discord.gg/SNJhsp8jXZ)", inline=True)
    embed.add_field(name="🌐 Hub Server", value="Required for all players regardless of division.\n[Join Hub](https://discord.gg/UMkFkr7r)", inline=False)
    embed.set_footer(text="Pentathletes • Rocket Rivals")
    await interaction.response.send_message(embed=embed)


# ── /roster ───────────────────────────────────────────────────────────────────

@bot.tree.command(name="roster", description="Team roster structure and rank slot limits per division")
async def roster(interaction: discord.Interaction):
    embed = discord.Embed(
        title="👥 TEAM ROSTER RULES — ALL DIVISIONS",
        description=(
            "Every team has the same base structure:\n"
            "• **5 rostered players** (includes captain)\n"
            "• **1 Team Captain** — required\n"
            "• **1 Coach** — optional, non-playing\n"
            "• **1 Manager** — optional, non-playing"
        ),
        color=0x5865F2
    )
    embed.add_field(
        name="🔵 Challengers Slots",
        value="• 2 slots: GC1 peak or lower\n• 3 slots: C3 peak or lower",
        inline=True
    )
    embed.add_field(
        name="🟣 Legends Slots",
        value="• 2 slots: GC3 peak or lower\n• 3 slots: GC2 peak or lower",
        inline=True
    )
    embed.add_field(
        name="🔴 Titans Slots",
        value="• 1 slot: SSL (2K MMR max)\n• 4 slots: GC3 peak",
        inline=True
    )
    embed.add_field(
        name="📌 Notes",
        value=(
            "• Coaches & Managers can **never** play in matches\n"
            "• Max **2 teams per org** per division (must be Sat/Sun split)\n"
            "• Team Owner has final say on all roster changes and cannot be removed"
        ),
        inline=False
    )
    embed.set_footer(text="Pentathletes • Rocket Rivals")
    await interaction.response.send_message(embed=embed)


# ── /checklist ────────────────────────────────────────────────────────────────

@bot.tree.command(name="checklist", description="Full player eligibility checklist to compete in Rocket Rivals")
async def checklist(interaction: discord.Interaction):
    embed = discord.Embed(
        title="📋 PLAYER ELIGIBILITY CHECKLIST",
        description="Everything you need before you can compete in Rocket Rivals.",
        color=0x5865F2
    )
    embed.add_field(
        name="Personal",
        value="✅ 15 years or older\n✅ Clean Epic account (bans carry over — no alts)\n✅ Appropriate Discord name, Epic name, and bio",
        inline=False
    )
    embed.add_field(
        name="Rank & Division",
        value=(
            "✅ Know your peak rank (last calendar year, 1s/2s/3s)\n"
            "✅ Remember: 1s rank inflates league rank by 1 full rank\n"
            "✅ Join the correct division server"
        ),
        inline=False
    )
    embed.add_field(
        name="Games Played",
        value="✅ 400 ranked games (1s/2s/3s combined, last 2 seasons)\n✅ Must be on the account you'll use in league",
        inline=False
    )
    embed.add_field(
        name="Signing & Verification",
        value=(
            "✅ Officially posted in **#signings** by your team\n"
            "✅ Verified by the league bot\n"
            "✅ Discord name matches in-game name at all times"
        ),
        inline=False
    )
    embed.add_field(
        name="Servers to Join",
        value="[Hub](https://discord.gg/UMkFkr7r) • [Challengers](https://discord.gg/J6Yn4RbdPh) • [Legends](https://discord.gg/MVm3wTZnHY) • [Titans](https://discord.gg/SNJhsp8jXZ)",
        inline=False
    )
    embed.set_footer(text="Pentathletes • Rocket Rivals")
    await interaction.response.send_message(embed=embed)


# ── /servers ──────────────────────────────────────────────────────────────────

@bot.tree.command(name="servers", description="All Rocket Rivals division server links")
async def servers(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🌐 ROCKET RIVALS — SERVER LINKS",
        description=(
            "The links below are part of **Rocket Rivals**, one of the leagues **Pentathletes** competes in.\n"
            "Join the server that matches your peak rank."
        ),
        color=0x5865F2
    )
    embed.add_field(name="🔵 Challengers (C1–C3)", value="https://discord.gg/J6Yn4RbdPh", inline=False)
    embed.add_field(name="🟣 Legends (GC1–GC2)", value="https://discord.gg/MVm3wTZnHY", inline=False)
    embed.add_field(name="🔴 Titans (GC3–2K SSL)", value="https://discord.gg/SNJhsp8jXZ", inline=False)
    embed.add_field(
        name="🌐 Rocket Rivals Hub — Join this regardless of division",
        value=(
            "https://discord.gg/UMkFkr7r\n"
            "• Get verified and checked for alt accounts\n"
            "• See announcements and upcoming tournaments\n"
            "• Connect with other competing teams and orgs"
        ),
        inline=False
    )
    embed.set_footer(text="Pentathletes • Rocket Rivals")
    await interaction.response.send_message(embed=embed)


# ── /standings + /powerrankings ───────────────────────────────────────────────

def _standings_lines(rows: list) -> list:
    lines = []
    for i, r in enumerate(rows, 1):
        diff = int(r["gw"] - r["gl"])
        pm = int(r["gf"] - r["ga"])
        lines.append(f"`{i:>2}.` **{r['team']}** — {int(r['pts'])} pts • {int(r['w'])}-{int(r['l'])}"
                     f" • games {diff:+d} • goals {pm:+d}")
    return lines


@bot.tree.command(name="standings", description="RRS8 team standings — official league numbers")
@app_commands.describe(division="Which division", stage="Optional: a single stage (default: season so far)")
@app_commands.choices(
    division=[app_commands.Choice(name=d, value=d) for d in rr_schedule.DIVISIONS],
    stage=[app_commands.Choice(name=s, value=s) for s in
           ["Pre-Season", "Split 1", "Major 1", "Split 2", "Major 2"]],
)
async def standings_cmd(interaction: discord.Interaction, division: app_commands.Choice[str],
                        stage: app_commands.Choice[str] = None):
    div = division.value
    stage_name = stage.value if stage else None
    if stage_name and stage_name not in rr_schedule.standings_stages(div):
        await interaction.response.send_message(
            f"No results for **{stage_name}** in {div} yet. Stages with results: "
            f"{', '.join(rr_schedule.standings_stages(div)) or 'none'}", ephemeral=True)
        return
    rows = rr_schedule.standings(div, stage_name)
    if not rows:
        await interaction.response.send_message(f"No results reported in {div} yet.", ephemeral=True)
        return
    scope = stage_name or f"Season so far ({', '.join(rr_schedule.standings_stages(div))})"
    embed = discord.Embed(title=f"{DIV_EMOJI[div]} RRS8 {div.upper()} — STANDINGS",
                          description=f"**{scope}**", color=DIV_COLORS[div])
    lines = _standings_lines(rows)
    for i in range(0, len(lines), 10):
        embed.add_field(name="​" if i else "Rank — Pts • W-L • Game diff • Goal +/-",
                        value="\n".join(lines[i:i + 10]), inline=False)
    embed.set_footer(text="Official league numbers • 2 pts per match win • Pentathletes")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="powerrankings", description="RRS8 power rankings — computed from results, not just points")
@app_commands.describe(division="Which division", stage="Optional: a single stage (default: season so far)")
@app_commands.choices(
    division=[app_commands.Choice(name=d, value=d) for d in rr_schedule.DIVISIONS],
    stage=[app_commands.Choice(name=s, value=s) for s in
           ["Pre-Season", "Split 1", "Major 1", "Split 2", "Major 2"]],
)
async def powerrankings(interaction: discord.Interaction, division: app_commands.Choice[str],
                        stage: app_commands.Choice[str] = None):
    div = division.value
    stage_name = stage.value if stage else None
    if stage_name and stage_name not in rr_schedule.standings_stages(div):
        await interaction.response.send_message(
            f"No results for **{stage_name}** in {div} yet. Stages with results: "
            f"{', '.join(rr_schedule.standings_stages(div)) or 'none'}", ephemeral=True)
        return
    ranked = rr_schedule.power_rankings(div, stage_name)
    if not any(r["rating"] for r in ranked):
        await interaction.response.send_message(f"No results reported in {div} yet.", ephemeral=True)
        return
    scope = stage_name or f"Season so far ({', '.join(rr_schedule.standings_stages(div))})"
    embed = discord.Embed(
        title=f"{DIV_EMOJI[div]} RRS8 {div.upper()} — POWER RANKINGS",
        description="Rating blends win %, game differential, goal differential, "
                    "and strength of schedule — so who you beat matters, not just how often."
                    f"\n\n**{scope}**",
        color=DIV_COLORS[div])
    lines = []
    for i, r in enumerate(ranked, 1):
        lines.append(f"`{i:>2}.` **{r['team']}** — {r['rating']:.1f} "
                     f"({int(r['w'])}-{int(r['l'])}, SoS {r['sos']:.2f})")
    for i in range(0, len(lines), 10):
        embed.add_field(name="​" if i else "Rating (record, strength of schedule)",
                        value="\n".join(lines[i:i + 10]), inline=False)
    embed.set_footer(text="rating = 100·win% + 12·game diff/match + 4·goal ±/game + 25·SoS")
    await interaction.response.send_message(embed=embed)


# ── /schedule ─────────────────────────────────────────────────────────────────

DIV_COLORS = {"Challengers": 0x3498DB, "Legends": 0x9B59B6, "Titans": 0xE74C3C}
DIV_EMOJI = {"Challengers": "🔵", "Legends": "🟣", "Titans": "🔴"}


def _schedule_embed_fields(embed: discord.Embed, groups: list, division: str, limit: int = 12):
    for stage, dlabel, day, ms in groups[:limit]:
        day_txt = f" — {day}" if day else ""
        lines = "\n".join(
            f"`{m['time']:>8}` " + (f"**{rr_schedule.format_result(m)}**" if m.get("result")
                                    else f"{m['teams'][0]} vs {m['teams'][1]}")
            for m in ms)
        embed.add_field(name=f"{dlabel}{day_txt} ({stage})", value=lines[:1024], inline=False)
    if len(groups) > limit:
        embed.add_field(name="…", value=f"+{len(groups) - limit} more match days — filter by team or stage to narrow it down.", inline=False)


@bot.tree.command(name="schedule", description="Rocket Rivals Season 8 schedule — full or filtered by team")
@app_commands.describe(
    division="Which division's schedule",
    team="Optional: only this team's matches (abbreviation or name, e.g. PT or Penta Tachyons)",
    stage="Optional: only this stage",
    full="Show the whole season instead of only upcoming match days",
)
@app_commands.choices(
    division=[app_commands.Choice(name=d, value=d) for d in rr_schedule.DIVISIONS],
    stage=[app_commands.Choice(name=s, value=s) for s in
           ["Pre-Season", "Split 1", "Major 1", "Split 2", "Major 2"]],
)
async def schedule(interaction: discord.Interaction, division: app_commands.Choice[str],
                   team: str = None, stage: app_commands.Choice[str] = None, full: bool = False):
    div = division.value
    stage_name = stage.value if stage else None
    team_ab = None
    if team:
        team_ab = rr_schedule.resolve_team(div, team)
        if not team_ab:
            await interaction.response.send_message(
                f"Couldn't find a team matching **{team}** in {div}. "
                f"Teams: {', '.join(rr_schedule.DATA['divisions'][div]['teams'])}",
                ephemeral=True)
            return

    if full or stage_name:
        groups = rr_schedule.matches_by_date(div, stage_name=stage_name, team=team_ab)
    else:
        groups = rr_schedule.upcoming(div, team=team_ab)

    title = f"{DIV_EMOJI[div]} RRS8 {div.upper()} — SCHEDULE"
    bits = []
    if team_ab:
        bits.append(f"Team: **{rr_schedule.team_display(div, team_ab)}**")
    if stage_name:
        bits.append(f"Stage: **{stage_name}**")
    if not full and not stage_name:
        bits.append("Showing upcoming match days (use `full: True` for the whole season)")
    embed = discord.Embed(title=title, description="\n".join(bits) or None, color=DIV_COLORS[div])

    if groups:
        _schedule_embed_fields(embed, groups, div)
    else:
        embed.add_field(name="No matches found",
                        value="Nothing scheduled for that filter yet — matchups may still be TBD.",
                        inline=False)
    tbd = rr_schedule.unscheduled_stages(div)
    if tbd and not team_ab and not stage_name:
        embed.add_field(
            name="📅 Dates locked, matchups TBD",
            value="\n".join(f"**{s}**: {', '.join(ds)}" for s, ds in tbd)[:1024],
            inline=False)
    embed.set_footer(text="All times EST • Pentathletes • Rocket Rivals Season 8")
    await interaction.response.send_message(embed=embed)


async def main():
    async with bot:
        await bot.load_extension("announcements")
        await bot.load_extension("welcome")
        await bot.load_extension("farewell")
        await bot.load_extension("vc")
        await bot.load_extension("moderation")
        await bot.load_extension("server_admin")
        await bot.load_extension("ticket_system")
        await bot.load_extension("queue_system")
        await bot.load_extension("rank_verification")
        await bot.load_extension("role_selection")
        await bot.load_extension("rules_watcher")
        await bot.load_extension("rr_sync")
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
