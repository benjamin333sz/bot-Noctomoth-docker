# 🦋 Noctomoth — Discord Voice Bot

A mysterious voice-only bot that lurks in your Discord voice channels.

README NEED TO BE UPDATED 

---

## Features

| Command | What it does |
|---|---|
| `/start-noctomoth #channel` | Joins the channel and plays a random voice line every 2–5 min |
| `/start-noctomoth-listening #channel` | Joins, listens to the conversation, and picks contextual voice lines |
| `/stop-noctomoth` | Plays a goodbye line and leaves |

- Plays a **welcome line** from `voice-start/` on arrival
- Plays a **farewell line** from `voice-stop/` on departure
- Picks random lines from `voice-random/` during a session
- **Auto-disconnects** if the channel becomes empty
- Cannot write any text in the server

---

## Project structure

```
noctomoth/
├── bot.py               ← Main bot code
├── requirements.txt     ← Python dependencies
├── Dockerfile           ← Container definition
├── docker-compose.yml   ← Deployment config
├── .env.example         ← Environment variable template
├── voice-start/         ← Audio files played on join   (.mp3 / .wav / .ogg)
├── voice-stop/          ← Audio files played on leave
└── voice-random/        ← Audio files played during session
```

---

## Step 1 — Create the Discord application & bot

1. Go to <https://discord.com/developers/applications>
2. Click **New Application**, give it a name (e.g. *Noctomoth*)
3. Go to **Bot** → click **Add Bot**
4. Under **Privileged Gateway Intents** enable **Server Members Intent** and **Voice State Intent**
5. Copy the **Token** — you'll need it in `.env`
6. Go to **OAuth2 → URL Generator**
   - Scopes: `bot`, `applications.commands`
   - Bot permissions: `Connect`, `Speak`, `Use Voice Activity`
7. Open the generated URL in your browser to invite the bot to your server

---

## Step 2 — Prepare your voice files

Place your audio files (`.mp3`, `.wav`, or `.ogg`) in the three folders:

```
voice-start/    # e.g. arrival_1.mp3, arrival_2.mp3
voice-stop/     # e.g. farewell_1.mp3
voice-random/   # e.g. taunt_01.mp3, whisper_02.mp3 …
```

The filenames in `voice-random/` are sent to GPT when using listening mode,
so **descriptive names help** (e.g. `laugh_evil.mp3`, `who_is_there.mp3`).

---

## Step 3 — Configure environment

```bash
cp .env.example .env
# Edit .env and fill in your DISCORD_TOKEN (and OPENAI_API_KEY if using listening mode)
```

---

## Step 4 — Run with Docker

```bash
# Build and start
docker compose up -d

# View logs
docker compose logs -f

# Stop
docker compose down
```

---

## Running locally (without Docker)

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Set env vars
export DISCORD_TOKEN="your_token_here"
export OPENAI_API_KEY="sk-..."    # optional

python bot.py
```

You also need **ffmpeg** installed on your system:
- Ubuntu/Debian: `sudo apt install ffmpeg`
- macOS: `brew install ffmpeg`
- Windows: download from <https://ffmpeg.org/download.html> and add to PATH

---

## Environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `DISCORD_TOKEN` | ✅ | — | Your bot token |
| `OPENAI_API_KEY` | ⚠️ listening only | — | OpenAI key for contextual line selection |
| `INTERVAL_MIN` | ❌ | `120` | Minimum seconds between voice lines |
| `INTERVAL_MAX` | ❌ | `300` | Maximum seconds between voice lines |
| `VOICE_DIR_START` | ❌ | `voice-start` | Path to start audio folder |
| `VOICE_DIR_STOP` | ❌ | `voice-stop` | Path to stop audio folder |
| `VOICE_DIR_RANDOM` | ❌ | `voice-random` | Path to random audio folder |

---

## Listening mode — how it works

`/start-noctomoth-listening` activates the audio sink:
1. Discord streams PCM audio from all speakers in the channel
2. Every ~8 seconds of audio per user is transcribed via Google Speech Recognition (free, no key needed)
3. Every 2–5 min Noctomoth sends the last 6 transcribed snippets + the list of filenames in `voice-random/` to **GPT-4o-mini**
4. GPT picks the most fitting filename; Noctomoth plays it

> **Language:** The transcription defaults to French (`fr-FR`). To change it, edit the `language` parameter in `TranscriptionSink._transcribe()` in `bot.py`.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Bot joins but no sound | Check ffmpeg is installed and in PATH (or in Docker image) |
| `opus` error | `libopus-dev` must be installed (handled in Dockerfile) |
| Commands not showing up | Wait up to 1 hour for Discord to propagate slash commands globally, or use guild-scoped sync |
| Listening mode not working | Verify `OPENAI_API_KEY` is set and valid |
