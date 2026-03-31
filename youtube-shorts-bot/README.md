# 🎬 YouTube Shorts Bot

A fully automated pipeline that turns any YouTube video into polished, ready-to-post YouTube Shorts — controlled entirely through Telegram.

[![Python 3.11](https://img.shields.io/badge/python-3.11-blue)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED?logo=docker)](https://www.docker.com/)
[![Railway](https://img.shields.io/badge/deploy-Railway-purple)](https://railway.app/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

---

## What It Does

1. You send a YouTube URL to your private Telegram bot
2. A guided menu walks you through 5 choices (format, crop, duration, captions, color grade)
3. The pipeline downloads, transcribes, and uses an LLM to select the best moments
4. You receive the rendered vertical Short directly in Telegram for review
5. One tap to **Approve & Post** to YouTube, **Reject**, or **Revise** with a new prompt

---

## System Architecture

```
Telegram Bot (PTB)
       │
       ▼
    Worker
       │
       ├─── yt-dlp         → Download source video
       ├─── Groq Whisper   → Transcribe audio (cloud, no local GPU)
       ├─── Groq LLaMA 70B → Select story segments via LLM
       ├─── OpenCV + MediaPipe → Smart face-tracking crop → 9:16
       ├─── FFmpeg         → Cut, pace, stitch, color grade
       ├─── ASS captions   → Burned-in styled subtitles
       └─── YouTube API    → Upload on approval
```

---

## Features

### Four Output Formats
| Format | Description |
|---|---|
| **Hook / Build / Payoff** | 3-act story structure — hook grabs attention, build creates tension, payoff delivers the punch |
| **Single Segment** | Best continuous 45–90s stretch — most natural flow |
| **Highlight Reel** | 5–8 emotionally charged moments stitched together |
| **Talking Head + B-roll** | Alternating face shots and supporting footage |

### Smart Crop Engine
- **Hybrid** (default): face tracking → saliency fallback — always keeps the subject in frame
- **MediaPipe**: face-mesh landmark tracking only
- **Saliency**: spectral saliency map for action/B-roll content

### Caption Styles
Five burn-in styles with word-level timing (when available from Groq Whisper):
`impact_white` · `tiktok_box` · `bold_yellow` · `minimal_top` · `cinematic_sub`

### Color Grades
Six FFmpeg filter presets:
`teal_orange` · `cinematic` · `hdr_punch` · `cold_blue` · `warm_vintage` · `none`

### LLM Prompt Agent
Pass a free-text instruction like `"focus on emotional moments"` or `"avoid technical jargon"` — a Groq LLaMA call rewrites the selection rules before the story picker runs.

---

## Project Structure

```
youtube-shorts-bot/
│
├── bot/
│   ├── bot.py              # Telegram bot — menus, approval flow
│   ├── worker.py           # Bridges bot ↔ pipeline
│   └── airtable_client.py  # Approval queue via Airtable REST API
│
├── pipeline/
│   ├── main.py             # Full pipeline (download → render → output)
│   └── youtube_uploader.py # YouTube Data API v3 upload
│
├── docs/                   # Screenshots for README
├── Dockerfile
├── requirements.txt
├── .env.example            # Copy to .env and fill in your keys
└── README.md
```

---

## Quick Start

### 1. Prerequisites

- Python 3.11+
- FFmpeg installed and on your PATH
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A [Groq API key](https://console.groq.com) (free tier works)
- An Airtable base with a `Shorts Queue` table (see [Airtable Setup](#airtable-setup))

### 2. Clone & configure

```bash
git clone https://github.com/YOUR_USERNAME/youtube-shorts-bot.git
cd youtube-shorts-bot

cp .env.example .env
# Edit .env with your keys
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run locally

```bash
export $(cat .env | xargs)
python bot/bot.py
```

---

## Deployment on Railway

Railway is the recommended cloud host — it supports Docker deployments with persistent volumes and environment variable management.

### Step-by-step

1. **Create a Railway project** at [railway.app](https://railway.app) and connect your GitHub repo
2. Railway auto-detects the `Dockerfile` and builds it
3. Go to **Variables** and add all keys from `.env.example`:

| Variable | Where to get it |
|---|---|
| `TELEGRAM_BOT_TOKEN` | [@BotFather](https://t.me/BotFather) |
| `TELEGRAM_USER_ID` | [@userinfobot](https://t.me/userinfobot) |
| `GROQ_API_KEY` | [console.groq.com](https://console.groq.com) |
| `AIRTABLE_API_KEY` | Airtable account → API |
| `AIRTABLE_BASE_ID` | From your base URL |
| `YOUTUBE_COOKIES_B64` | See [Cookies Setup](#youtube-cookies-setup) |

4. Click **Deploy** — the bot starts automatically

### Persistent storage

Add a Railway Volume mounted at `/app/sessions` so in-progress jobs survive redeploys.

---

## YouTube Credentials Setup

YouTube upload requires OAuth2. Run this **once on your local machine**:

```bash
# 1. Download client_secret.json from Google Cloud Console
#    APIs & Services → Credentials → OAuth 2.0 Client IDs → Download

# 2. Run the auth flow
python pipeline/youtube_uploader.py --auth

# 3. This creates youtube_credentials.json
#    Upload it to your server / Railway volume, or encode it:
base64 -i youtube_credentials.json | pbcopy   # macOS — paste into Railway variable
```

Set `YOUTUBE_CREDENTIALS_FILE=/app/youtube_credentials.json` in your environment.

---

## YouTube Cookies Setup

yt-dlp needs cookies to download age-gated or signed-in content from cloud IPs:

```bash
# Install the "Get cookies.txt LOCALLY" Chrome extension
# Export cookies from youtube.com

# Encode to base64:
base64 -i youtube_cookies.txt | pbcopy    # macOS
base64 youtube_cookies.txt | clip         # Windows PowerShell

# Paste into Railway variable: YOUTUBE_COOKIES_B64
```

---

## Airtable Setup

Create a base called **Shorts Queue** with these fields:

| Field | Type |
|---|---|
| URL | Single line text |
| Formats | Single line text |
| Status | Single select: Processing / Awaiting Approval / Posted / Rejected / Failed |
| CustomPrompt | Long text |
| VideoPath | Single line text |
| Duration | Number |
| ParentJob | Single line text |
| YouTubeURL | URL |
| Notes | Long text |
| CreatedAt | Date/time |
| UpdatedAt | Date/time |

---

## Telegram Bot Commands

| Command | Action |
|---|---|
| `/start` | Show welcome message |
| `/queue` | List pending approvals |
| `/cancel` | Cancel current in-progress flow |
| `/skip` | Skip custom prompt step and start processing immediately |

---

## Background Music

Drop any `.mp3` or `.wav` files into `/app/music/` (or `./music/` locally). The pipeline:
- Auto-picks a random track
- Applies sidechain compression (voice ducks music automatically)
- Mixes at 18% music / 180% voice volume

---

## Tech Stack

| Layer | Technology |
|---|---|
| Bot framework | [python-telegram-bot 21](https://python-telegram-bot.org/) |
| LLM / story selection | [Groq](https://groq.com/) — LLaMA 3.3 70B |
| Transcription | [Groq Whisper](https://console.groq.com/) — whisper-large-v3-turbo |
| Video download | [yt-dlp](https://github.com/yt-dlp/yt-dlp) |
| Video processing | [FFmpeg](https://ffmpeg.org/) |
| Face tracking | [MediaPipe](https://mediapipe.dev/) FaceMesh |
| Saliency crop | OpenCV StaticSaliencySpectralResidual |
| Captions | ASS subtitle burn-in via FFmpeg |
| Approval queue | [Airtable](https://airtable.com/) REST API |
| YouTube upload | [YouTube Data API v3](https://developers.google.com/youtube/v3) |
| Cloud deploy | [Railway](https://railway.app/) + Docker |

---

## Environment Variables Reference

| Variable | Required | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | ✅ | Bot token from BotFather |
| `TELEGRAM_USER_ID` | ✅ | Your Telegram user ID (bot is single-user) |
| `GROQ_API_KEY` | ✅ | Groq API key for LLM + Whisper |
| `AIRTABLE_API_KEY` | ✅ | Airtable personal access token |
| `AIRTABLE_BASE_ID` | ✅ | Your Airtable base ID |
| `YOUTUBE_CREDENTIALS_FILE` | ✅ for upload | Path to OAuth2 credentials JSON |
| `YOUTUBE_COOKIES_B64` | Recommended | Base64-encoded cookies for yt-dlp |
| `YTDLP_PROXY` | Optional | Proxy URL (helps on cloud IPs) |
| `YOUTUBE_VISITOR_DATA` | Optional | PO Token visitor data |
| `YOUTUBE_PO_TOKEN` | Optional | PO Token for bot-detection bypass |
| `FFMPEG_PATH` | Optional | Custom ffmpeg binary path (default: `ffmpeg`) |
| `PIPELINE_DIR` | Optional | Path to pipeline/ dir (default: `/app/pipeline`) |

---

## License

MIT — see [LICENSE](LICENSE)

---

## Author

Built by [Your Name](https://github.com/YOUR_USERNAME) as a personal productivity tool for automated short-form content creation.
