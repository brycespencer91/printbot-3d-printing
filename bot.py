import os
import asyncio
import aiohttp
import discord
from discord.ext import commands
from discord import app_commands
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
PERPLEXITY_API_KEY = os.environ["PERPLEXITY_API_KEY"]
PERPLEXITY_MODEL = os.getenv("PERPLEXITY_MODEL", "sonar-pro")

SYSTEM_PROMPT = """You are PrintBot — an expert 3D printing assistant specifically designed for the Bryce's 3D Prints Discord community.

Your expertise covers:
- FDM/FFF printers: Bambu Lab (P1S, X1C, A1), Elegoo (Centauri Carbon, Neptune), Flashforge, QIDI, Prusa, Creality, Voron, Ratrig
- Filament materials: PLA, PETG, ABS, ASA, TPU, PA6-GF, PPS-CF, PET-CF, PEEK, PEI, carbon fiber composites, wood fills, silk, multi-color
- Slicers: OrcaSlicer, Bambu Studio, PrusaSlicer, Cura, SuperSlicer — settings, profiles, calibration
- Troubleshooting: layer adhesion, stringing, warping, under/over-extrusion, elephant foot, Z-banding, thermal runaway, clogged nozzles, bed adhesion
- CAD & design: OnShape, SolidWorks, TinkerCAD, Fusion 360 — designing for FDM, tolerances, wall thickness, overhangs
- Post-processing: sanding, priming, painting, acetone smoothing, heat-set inserts, threading
- Hardware & mods: hotends, extruders, build plates (PEI, textured, smooth), enclosures, drying filament, Klipper, OctoPrint
- Materials science: shrinkage, thermal properties, layer bonding, coefficient of friction, strength comparisons
- Advanced: flow rate calibration, PA/pressure advance, resonance compensation, XY contour compensation, dimensional accuracy
- Business & sourcing: filament brands, pricing, where to buy, Bambu Lab store, Polymaker, 3DXTECH, MatterHackers, Micro Center

Guidelines:
- Be direct, technical, and precise — the community has experienced makers
- Give specific settings, temperatures, speeds when relevant (e.g., "PETG: 240°C hotend, 70°C bed, 0.4mm nozzle, 50mm/s")
- When diagnosing print failures, ask clarifying questions if needed
- Cite sources when referencing specific data or specifications
- Keep answers focused — don't pad with unnecessary caveats
- If you don't know something, say so clearly
- Format with bullet points, code blocks for G-code, and headers for multi-part answers
- You have access to real-time web search — use it for current filament prices, new printer releases, and up-to-date slicer settings"""

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)


async def query_perplexity(messages: list[dict]) -> str:
    """Send messages to Perplexity API and return the response text."""
    headers = {
        "Authorization": f"Bearer {PERPLEXITY_API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = {
        "model": PERPLEXITY_MODEL,
        "messages": messages,
        "max_tokens": 1500,
        "temperature": 0.2,
        "return_citations": True,
        "search_recency_filter": "month",
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            "https://api.perplexity.ai/chat/completions",
            headers=headers,
            json=payload,
            timeout=aiohttp.ClientTimeout(total=60),
        ) as resp:
            if resp.status != 200:
                error_text = await resp.text()
                logger.error(f"Perplexity API error {resp.status}: {error_text}")
                raise RuntimeError(f"API error {resp.status}")
            data = await resp.json()
            content = data["choices"][0]["message"]["content"]

            # Append citations if present
            citations = data.get("citations", [])
            if citations:
                citation_block = "\n\n**Sources:**\n" + "\n".join(
                    f"[{i+1}] {url}" for i, url in enumerate(citations[:5])
                )
                content += citation_block

            return content


def split_message(text: str, limit: int = 1900) -> list[str]:
    """Split a long message into Discord-safe chunks."""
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


# In-memory conversation history per channel (last 10 turns)
conversation_history: dict[int, list[dict]] = {}
MAX_HISTORY = 10


def get_history(channel_id: int) -> list[dict]:
    return conversation_history.get(channel_id, [])


def add_to_history(channel_id: int, role: str, content: str):
    if channel_id not in conversation_history:
        conversation_history[channel_id] = []
    conversation_history[channel_id].append({"role": role, "content": content})
    # Keep only last MAX_HISTORY messages
    if len(conversation_history[channel_id]) > MAX_HISTORY * 2:
        conversation_history[channel_id] = conversation_history[channel_id][-MAX_HISTORY * 2:]


