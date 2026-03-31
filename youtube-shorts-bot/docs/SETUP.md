# Detailed Setup Guide

## 1. Telegram Bot

1. Open [@BotFather](https://t.me/BotFather) and run `/newbot`
2. Give it a name and username
3. Copy the **bot token** → `TELEGRAM_BOT_TOKEN`
4. Open [@userinfobot](https://t.me/userinfobot) → it replies with your user ID → `TELEGRAM_USER_ID`

---

## 2. Groq API Key

1. Create a free account at [console.groq.com](https://console.groq.com)
2. Go to **API Keys** → Create new key
3. Copy it → `GROQ_API_KEY`

Free tier gives you generous rate limits for both LLaMA 70B and Whisper.

---

## 3. Airtable

### Create the base

1. Create a new Airtable base called anything you like
2. Rename the default table to **Shorts Queue**
3. Add these fields:

```
URL            Single line text
Formats        Single line text
Status         Single select
               Options: Processing, Awaiting Approval, Posted, Rejected, Failed, Revising, Done
CustomPrompt   Long text
VideoPath      Single line text
Duration       Number (integer)
ParentJob      Single line text
YouTubeURL     URL
Notes          Long text
CreatedAt      Date (include time, use ISO 8601)
UpdatedAt      Date (include time, use ISO 8601)
```

### Get your credentials

- **API Key**: Account → Developer hub → Personal access token → Create with `data.records:read` + `data.records:write`
- **Base ID**: Open your base in browser → the URL is `airtable.com/YOUR_BASE_ID/...`

---

## 4. YouTube Upload Setup

### Google Cloud Console

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project
3. Enable the **YouTube Data API v3**
4. Go to **APIs & Services → Credentials**
5. Create **OAuth 2.0 Client ID** → Desktop app
6. Download the JSON → save as `client_secret.json`

### Run the auth flow (local machine only)

```bash
pip install google-auth-oauthlib google-api-python-client
python pipeline/youtube_uploader.py --auth
```

A browser window opens — log in with the YouTube account you want to post to.
This creates `youtube_credentials.json` in the current directory.

### Upload to server

**Option A — Copy to Railway volume:**
```bash
railway volume cp youtube_credentials.json /app/youtube_credentials.json
```

**Option B — Encode as environment variable:**
```bash
# macOS
base64 -i youtube_credentials.json | pbcopy

# Linux
base64 youtube_credentials.json | xclip -selection clipboard

# Windows (PowerShell)
[Convert]::ToBase64String([IO.File]::ReadAllBytes("youtube_credentials.json")) | Set-Clipboard
```
Paste into a Railway variable called `YOUTUBE_CREDENTIALS_B64`.
Then add this to your `Dockerfile` or entrypoint:
```bash
echo $YOUTUBE_CREDENTIALS_B64 | base64 -d > /app/youtube_credentials.json
```

---

## 5. YouTube Cookies (for yt-dlp)

Cloud server IPs are often blocked by YouTube. Cookies from your browser fix this.

1. Install the [**Get cookies.txt LOCALLY**](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) Chrome extension
2. Go to youtube.com while logged in
3. Click the extension → Export → save as `youtube_cookies.txt`
4. Encode and add to Railway:

```bash
# macOS
base64 -i youtube_cookies.txt | pbcopy

# Linux
base64 youtube_cookies.txt
```

Paste into `YOUTUBE_COOKIES_B64` in Railway variables.

---

## 6. Railway Deployment

### First deploy

```bash
# Install Railway CLI
npm i -g @railway/cli

# Login
railway login

# Link your repo
railway link

# Set environment variables (or do it in the web UI)
railway variables set TELEGRAM_BOT_TOKEN=xxx
railway variables set TELEGRAM_USER_ID=xxx
# ... etc

# Deploy
railway up
```

### Add a persistent volume

In the Railway web UI:
1. Click your service → **Volumes**
2. Add a volume mounted at `/app/sessions`

This ensures in-progress pipeline jobs survive redeploys.

### View logs

```bash
railway logs --tail
```

---

## 7. Adding Background Music

Drop `.mp3` or `.wav` files into the `music/` directory:

```bash
# Copy to Railway volume
railway volume cp my_track.mp3 /app/music/my_track.mp3
```

The pipeline auto-picks a random track and applies sidechain ducking (voice ducks music).

To disable music entirely: set `MUSIC_FOLDER` to an empty/nonexistent path in your env.

---

## Troubleshooting

### Bot doesn't respond
- Confirm `TELEGRAM_USER_ID` matches your actual Telegram ID (get it from @userinfobot)
- Check Railway logs: `railway logs --tail`

### yt-dlp download fails with 403 / bot detection
- Make sure `YOUTUBE_COOKIES_B64` is set and fresh (cookies expire — re-export monthly)
- Try adding a proxy: `YTDLP_PROXY=socks5://user:pass@host:port`

### Groq rate limit errors
- The pipeline has built-in retry + backoff (65s wait on 429)
- Free tier handles most videos fine; upgrade if processing many formats in parallel

### MediaPipe not available
- The crop engine auto-falls back to saliency if MediaPipe fails to import
- This is expected on some Railway/Docker configurations — the Short still renders fine

### YouTube upload fails: "credentials missing or expired"
- Re-run the auth flow locally and re-upload `youtube_credentials.json`
- OAuth tokens expire after ~1 year but refresh automatically if the refresh token is present
