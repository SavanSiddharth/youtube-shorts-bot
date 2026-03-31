"""
Telegram Bot for YouTube Shorts Generator.
Interactive inline-keyboard menus for format, crop, duration, captions, grade, and prompt.
Single-user bot — all requests are gated to TELEGRAM_USER_ID.
"""
import os
import json
import logging
import asyncio
import subprocess
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)
from airtable_client import AirtableClient
from worker import process_job

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────
BOT_TOKEN     = os.environ["TELEGRAM_BOT_TOKEN"]
ALLOWED_USER  = int(os.environ["TELEGRAM_USER_ID"])
AIRTABLE_KEY  = os.environ["AIRTABLE_API_KEY"]
AIRTABLE_BASE = os.environ["AIRTABLE_BASE_ID"]

airtable   = AirtableClient(AIRTABLE_KEY, AIRTABLE_BASE)
user_state: dict = {}   # simple in-memory flow state (single-user bot)

# ── Menu option definitions ───────────────────────────────────
FORMAT_OPTIONS = [
    ("hbp",          "🪝 Hook / Build / Payoff  (3-act story)"),
    ("single",       "▶️  Single Segment  (45-90s natural flow)"),
    ("highlight",    "✨ Highlight Reel  (5-8 best moments)"),
    ("talking_head", "🎤 Talking Head + B-roll"),
    ("all",          "🎲 ALL formats"),
]
CROP_OPTIONS = [
    ("hybrid",    "🤖 Hybrid — face tracking + saliency  [recommended]"),
    ("mediapipe", "👤 MediaPipe — face tracking only"),
    ("saliency",  "🎯 Saliency — best for action / B-roll"),
]
DURATION_OPTIONS = [
    ("30",  "30s  (quick clip)"),
    ("45",  "45s  (Instagram / TikTok)"),
    ("60",  "60s  (YouTube Shorts)"),
    ("75",  "75s  (longer arc)"),
    ("90",  "90s  (maximum)"),
]
CAPTION_OPTIONS = [
    ("none",          "🚫 OFF — no captions"),
    ("impact_white",  "💥 Impact White — bold white + outline  [default]"),
    ("tiktok_box",    "📱 TikTok Box — white on dark pill"),
    ("bold_yellow",   "⚡ Bold Yellow — bright + heavy outline"),
    ("minimal_top",   "🔝 Minimal Top — small text at top"),
    ("cinematic_sub", "🎬 Cinematic Sub — bottom box"),
]
GRADE_OPTIONS = [
    ("none",         "⚪ None — original colors"),
    ("teal_orange",  "🎨 Teal-Orange — warm skin  [default]"),
    ("cinematic",    "🎞️  Cinematic — soft contrast"),
    ("hdr_punch",    "💥 HDR Punch — vivid"),
    ("cold_blue",    "🧊 Cold Blue — dramatic"),
    ("warm_vintage", "🌅 Warm Vintage — film feel"),
]


# ── Helpers ───────────────────────────────────────────────────

def is_me(update: Update) -> bool:
    return update.effective_user.id == ALLOWED_USER


def _kb(options: list, prefix: str, cols: int = 1) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(label, callback_data=f"{prefix}:{val}")
        for val, label in options
    ]
    rows = [buttons[i : i + cols] for i in range(0, len(buttons), cols)]
    return InlineKeyboardMarkup(rows)


# ── Commands ──────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_me(update):
        return
    await update.message.reply_text(
        "🎬 <b>YouTube Shorts Bot</b>\n\n"
        "Send me a YouTube URL to begin.\n\n"
        "<b>Commands:</b>\n"
        "/start  — show this\n"
        "/queue  — pending approvals\n"
        "/cancel — cancel current job",
        parse_mode="HTML",
    )