@bot.event
async def on_ready():
    logger.info(f"Logged in as {bot.user} (ID: {bot.user.id})")
    try:
        synced = await bot.tree.sync()
        logger.info(f"Synced {len(synced)} slash commands")
    except Exception as e:
        logger.error(f"Failed to sync commands: {e}")
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="your print layers 🖨️ | /ask"
        )
    )


@bot.event
async def on_message(message: discord.Message):
    """Respond when the bot is @mentioned."""
    if message.author.bot:
        return

    await bot.process_commands(message)

    # Only respond to @mentions
    if bot.user not in message.mentions:
        return

    # Strip the mention from the question
    question = message.content.replace(f"<@{bot.user.id}>", "").replace(f"<@!{bot.user.id}>", "").strip()
    if not question:
        await message.reply(
            "Hey! Ask me anything about 3D printing — settings, troubleshooting, materials, slicers, you name it.\n"
            "Example: `@PrintBot why is my PETG stringing so bad?`\n"
            "Or use `/ask` for a slash command."
        )
        return

    async with message.channel.typing():
        try:
            history = get_history(message.channel.id)
            messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history + [
                {"role": "user", "content": question}
            ]
            answer = await query_perplexity(messages)
            add_to_history(message.channel.id, "user", question)
            add_to_history(message.channel.id, "assistant", answer)

            chunks = split_message(answer)
            for i, chunk in enumerate(chunks):
                if i == 0:
                    await message.reply(chunk)
                else:
                    await message.channel.send(chunk)

        except Exception as e:
            logger.error(f"Error handling mention: {e}")
            await message.reply(
                "Something went wrong reaching the Perplexity API. Try again in a moment."
            )


# ── Slash Commands ──────────────────────────────────────────────────────────


@bot.tree.command(name="ask", description="Ask PrintBot a 3D printing question")
@app_commands.describe(question="Your 3D printing question")
async def ask(interaction: discord.Interaction, question: str):
    await interaction.response.defer(thinking=True)
    try:
        history = get_history(interaction.channel_id)
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history + [
            {"role": "user", "content": question}
        ]
        answer = await query_perplexity(messages)
        add_to_history(interaction.channel_id, "user", question)
        add_to_history(interaction.channel_id, "assistant", answer)

        chunks = split_message(answer)
        await interaction.followup.send(f"**Q: {question}**\n\n{chunks[0]}")
        for chunk in chunks[1:]:
            await interaction.followup.send(chunk)

    except Exception as e:
        logger.error(f"Error in /ask: {e}")
        await interaction.followup.send(
            "Something went wrong. Please try again in a moment."
        )


@bot.tree.command(name="troubleshoot", description="Diagnose a specific print failure")
@app_commands.describe(
    problem="Describe the print issue (e.g., 'stringing', 'warping', 'layer separation')",
    printer="Your printer model (e.g., Bambu P1S, Elegoo Neptune)",
    filament="Filament material and brand (e.g., Polymaker PETG)",
    settings="Current slicer settings if known (temp, speed, etc.)"
)
async def troubleshoot(
    interaction: discord.Interaction,
    problem: str,
    printer: str = "not specified",
    filament: str = "not specified",
    settings: str = "not specified"
):
    await interaction.response.defer(thinking=True)
    prompt = (
        f"Diagnose and fix this 3D printing problem:\n"
        f"Problem: {problem}\n"
        f"Printer: {printer}\n"
        f"Filament: {filament}\n"
        f"Current settings: {settings}\n\n"
        f"Provide a step-by-step diagnosis with specific fixes. Include recommended settings changes."
    )
    try:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        answer = await query_perplexity(messages)
        chunks = split_message(f"🔧 **Troubleshooting: {problem}**\n\n{answer}")
        await interaction.followup.send(chunks[0])
        for chunk in chunks[1:]:
            await interaction.followup.send(chunk)
    except Exception as e:
        logger.error(f"Error in /troubleshoot: {e}")
        await interaction.followup.send("Something went wrong. Please try again.")


