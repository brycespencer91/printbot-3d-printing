# PrintBot — 3D Printing Discord Bot

A Discord bot powered by Perplexity AI, purpose-built for 3D printing communities. Responds to @mentions and slash commands with expert answers on filaments, troubleshooting, calibration, slicers, and more.

## Features

- **@mention** the bot in any channel for a conversational answer
- **`/ask`** — General 3D printing question
- **`/troubleshoot`** — Diagnose print failures (stringing, warping, layer adhesion, etc.)
- **`/filament`** — Full settings guide for any material (PLA, PETG, PPS-CF, PA6-GF, TPU...)
- **`/calibrate`** — Step-by-step calibration (flow rate, pressure advance, XY accuracy...)
- **`/compare`** — Side-by-side comparison of filaments or printers
- **`/clear`** — Reset conversation history in a channel
- **`/help`** — Show all commands

## Setup

### 1. Create a Discord Application

1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Click **New Application** → name it `PrintBot`
3. Go to **Bot** tab → click **Add Bot**
4. Under **Privileged Gateway Intents**, enable:
   - **Message Content Intent**
   - **Server Members Intent** (optional)
5. Click **Reset Token** → copy the token

### 2. Get a Perplexity API Key

1. Go to [console.perplexity.ai](https://console.perplexity.ai)
2. Sign in → **API Keys** → **Generate**
3. Copy the key

### 3. Deploy to Railway

1. Push this repo to GitHub
2. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo**
3. Add environment variables:
   - `DISCORD_TOKEN` = your Discord bot token
   - `PERPLEXITY_API_KEY` = your Perplexity API key
   - `PERPLEXITY_MODEL` = `sonar-pro`
4. Railway auto-detects `Procfile` and starts the bot

### 4. Invite Bot to Server

In the Discord Developer Portal:
1. Go to **OAuth2** → **URL Generator**
2. Check **bot** and **applications.commands** under Scopes
3. Under Bot Permissions, check:
   - Send Messages
   - Read Messages/View Channels
   - Read Message History
   - Use Slash Commands
   - Embed Links
   - Attach Files
4. Copy the generated URL and open it → select your server

## Environment Variables

| Variable | Description |
|----------|-------------|
| `DISCORD_TOKEN` | Bot token from Discord Developer Portal |
| `PERPLEXITY_API_KEY` | API key from console.perplexity.ai |
| `PERPLEXITY_MODEL` | Model to use (default: `sonar-pro`) |
