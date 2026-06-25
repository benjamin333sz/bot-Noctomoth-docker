"""
Noctomoth Discord Bot
A voice-only bot that joins voice channels, plays random voice lines,
and optionally listens to conversations to give contextual responses.
"""

import os
import random
import asyncio
import logging
import discord
from discord.ext import commands
from discord import app_commands
from discord import FFmpegPCMAudio

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("noctomoth")

# ── Config from environment ───────────────────────────────────────────────────
DISCORD_TOKEN   = os.environ["DISCORD_TOKEN"]
VOICE_DIR_START  = os.environ.get("VOICE_DIR_START",  "voice-start")
VOICE_DIR_STOP   = os.environ.get("VOICE_DIR_STOP",   "voice-stop")
VOICE_DIR_RANDOM = os.environ.get("VOICE_DIR_RANDOM", "voice-random")
INTERVAL_MIN     = int(os.environ.get("INTERVAL_MIN", "20"))   # seconds
INTERVAL_MAX     = int(os.environ.get("INTERVAL_MAX", "50"))   # seconds

AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".flac", ".m4a"}

# ── Helpers ───────────────────────────────────────────────────────────────────

def list_voices(folder: str) -> list[str]:
    """Return absolute paths of all audio files in *folder*."""
    if not os.path.isdir(folder):
        log.warning("Voice folder not found: %s", folder)
        return []
    files = [
        os.path.join(folder, f)
        for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in AUDIO_EXTENSIONS
    ]
    return files


def pick_voice(folder: str) -> str | None:
    files = list_voices(folder)
    if not files:
        log.error("No audio files in folder: %s", folder)
        return None
    return random.choice(files)



async def play_audio(vc: discord.VoiceClient, filepath: str) -> bool:
    """
    Play audio. Returns True if successful, False if failed.
    Logs FFmpeg diagnostics to help debug codec issues.
    """
    if not filepath or not os.path.isfile(filepath):
        log.error("Audio file missing: %s", filepath)
        return False
    
    # Ensure we are not already playing
    if vc.is_playing():
        log.debug("Stopping currently playing audio before starting new playback")
        vc.stop()
    
    try:
        log.info("[AUDIO_DIAG] Initializing playback for: %s", filepath)
        log.info("[AUDIO_DIAG] Voice client state - connected: %s, playing: %s",
                 vc.is_connected(), vc.is_playing())
        
        # FFmpegPCMAudio will use ffmpeg to encode to opus
        # Log the initialization
        source = FFmpegPCMAudio(filepath)
        log.info("[AUDIO_DIAG] FFmpegPCMAudio source created successfully")
        
        event = asyncio.Event()
        
        # Define the callback to set the event and log result
        def after(error):
            if error:
                log.error("[AUDIO_ERROR] Playback callback error: %s", error)
            else:
                log.info("[AUDIO_DIAG] Playback completed successfully")
            event.set()

        log.info("[AUDIO_DIAG] Starting voice playback")
        vc.play(source, after=after)
        
        # Wait for playback to finish
        log.info("[AUDIO_DIAG] Waiting for playback to finish...")
        await event.wait()
        log.info("[AUDIO_DIAG] Playback finished")
        return True
        
    except Exception as e:
        log.error("[AUDIO_ERROR] Exception during playback: %s", e)
        import traceback
        log.error("[AUDIO_ERROR] Traceback: %s", traceback.format_exc())
        return False

# ── Bot state ─────────────────────────────────────────────────────────────────

class NoctomothState:
    """Holds per-guild runtime state."""

    def __init__(self):
        self.voice_client:  discord.VoiceClient | None = None
        self.loop_task:     asyncio.Task | None         = None


# ── Bot ───────────────────────────────────────────────────────────────────────

intents = discord.Intents.default()
intents.voice_states = True
intents.message_content = True  # Suppress spurious warning about message content intent

bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

# guild_id -> NoctomothState
_states: dict[int, NoctomothState] = {}


def get_state(guild_id: int) -> NoctomothState:
    if guild_id not in _states:
        _states[guild_id] = NoctomothState()
    return _states[guild_id]


# ── Voice loop tasks ──────────────────────────────────────────────────────────

async def random_loop(guild_id: int) -> None:
    """Every 2–5 min play a random voice line (no listening)."""
    state = get_state(guild_id)
    try:
        while True:
            delay = random.randint(INTERVAL_MIN, INTERVAL_MAX)
            log.info("[guild %d] Next random voice in %ds", guild_id, delay)
            await asyncio.sleep(delay)
            vc = state.voice_client
            if vc is None or not vc.is_connected():
                log.info("[guild %d] Voice client disconnected, stopping loop", guild_id)
                break
            path = pick_voice(VOICE_DIR_RANDOM)
            if path:
                log.info("[guild %d] Playing random: %s", guild_id, path)
                await play_audio(vc, path)
    except asyncio.CancelledError:
        log.info("[guild %d] Random loop cancelled", guild_id)
    finally:
        # Cleanup state if still set
        if state.voice_client and not state.voice_client.is_connected():
            log.info("[guild %d] Cleaning up disconnected voice client", guild_id)
            state.voice_client = None
            state.loop_task = None








# ── Shared join/start logic ───────────────────────────────────────────────────