async def cmd_queue(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_me(update):
        return
    records = airtable.get_pending()
    if not records:
        await update.message.reply_text("✅ No pending approvals.")
        return
    lines = ["📋 <b>Pending:</b>\n"]
    for r in records:
        f = r["fields"]
        lines.append(
            f"• {f.get('Formats','?')} — {f.get('URL','?')[:40]}... [{f.get('Status','?')}]"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_me(update):
        return
    user_state.pop(ALLOWED_USER, None)
    await update.message.reply_text("🚫 Cancelled. Send a URL to start fresh.")


async def cmd_skip(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_me(update):
        return
    state = user_state.get(ALLOWED_USER, {})
    if state.get("step") == "prompt":
        await _launch_job(update, ctx, custom_prompt="")
    else:
        await update.message.reply_text("Nothing to skip right now.")


# ── URL entry ─────────────────────────────────────────────────

async def handle_url(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_me(update):
        return
    url = update.message.text.strip()
    if not ("youtube.com" in url or "youtu.be" in url):
        await update.message.reply_text("❌ That doesn't look like a YouTube URL. Try again.")
        return
    user_state[ALLOWED_USER] = {"url": url, "step": "format"}
    await update.message.reply_text(
        f"📎 <code>{url}</code>\n\n<b>Step 1/5 — Pick a format:</b>",
        reply_markup=_kb(FORMAT_OPTIONS, "fmt"),
        parse_mode="HTML",
    )


# ── Step callbacks ────────────────────────────────────────────

async def cb_format(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != ALLOWED_USER:
        return
    val = q.data.split(":", 1)[1]
    user_state[ALLOWED_USER]["format"] = val
    user_state[ALLOWED_USER]["step"]   = "crop"
    label = next(l for v, l in FORMAT_OPTIONS if v == val)
    await q.edit_message_text(
        f"✅ Format: <b>{label}</b>\n\n<b>Step 2/5 — Crop / framing strategy:</b>",
        reply_markup=_kb(CROP_OPTIONS, "crop"),
        parse_mode="HTML",
    )


async def cb_crop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != ALLOWED_USER:
        return
    val = q.data.split(":", 1)[1]
    user_state[ALLOWED_USER]["crop"] = val
    user_state[ALLOWED_USER]["step"] = "duration"
    label = next(l for v, l in CROP_OPTIONS if v == val)
    await q.edit_message_text(
        f"✅ Crop: <b>{label}</b>\n\n<b>Step 3/5 — Minimum output duration:</b>",
        reply_markup=_kb(DURATION_OPTIONS, "dur", cols=2),
        parse_mode="HTML",
    )


async def cb_duration(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != ALLOWED_USER:
        return
    val = q.data.split(":", 1)[1]
    user_state[ALLOWED_USER]["duration"] = int(val)
    user_state[ALLOWED_USER]["step"]     = "captions"
    await q.edit_message_text(
        f"✅ Duration: <b>{val}s minimum</b>\n\n<b>Step 4/5 — Caption style:</b>",
        reply_markup=_kb(CAPTION_OPTIONS, "cap"),
        parse_mode="HTML",
    )


async def cb_captions(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != ALLOWED_USER:
        return
    val = q.data.split(":", 1)[1]
    user_state[ALLOWED_USER]["captions"] = val
    user_state[ALLOWED_USER]["step"]     = "grade"
    label = next(l for v, l in CAPTION_OPTIONS if v == val)
    await q.edit_message_text(
        f"✅ Captions: <b>{label}</b>\n\n<b>Step 5/5 — Color grade:</b>",
        reply_markup=_kb(GRADE_OPTIONS, "grade"),
        parse_mode="HTML",
    )


async def cb_grade(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != ALLOWED_USER:
        return
    val   = q.data.split(":", 1)[1]
    label = next(l for v, l in GRADE_OPTIONS if v == val)
    user_state[ALLOWED_USER]["grade"] = val
    user_state[ALLOWED_USER]["step"]  = "prompt"
    state = user_state[ALLOWED_USER]
    fl = next(l for v, l in FORMAT_OPTIONS  if v == state["format"])
    cl = next(l for v, l in CROP_OPTIONS    if v == state["crop"])
    ql = next(l for v, l in CAPTION_OPTIONS if v == state["captions"])
    await q.edit_message_text(
        f"✅ Grade: <b>{label}</b>\n\n"
        f"<b>Config summary:</b>\n"
        f"Format:   {fl}\n"
        f"Crop:     {cl}\n"
        f"Duration: {state['duration']}s\n"
        f"Captions: {ql}\n"
        f"Grade:    {label}\n\n"
        f"<b>Optional:</b> Type a custom prompt "
        f"(e.g. <i>\"focus on emotional moments\"</i>)\n"
        f"or /skip to start processing now:",
        parse_mode="HTML",
    )


# ── Prompt / launch ───────────────────────────────────────────

async def handle_prompt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_me(update):
        return
    state = user_state.get(ALLOWED_USER, {})
    if state.get("step") == "prompt":
        await _launch_job(update, ctx, custom_prompt=update.message.text.strip())
    elif state.get("step") == "revise_prompt":
        await handle_revise_prompt(update, ctx)


async def _launch_job(update: Update, ctx: ContextTypes.DEFAULT_TYPE, custom_prompt: str):
    state   = user_state.pop(ALLOWED_USER, {})
    url     = state["url"]
    fmt     = state.get("format", "single")
    formats = ["hbp", "single", "highlight", "talking_head"] if fmt == "all" else [fmt]
    job_cfg = {
        "formats":       formats,
        "crop_mode":     state.get("crop",     "hybrid"),
        "min_duration":  state.get("duration", 45),
        "caption_style": state.get("captions", "impact_white"),
        "color_grade":   state.get("grade",    "teal_orange"),
        "custom_prompt": custom_prompt,
    }
    record_id = airtable.create_job(url, formats, custom_prompt)
    await update.message.reply_text(
        f"🚀 <b>Job started!</b>\n\n"
        f"URL:      <code>{url[:60]}</code>\n"
        f"Format:   <code>{', '.join(formats)}</code>\n"
        f"Crop:     <code>{job_cfg['crop_mode']}</code>  "
        f"Duration: <code>{job_cfg['min_duration']}s</code>\n"
        f"Captions: <code>{job_cfg['caption_style']}</code>  "
        f"Grade:    <code>{job_cfg['color_grade']}</code>\n"
        f"Prompt:   <i>{custom_prompt or 'default'}</i>\n\n"
        f"⏳ Processing...",
        parse_mode="HTML",
    )
    asyncio.create_task(
        run_and_notify(ctx, update.effective_chat.id, record_id, url, job_cfg)
    )


# ── Background worker + Telegram notifications ────────────────

async def run_and_notify(ctx, chat_id, record_id, url, job_cfg):
    try:
        await ctx.bot.send_message(chat_id, "⚙️ Downloading & transcribing...")
        results = await asyncio.get_event_loop().run_in_executor(
            None, lambda: process_job(url, job_cfg, record_id)
        )
        for result in results:
            fmt = result.get("format", "?")
            if result.get("status") != "ok":
                await ctx.bot.send_message(
                    chat_id,
                    f"❌ <b>{fmt.upper()}</b> failed: {result.get('error', 'unknown')}",
                    parse_mode="HTML",
                )
                continue

            video    = result["output_path"]
            duration = result["duration"]
            at_id    = result.get("airtable_id", record_id)
            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✅ Approve & Post",
                                         callback_data=f"approve:{at_id}:{fmt}"),
                    InlineKeyboardButton("❌ Reject",
                                         callback_data=f"reject:{at_id}:{fmt}"),
                ],
                [InlineKeyboardButton("✏️ Revise prompt",
                                      callback_data=f"revise:{at_id}:{fmt}:{record_id}")],
            ])

            # Compress if > 45 MB
            video_size = os.path.getsize(video)
            if video_size > 45 * 1024 * 1024:
                await ctx.bot.send_message(
                    chat_id,
                    f"⚙️ Compressing ({video_size // 1024 // 1024} MB)..."
                )
                compressed = video.replace(".mp4", "_small.mp4")
                subprocess.run([
                    "ffmpeg", "-y", "-i", video,
                    "-c:v", "libx264", "-crf", "32",
                    "-preset", "fast", "-c:a", "aac", "-b:a", "96k",
                    "-vf", "scale=720:-2", compressed,
                ], stderr=subprocess.DEVNULL)
                if (os.path.exists(compressed)
                        and os.path.getsize(compressed) < 50 * 1024 * 1024):
                    video = compressed

            caption = (
                f"🎬 <b>{fmt.upper()}</b> — {duration:.0f}s\n"
                f"Source: <code>{url[:50]}</code>\n\n"
                f"Approve to post or reject to discard."
            )
            try:
                with open(video, "rb") as vf:
                    await ctx.bot.send_video(
                        chat_id, video=vf, caption=caption, parse_mode="HTML",
                        reply_markup=keyboard, supports_streaming=True,
                        read_timeout=120, write_timeout=120,
                    )
            except Exception:
                with open(video, "rb") as vf:
                    await ctx.bot.send_document(
                        chat_id, document=vf,
                        caption=caption + " (sent as file)",
                        parse_mode="HTML", reply_markup=keyboard,
                        read_timeout=120, write_timeout=120,
                    )

    except Exception as e:
        logger.exception("Worker failed")
        await ctx.bot.send_message(chat_id, f"💥 Processing failed: {e}")
        airtable.update_status(record_id, "Failed", notes=str(e))


# ── Approve / Reject / Revise ─────────────────────────────────

async def handle_approval(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.from_user.id != ALLOWED_USER:
        return
    parts  = q.data.split(":")
    action = parts[0]
    at_id  = parts[1]
    fmt    = parts[2]

    if action == "approve":
        await q.edit_message_caption(
            caption=(q.message.caption or "") + "\n\n⏳ Uploading...",
            parse_mode="HTML",
        )
        success, yt_url = _upload_to_youtube(at_id, fmt)
        if success:
            airtable.update_status(at_id, "Posted", yt_url=yt_url)
            await q.edit_message_caption(
                caption=(q.message.caption or "").replace("⏳ Uploading...", "")
                        + f"\n\n✅ Posted! {yt_url}",
                parse_mode="HTML",
            )
        else:
            await q.edit_message_caption(
                caption=(q.message.caption or "") + "\n\n❌ YouTube upload failed.",
                parse_mode="HTML",
            )

    elif action == "reject":
        airtable.update_status(at_id, "Rejected")
        await q.edit_message_caption(
            caption=(q.message.caption or "") + "\n\n🗑 Rejected.",
            parse_mode="HTML",
        )

    elif action == "revise":
        original_record = parts[3] if len(parts) > 3 else at_id
        user_state[ALLOWED_USER] = {
            "step":            "revise_prompt",
            "at_id":           at_id,
            "fmt":             fmt,
            "original_record": original_record,
        }
        await q.message.reply_text("✏️ Send a new prompt, or /skip to use defaults:")


async def handle_revise_prompt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    state      = user_state.pop(ALLOWED_USER, {})
    new_prompt = update.message.text.strip()
    at_id      = state["at_id"]
    fmt        = state["fmt"]
    orig_rec   = state["original_record"]
    rec        = airtable.get_record(orig_rec)
    url        = rec["fields"].get("URL", "")
    airtable.update_status(at_id, "Revising", notes=f"New prompt: {new_prompt}")
    await update.message.reply_text(
        f"🔄 Re-processing: <i>{new_prompt}</i>", parse_mode="HTML"
    )
    job_cfg = {
        "formats":       [fmt],
        "crop_mode":     "hybrid",
        "min_duration":  45,
        "caption_style": "impact_white",
        "color_grade":   "teal_orange",
        "custom_prompt": new_prompt,
    }
    asyncio.create_task(
        run_and_notify(ctx, update.effective_chat.id, at_id, url, job_cfg)
    )


# ── YouTube upload ────────────────────────────────────────────

def _upload_to_youtube(at_id: str, fmt: str):
    try:
        from youtube_uploader import upload_short
        rec   = airtable.get_record(at_id)
        video = rec["fields"].get("VideoPath", "")
        title = rec["fields"].get("Title", f"Short #{fmt}")
        url   = upload_short(video, title)
        return True, url
    except Exception as e:
        logger.error(f"YouTube upload failed: {e}")
        return False, ""


# ── Entry point ───────────────────────────────────────────────

def main():
    import time
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(30)
        .build()
    )

    app.add_handler(CommandHandler("start",  cmd_start))
    app.add_handler(CommandHandler("skip",   cmd_skip))
    app.add_handler(CommandHandler("queue",  cmd_queue))
    app.add_handler(CommandHandler("cancel", cmd_cancel))

    app.add_handler(CallbackQueryHandler(cb_format,       pattern="^fmt:"))
    app.add_handler(CallbackQueryHandler(cb_crop,         pattern="^crop:"))
    app.add_handler(CallbackQueryHandler(cb_duration,     pattern="^dur:"))
    app.add_handler(CallbackQueryHandler(cb_captions,     pattern="^cap:"))
    app.add_handler(CallbackQueryHandler(cb_grade,        pattern="^grade:"))
    app.add_handler(CallbackQueryHandler(handle_approval, pattern="^(approve|reject|revise):"))

    app.add_handler(MessageHandler(
        filters.TEXT & filters.Regex(r"https?://"), handle_url))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, handle_prompt))

    logger.info("Bot started.")
    time.sleep(2)
    app.run_polling(
        drop_pending_updates=True,
        allowed_updates=["message", "callback_query"],
    )


if __name__ == "__main__":
    main()