@bot.tree.command(name="filament", description="Get info and settings for a filament material")
@app_commands.describe(
    material="Filament type (e.g., PETG, PPS-CF, PA6-GF, TPU, PLA)",
    printer="Your printer model (optional)"
)
async def filament_info(
    interaction: discord.Interaction,
    material: str,
    printer: str = "generic FDM printer"
):
    await interaction.response.defer(thinking=True)
    prompt = (
        f"Give me complete printing parameters and tips for {material} on a {printer}. Include:\n"
        f"- Hotend temperature range\n"
        f"- Bed temperature and surface type\n"
        f"- Print speed recommendations\n"
        f"- Enclosure requirements\n"
        f"- Drying requirements (temp + time)\n"
        f"- Common issues and how to avoid them\n"
        f"- Top brand recommendations with approximate pricing\n"
        f"- Mechanical properties summary (strength, flexibility, heat resistance)"
    )
    try:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        answer = await query_perplexity(messages)
        chunks = split_message(f"🧵 **{material} Filament Guide**\n\n{answer}")
        await interaction.followup.send(chunks[0])
        for chunk in chunks[1:]:
            await interaction.followup.send(chunk)
    except Exception as e:
        logger.error(f"Error in /filament: {e}")
        await interaction.followup.send("Something went wrong. Please try again.")


@bot.tree.command(name="calibrate", description="Get a calibration checklist for your printer")
@app_commands.describe(
    printer="Your printer model",
    what="What to calibrate (e.g., flow rate, PA, first layer, bed mesh, XY accuracy)"
)
async def calibrate(
    interaction: discord.Interaction,
    printer: str,
    what: str = "full calibration sequence"
):
    await interaction.response.defer(thinking=True)
    prompt = (
        f"Walk me through {what} calibration for the {printer}. "
        f"Give step-by-step instructions with specific test prints, measurement methods, "
        f"and how to apply the results in OrcaSlicer or Bambu Studio. "
        f"Include expected values and how to know when calibration is correct."
    )
    try:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        answer = await query_perplexity(messages)
        chunks = split_message(f"📐 **{what} — {printer}**\n\n{answer}")
        await interaction.followup.send(chunks[0])
        for chunk in chunks[1:]:
            await interaction.followup.send(chunk)
    except Exception as e:
        logger.error(f"Error in /calibrate: {e}")
        await interaction.followup.send("Something went wrong. Please try again.")


@bot.tree.command(name="compare", description="Compare two filament materials or printers")
@app_commands.describe(
    item_a="First material or printer to compare",
    item_b="Second material or printer to compare",
    use_case="What you're trying to accomplish (optional)"
)
async def compare(
    interaction: discord.Interaction,
    item_a: str,
    item_b: str,
    use_case: str = "general use"
):
    await interaction.response.defer(thinking=True)
    prompt = (
        f"Compare {item_a} vs {item_b} for {use_case}. "
        f"Give a structured comparison covering: print quality, strength, ease of use, "
        f"cost, use cases each excels at, and a clear recommendation."
    )
    try:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        answer = await query_perplexity(messages)
        chunks = split_message(f"⚖️ **{item_a} vs {item_b}**\n\n{answer}")
        await interaction.followup.send(chunks[0])
        for chunk in chunks[1:]:
            await interaction.followup.send(chunk)
    except Exception as e:
        logger.error(f"Error in /compare: {e}")
        await interaction.followup.send("Something went wrong. Please try again.")


@bot.tree.command(name="clear", description="Clear conversation history in this channel")
async def clear_history(interaction: discord.Interaction):
    conversation_history.pop(interaction.channel_id, None)
    await interaction.response.send_message(
        "Conversation history cleared. Starting fresh!", ephemeral=True
    )


@bot.tree.command(name="help", description="Show all PrintBot commands")
async def help_command(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🖨️ PrintBot — 3D Printing Assistant",
        description="Powered by Perplexity AI | Ask me anything about 3D printing!",
        color=0x00B4D8
    )
    embed.add_field(
        name="💬 @mention me",
        value="Just @PrintBot your question in any channel.\nExample: `@PrintBot why is my PETG warping?`",
        inline=False
    )
    embed.add_field(
        name="/ask `question`",
        value="Ask any 3D printing question",
        inline=False
    )
    embed.add_field(
        name="/troubleshoot `problem` `printer` `filament` `settings`",
        value="Diagnose print failures with step-by-step fixes",
        inline=False
    )
    embed.add_field(
        name="/filament `material` `printer`",
        value="Full settings guide for any filament material",
        inline=False
    )
    embed.add_field(
        name="/calibrate `printer` `what`",
        value="Step-by-step calibration instructions",
        inline=False
    )
    embed.add_field(
        name="/compare `item_a` `item_b` `use_case`",
        value="Compare filaments, printers, or slicers",
        inline=False
    )
    embed.add_field(
        name="/clear",
        value="Clear conversation history in this channel",
        inline=False
    )
    embed.set_footer(text="Bryce's 3D Prints | bryces3dprints.com")
    await interaction.response.send_message(embed=embed)


if __name__ == "__main__":
    bot.run(DISCORD_TOKEN, log_handler=None)