async def _join_and_start(
    interaction: discord.Interaction,
    channel: discord.VoiceChannel,
) -> None:
    guild_id = interaction.guild_id
    state = get_state(guild_id)

    # 1. IMMEDIATELY defer the interaction to prevent 3-second timeout
    # Discord interactions expire if we don't respond within 3 seconds
    await interaction.response.defer(ephemeral=True)

    # 2. Clean up existing state
    if state.voice_client:
        if state.loop_task and not state.loop_task.done():
            state.loop_task.cancel()
            try:
                await state.loop_task
            except asyncio.CancelledError:
                pass
        
        if state.voice_client.is_connected():
            await state.voice_client.disconnect(force=True)
        
        state.voice_client = None
        state.loop_task = None
        log.info("[guild %d] Cleaned up stale voice state.", guild_id)

    # 3. Check permissions
    perms = channel.permissions_for(interaction.guild.me)
    if not perms.connect or not perms.speak:
        await interaction.followup.send(
            "❌ I don't have permission to join or speak in that channel.",
            ephemeral=True,
        )
        return

    # 4. Connect with a small delay to prevent race conditions
    try:
        vc = await channel.connect(reconnect=False, timeout=10.0)
    except Exception as exc:
        await interaction.followup.send(f"❌ Could not connect: {exc}", ephemeral=True)
        return

    state.voice_client = vc
    log.info("[guild %d] Connected to voice.", guild_id)

    # 4.5. Wait a bit to allow voice connection to fully stabilize
    # This helps prevent race conditions during playback initialization
    await asyncio.sleep(0.5)
    log.info("[guild %d] Voice connection stabilization delay complete.", guild_id)

    # 5. Play start voice line
    start_path = pick_voice(VOICE_DIR_START)
    if start_path:
        # If play fails, we don't fail the whole command, just log it
        if not await play_audio(vc, start_path):
            log.warning("[guild %d] Failed to play start voice line.", guild_id)
    else:
        log.warning("[guild %d] No start voice line found.", guild_id)

    # 6. Verify connection is still alive before starting loop
    if not vc.is_connected():
        state.voice_client = None
        await interaction.followup.send(
            "❌ Voice connection lost immediately after joining.",
            ephemeral=True,
        )
        return

    # 7. Start random loop
    state.loop_task = asyncio.create_task(random_loop(guild_id))

    await interaction.followup.send(
        f"✅ Noctomoth has entered **{channel.name}** in random mode 🎲.",
        ephemeral=True,
    )
    log.info("[guild %d] Started in %s (random mode)", guild_id, channel.name)


# ── Slash commands ────────────────────────────────────────────────────────────

@tree.command(name="start-noctomoth", description="Noctomoth enters the voice channel (random voice lines every 2–5 min).")
@app_commands.describe(channel="The voice channel Noctomoth should join")
async def cmd_start(
    interaction: discord.Interaction,
    channel: discord.VoiceChannel,
) -> None:
    await _join_and_start(interaction, channel)


@tree.command(name="stop-noctomoth", description="Noctomoth leaves the voice channel.")
async def cmd_stop(interaction: discord.Interaction) -> None:
    guild_id = interaction.guild_id
    state    = get_state(guild_id)

    if not state.voice_client or not state.voice_client.is_connected():
        # Clean up stale state if it exists
        if state.voice_client or state.loop_task:
            log.info("[guild %d] Cleaning up stale state", guild_id)
            if state.loop_task and not state.loop_task.done():
                state.loop_task.cancel()
            state.voice_client = None
            state.loop_task = None
        
        await interaction.response.send_message(
            "⚠️ Noctomoth is not currently in a voice channel.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)

    # Play stop line before leaving
    stop_path = pick_voice(VOICE_DIR_STOP)
    if stop_path:
        await play_audio(state.voice_client, stop_path)

    # Cancel loop
    if state.loop_task and not state.loop_task.done():
        state.loop_task.cancel()
    state.loop_task = None

    await state.voice_client.disconnect()
    state.voice_client = None

    await interaction.followup.send("👋 Noctomoth has left the channel.", ephemeral=True)
    log.info("[guild %d] Stopped and disconnected.", guild_id)


# ── Bot events ────────────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    log.info("Logged in as %s (id=%d)", bot.user, bot.user.id)
    try:
        synced = await tree.sync()
        log.info("Synced %d slash command(s).", len(synced))
    except Exception as exc:
        log.error("Failed to sync commands: %s", exc)


@bot.event
async def on_voice_state_update(
    member: discord.Member,
    before: discord.VoiceState,
    after: discord.VoiceState,
):
    """Auto-disconnect if Noctomoth is alone in the channel."""
    if member.bot:
        return
    guild_id = member.guild.id
    state    = get_state(guild_id)
    vc       = state.voice_client
    if vc and vc.is_connected():
        # If everyone left Noctomoth's channel
        if len(vc.channel.members) == 1:  # only the bot itself remains
            log.info("[guild %d] Channel empty, auto-disconnecting.", guild_id)
            stop_path = pick_voice(VOICE_DIR_STOP)
            if stop_path:
                await play_audio(vc, stop_path)
            if state.loop_task and not state.loop_task.done():
                state.loop_task.cancel()
            state.loop_task = None
            await vc.disconnect()
            state.voice_client = None


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)