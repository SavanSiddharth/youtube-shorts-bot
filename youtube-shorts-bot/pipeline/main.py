import os, sys, subprocess, json, re, signal, argparse, shutil, random, time
import cv2
import numpy as np
import requests
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import List, Optional

# ═══════════════════════════════════════════════════
#  CONFIG  — edit these
# ═══════════════════════════════════════════════════
# ── CLOUD FIX 1: was hardcoded key ──
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")

# ── CLOUD FIX 2: was Windows path ──
FFMPEG  = os.environ.get("FFMPEG_PATH", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE_PATH", "ffprobe")

GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_URL   = "https://api.groq.com/openai/v1/chat/completions"

TARGET_W       = 1080
TARGET_H       = 1920
SAMPLE_EVERY   = 6
SMOOTH_SIGMA   = 45
SALIENCY_SCALE = 0.25

# ── Fonts ── CLOUD FIX 3: Linux paths instead of Windows ──
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/ttf-bitstream-vera/VeraBd.ttf",
]

MAX_WORDS_LINE = 4

SILENCE_THRESH  = "-35dB"
SILENCE_MIN_DUR = 0.3
SPEED_FACTOR    = 1.07

# ── Music ────────────────────────────────────────────
MUSIC_PATH      = None
MUSIC_FOLDER    = "/app/music"
MUSIC_VOLUME    = 0.18
VOICE_BOOST     = 1.8

# ── Transitions ─────────────────────────────────────
TRANSITION_DUR  = 0.25
TRANSITION_PREF = ["zoomblur", "wipeleft", "fade"]

# ── Color grade ─────────────────────────────────────
COLOR_GRADE_PRESETS = {
    "none":         "",
    "teal_orange":  "colorbalance=rs=0.06:gs=-0.03:bs=-0.08:ms=0.04:gm=-0.02:bm=-0.04,curves=all='0/0 0.45/0.52 1/1',vignette=PI/5",
    "cinematic":    "curves=all='0/0.04 0.5/0.55 1/0.96',colorbalance=rs=0.05:bs=-0.05:gm=-0.02,vignette=PI/6",
    "hdr_punch":    "eq=contrast=1.12:brightness=0.02:saturation=1.18,curves=all='0/0 0.4/0.48 1/1',vignette=PI/7",
    "cold_blue":    "colorbalance=rs=-0.08:gs=-0.02:bs=0.10:rm=0.04:bm=0.06,curves=all='0/0 0.45/0.50 1/1',vignette=PI/5",
    "warm_vintage": "colorbalance=rs=0.10:gs=0.03:bs=-0.08:rm=0.06:gm=0.02:bm=-0.04,vignette=PI/4",
}
COLOR_GRADE_DEFAULT = "teal_orange"

# ── Caption styles ───────────────────────────────────
# ASS colour format: &HAABBGGRR  (alpha, blue, green, red -- reversed!)
# Alignment=2  bottom-center  |  Alignment=10 top-center
# All sizes are in the 1080x1920 coordinate space
CAPTION_STYLES = {
    "none": None,

    "impact_white": {
        "label":         "Impact White -- classic bold white + thick black outline [default]",
        "fontname":      "Barlow Semi Condensed",   # falls back to system font
        "fontsize":      88,
        "primary":       "&H00FFFFFF",   # white
        "outline_color": "&H00000000",   # black
        "back_color":    "&H00000000",
        "bold":          1,
        "border_style":  1,              # 1=outline+shadow, 3=opaque box
        "outline":       5,              # outline thickness px
        "shadow":        2,
        "alignment":     2,              # bottom-center
        "margin_v":      220,            # px from bottom edge
        "uppercase":     True,
        "kw_primary":    "&H0000FFFF",   # yellow keywords (ASS BGR -> yellow)
    },

    "tiktok_box": {
        "label":         "TikTok Box -- white text on semi-transparent black pill",
        "fontname":      "Barlow Semi Condensed",
        "fontsize":      82,
        "primary":       "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color":    "&H99000000",   # semi-transparent black box
        "bold":          1,
        "border_style":  3,              # opaque box background
        "outline":       12,             # box padding
        "shadow":        0,
        "alignment":     2,
        "margin_v":      220,
        "uppercase":     False,
        "kw_primary":    "&H0000D7FF",   # gold
    },

    "bold_yellow": {
        "label":         "Bold Yellow -- bright yellow, heavy black outline",
        "fontname":      "Barlow Semi Condensed",
        "fontsize":      92,
        "primary":       "&H0000FFFF",   # yellow  (ASS: BB=00 GG=FF RR=FF -> yellow)
        "outline_color": "&H00000000",
        "back_color":    "&H00000000",
        "bold":          1,
        "border_style":  1,
        "outline":       6,
        "shadow":        3,
        "alignment":     2,
        "margin_v":      220,
        "uppercase":     True,
        "kw_primary":    "&H00FFFFFF",   # white keywords
    },

    "minimal_top": {
        "label":         "Minimal Top -- small clean text at top of frame",
        "fontname":      "Inter",
        "fontsize":      60,
        "primary":       "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color":    "&H88000000",
        "bold":          0,
        "border_style":  3,
        "outline":       10,
        "shadow":        0,
        "alignment":     8,              # top-center
        "margin_v":      80,
        "uppercase":     False,
        "kw_primary":    "&H0000D7FF",
    },

    "cinematic_sub": {
        "label":         "Cinematic Sub -- bottom subtitle, box background",
        "fontname":      "Inter",
        "fontsize":      70,
        "primary":       "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color":    "&HCC000000",
        "bold":          0,
        "border_style":  3,
        "outline":       14,
        "shadow":        0,
        "alignment":     2,
        "margin_v":      100,
        "uppercase":     False,
        "kw_primary":    "&H00FF9F00",
    },
}

CAPTION_STYLE_DEFAULT = "impact_white"

# ── faster-whisper ───────────────────────────────────
WHISPER_MODEL   = "base"
WHISPER_DEVICE  = "auto"

FORMAT_DURATIONS = {
    "hbp":          {"hook": (12,20), "build": (15,28), "payoff": (15,25)},
    "highlight":    {"moment": (6,14)},
    "single":       {"segment": (45,90)},
    "talking_head": {"segment": (8,18)},
}
ALL_FORMATS    = ["hbp", "single", "highlight", "talking_head"]
FORMAT_LABELS  = {
    "hbp":          "Hook / Build / Payoff  (3-act motivational story)",
    "single":       "Single continuous segment  (45-90s, most natural flow)",
    "highlight":    "Highlight reel  (5-8 best emotional moments)",
    "talking_head": "Talking head + B-roll  (alternating face / footage)",
}

GROQ_INTER_REQUEST_DELAY = 3
_active_session_dir: Optional[Path] = None


def _llm_output_dir() -> str:
    base = _active_session_dir if _active_session_dir else Path(".")
    p = base / "llm_output"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def _find_font() -> Optional[str]:
    for candidate in FONT_CANDIDATES:
        if os.path.exists(candidate):
            return candidate
    print("  WARN: No font found in FONT_CANDIDATES -- check your font paths!")
    return None


# ===================================================
#  USER CONFIG
# ===================================================
@dataclass
class UserConfig:
    formats:        List[str]    = field(default_factory=lambda: ["hbp"])
    crop_mode:      str          = "hybrid"
    min_duration:   int          = 45
    custom_prompt:  str          = ""
    url:            str          = ""
    resume_dir:     str          = ""
    dry_run:        bool         = False
    color_grade:    str          = ""
    caption_style:  str          = ""
    chat_id:        Optional[int]= None
    extra:          dict         = field(default_factory=dict)


# ===================================================
#  TERMINAL MENU
# ===================================================
def get_user_config(args) -> UserConfig:
    cfg = UserConfig()
    if args.url:      cfg.url        = args.url
    if args.resume:   cfg.resume_dir = args.resume; return cfg
    if args.dry_run:  cfg.dry_run    = True

    _banner("YouTube Shorts Generator  v8")

    if not cfg.url:
        print()
        cfg.url = input("  Paste YouTube URL: ").strip()

    _section("REEL FORMAT  (numbers separated by spaces, or 'all')")
    for i, fmt in enumerate(ALL_FORMATS, 1):
        print("  [{}] {}".format(i, FORMAT_LABELS[fmt]))
    print("  [A] ALL formats")
    while True:
        raw = input("\n  Your choice: ").strip().lower()
        if raw in ("a", "all"):
            cfg.formats = ALL_FORMATS[:]
            print("  All 4 formats selected"); break
        parts  = raw.replace(",", " ").split()
        chosen = []; valid = True
        for p in parts:
            if p.isdigit() and 1 <= int(p) <= len(ALL_FORMATS):
                fmt = ALL_FORMATS[int(p) - 1]
                if fmt not in chosen: chosen.append(fmt)
            else:
                print("  Invalid '{}' -- enter 1-{} or 'all'".format(p, len(ALL_FORMATS)))
                valid = False; break
        if valid and chosen:
            cfg.formats = chosen
            print("  Selected: {}".format(", ".join(cfg.formats))); break

    _section("CROP / FRAMING")
    cfg.crop_mode = _single_menu("Choose crop strategy", [
        ("hybrid",    "Hybrid  -- face tracking + saliency fallback  [recommended]"),
        ("mediapipe", "MediaPipe only  -- face tracking, auto-falls back to hybrid if needed"),
        ("saliency",  "Saliency only   -- spectral saliency, best for B-roll/action"),
    ])

    _section("TARGET MINIMUM DURATION")
    cfg.min_duration = int(_single_menu("Minimum output duration", [
        ("45", "45s  (Instagram / TikTok sweet spot)"),
        ("60", "60s  (YouTube Shorts recommended)"),
        ("75", "75s  (longer story arc)"),
        ("90", "90s  (maximum)"),
    ]))

    _section("CAPTIONS")
    style_options = [
        ("none",          "OFF  -- no captions"),
        ("impact_white",  CAPTION_STYLES["impact_white"]["label"]),
        ("tiktok_box",    CAPTION_STYLES["tiktok_box"]["label"]),
        ("bold_yellow",   CAPTION_STYLES["bold_yellow"]["label"]),
        ("minimal_top",   CAPTION_STYLES["minimal_top"]["label"]),
        ("cinematic_sub", CAPTION_STYLES["cinematic_sub"]["label"]),
    ]
    cfg.caption_style = _single_menu("Choose caption style", style_options)

    _section("CUSTOM PROMPT AGENT  (optional -- press ENTER to skip)")
    raw = input("  Your prompt: ").strip()
    cfg.custom_prompt = raw
    print("  Prompt Agent will run" if raw else "  Using default rules")

    _section("COLOR GRADE")
    cfg.color_grade = _single_menu("Choose color grade", [
        ("none",         "None  -- no grading, keep original colors"),
        ("teal_orange",  "Teal-Orange  -- warm skin, teal shadows  [motivational classic]"),
        ("cinematic",    "Cinematic  -- lifted blacks, soft contrast, slight warmth"),
        ("hdr_punch",    "HDR Punch  -- high contrast, boosted saturation, vivid"),
        ("cold_blue",    "Cold Blue  -- cool/dramatic, great for serious/dark content"),
        ("warm_vintage", "Warm Vintage  -- golden tones, faded blacks, film feel"),
    ])

    if not cfg.dry_run:
        _section("DRY RUN  (preview story picks before rendering?)")
        ans = input("  [y/N]: ").strip().lower()
        cfg.dry_run = ans == "y"

    _banner("Config locked")
    print("  Formats  : {}".format(", ".join(cfg.formats)))
    print("  Crop     : {}".format(cfg.crop_mode))
    print("  Min dur  : {}s".format(cfg.min_duration))
    print("  Captions : {}".format(cfg.caption_style or CAPTION_STYLE_DEFAULT))
    print("  Grade    : {}".format(cfg.color_grade or COLOR_GRADE_DEFAULT))
    print("  Dry run  : {}".format("YES" if cfg.dry_run else "no"))
    font_found = _find_font()
    if font_found:
        print("  Font     : {}".format(os.path.basename(font_found)))
    else:
        print("  Font     : !! NOT FOUND -- check FONT_CANDIDATES paths !!")
    print()
    return cfg


def _banner(text):
    print("\n" + "=" * 62)
    print("  {}".format(text))
    print("=" * 62)

def _section(text):
    print("\n  -- {} --".format(text))

def _single_menu(prompt, options):
    print()
    for i, (val, label) in enumerate(options, 1):
        print("  [{}] {}".format(i, label))
    while True:
        raw = input("\n  {} (1-{}): ".format(prompt, len(options))).strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            chosen = options[int(raw) - 1]
            print("  Selected: {}".format(chosen[1]))
            return chosen[0]
        print("  Enter a number 1-{}".format(len(options)))


# ===================================================
#  CANCELLATION
# ===================================================
_cancelled = False

def _handle_sigint(sig, frame):
    global _cancelled
    _cancelled = True
    print("\n  Cancel requested -- finishing current step...")

import threading
if threading.current_thread() is threading.main_thread():
    signal.signal(signal.SIGINT, _handle_sigint)

def check_cancel():
    if _cancelled:
        print("Pipeline cancelled."); sys.exit(0)


# ===================================================
#  PROGRESS BAR
# ===================================================
def progress(step, pct):
    bar_len = 28
    filled  = int(bar_len * pct)
    bar     = "#" * filled + "." * (bar_len - filled)
    print("\r  [{}] {:3d}%  {:<40}".format(bar, int(pct * 100), step), end="", flush=True)
    if pct >= 1.0: print()


# ===================================================
#  GROQ API
# ===================================================
_last_groq_call = 0.0

def groq_request(prompt: str, temperature=0.3, timeout=60) -> str:
    global _last_groq_call
    elapsed = time.time() - _last_groq_call
    if elapsed < GROQ_INTER_REQUEST_DELAY:
        wait = GROQ_INTER_REQUEST_DELAY - elapsed
        print("  (Groq cooldown {:.1f}s...)".format(wait))
        time.sleep(wait)

    headers = {"Authorization": "Bearer {}".format(GROQ_API_KEY),
               "Content-Type": "application/json"}
    body    = {"model": GROQ_MODEL,
               "messages": [{"role": "user", "content": prompt}],
               "temperature": temperature, "max_tokens": 3000,
               "response_format": {"type": "json_object"}}

    for attempt in range(1, 4):
        try:
            r = requests.post(GROQ_URL, json=body, headers=headers, timeout=timeout)
            _last_groq_call = time.time()
            if r.status_code == 401:
                print("\n  Groq 401 -- check API key"); sys.exit(1)
            if r.status_code == 429:
                wait = 65 * attempt
                print("\n  Rate limit -- waiting {}s...".format(wait))
                time.sleep(wait); continue
            if not r.ok:
                print("\n  Groq {} -- {}".format(r.status_code, r.text[:400]))
                if r.status_code == 400: sys.exit(1)
                r.raise_for_status()
            break
        except requests.exceptions.Timeout:
            print("\n  Timeout attempt {}...".format(attempt)); time.sleep(5)
    else:
        print("\n  Groq failed after 3 attempts."); sys.exit(1)

    data = r.json()
    try:
        text = data["choices"][0]["message"]["content"].strip()
        text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.MULTILINE)
        text = re.sub(r'\s*```$',          '', text, flags=re.MULTILINE)
        return text.strip()
    except (KeyError, IndexError) as e:
        print("\n  Groq parse error: {}".format(e)); sys.exit(1)


# ===================================================
#  PROMPT AGENT
# ===================================================
def run_prompt_agent(custom_prompt: str, transcript: str) -> str:
    print("\n  Running Prompt Agent...")
    meta = (
        'You are a creative director for YouTube Shorts.\n\n'
        'Editor instruction: "' + custom_prompt + '"\n\n'
        'Transcript:\n' + transcript[:3000] + '\n\n'
        'Return ONLY valid JSON:\n'
        '{\n'
        '  "selection_rules": "paragraph",\n'
        '  "tone_style": "sentence",\n'
        '  "avoid": "what NOT to pick",\n'
        '  "priority_moments": [{"timestamp":"MM:SS","text":"quote","reason":"why"}],\n'
        '  "injected_guidance": "2-3 imperative sentences"\n'
        '}'
    )
    raw  = groq_request(meta, temperature=0.5)
    data = _parse_json(raw)
    _save_json(os.path.join(_llm_output_dir(), "prompt_agent.json"), data)
    injected = data.get("injected_guidance", "")
    print("  Tone     : {}".format(data.get("tone_style","")[:80]))
    print("  Injected : {}".format(injected[:120]))
    return injected


# ===================================================
#  GPU DETECTION
# ===================================================
def detect_gpu_encoder():
    candidates = [
        ("NVIDIA NVENC", ["-c:v","h264_nvenc","-preset","p4","-cq","23"]),
        ("AMD AMF",      ["-c:v","h264_amf","-quality","balanced","-rc","cqp","-qp_i","23"]),
    ]
    for name, enc_args in candidates:
        try:
            r = subprocess.run(
                [FFMPEG,"-f","lavfi","-i","nullsrc","-t","1"]+enc_args+["-f","null","-"],
                capture_output=True, timeout=10)
            if r.returncode == 0:
                print("  GPU : {}".format(name)); return enc_args
        except Exception: pass
    print("  GPU : CPU (libx264)")
    return ["-c:v","libx264","-preset","fast","-crf","23"]


# ===================================================
#  TIME HELPERS
# ===================================================
def ts_to_sec(ts: str) -> float:
    ts = ts.strip().replace(",",".")
    ms = 0.0
    if "." in ts:
        ts, ms_str = ts.rsplit(".",1)
        ms = int(ms_str) / (10**len(ms_str))
    parts = list(map(int, ts.split(":")))
    if len(parts)==3: return parts[0]*3600 + parts[1]*60 + parts[2] + ms
    elif len(parts)==2: return parts[0]*60 + parts[1] + ms
    raise ValueError("Bad ts: {}".format(ts))

def sec_to_ts(sec: float) -> str:
    sec = max(0.0, sec)
    h=int(sec//3600); m=int((sec%3600)//60); s=sec%60
    return "{:02d}:{:02d}:{:06.3f}".format(h,m,s)

def norm_ts(ts: str) -> str:
    ts = ts.strip().replace(",",".").split(".")[0]
    parts = ts.split(":")
    if len(parts)==3 and parts[0]=="00": return "{}:{}".format(parts[1],parts[2])
    return ts

def get_duration(path: str) -> float:
    r = subprocess.run(
        [FFPROBE,"-v","error","-show_entries","format=duration",
         "-of","default=noprint_wrappers=1:nokey=1",path],
        capture_output=True, text=True)
    try: return float(r.stdout.strip())
    except: return 0.0

def verify_duration(path: str, label: str, max_s=120) -> float:
    d = get_duration(path)
    if d <= 0:
        print("\n  ERROR: {} is empty/corrupt".format(label)); sys.exit(1)
    if d > max_s:
        print("\n  ERROR: {} = {:.0f}s (max {}s) -- aborting".format(label,d,max_s)); sys.exit(1)
    return d


# ===================================================
#  STREAM VALIDATION
# ===================================================
def verify_streams(path: str, label: str = "") -> bool:
    r = subprocess.run(
        [FFPROBE,"-v","error","-show_streams","-of","json",path],
        capture_output=True, text=True)
    if r.returncode != 0:
        print("  WARN: ffprobe failed on {}".format(label or path))
        return False
    try:
        streams = json.loads(r.stdout).get("streams", [])
    except json.JSONDecodeError:
        return False
    has_video = any(s.get("codec_type")=="video" for s in streams)
    has_audio = any(s.get("codec_type")=="audio" for s in streams)
    if not has_video: print("  WARN: {} -- no video stream".format(label or path))
    if not has_audio: print("  WARN: {} -- no audio stream".format(label or path))
    return has_video and has_audio


# ===================================================
#  THUMBNAIL
# ===================================================
def extract_thumbnail(video_path: str, output_path: str, at_sec: float = 2.0):
    try:
        cmd = [FFMPEG,"-y","-ss",str(at_sec),"-i",video_path,
               "-vframes","1","-q:v","2",output_path]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(output_path):
            print("  Thumbnail : {}".format(os.path.basename(output_path)))
        else:
            print("  Thumbnail : failed (skipped)")
    except Exception as e:
        print("  Thumbnail : error ({}) -- skipped".format(e))


# ===================================================
#  TRANSCRIPTION
# ===================================================
def _cuda_available():
    try:
        import torch; return torch.cuda.is_available()
    except: return False

def _srt_ts(sec: float) -> str:
    h=int(sec//3600); m=int((sec%3600)//60); s=int(sec%60); ms=int((sec%1)*1000)
    return "{:02d}:{:02d}:{:02d},{:03d}".format(h,m,s,ms)

def transcribe(audio_path: str, session_dir: Path):
    srt_path = str(session_dir / "transcripts" / "audio.srt")
    print("\n  Transcribing with Groq Whisper API (zero local RAM)...")

    max_bytes = 24 * 1024 * 1024
    audio_size = os.path.getsize(audio_path)
    chunks = []

    if audio_size > max_bytes:
        print("  Audio {}MB -- splitting into chunks...".format(audio_size // 1024 // 1024))
        duration = get_duration(audio_path)
        chunk_dur = 300
        n_chunks = int(duration // chunk_dur) + 1
        for i in range(n_chunks):
            start = i * chunk_dur
            chunk_path = audio_path.replace(".mp3", "_chunk{:02d}.mp3".format(i))
            subprocess.run([
                FFMPEG, "-y", "-ss", str(start), "-t", str(chunk_dur),
                "-i", audio_path, "-acodec", "mp3", chunk_path
            ], capture_output=True)
            if os.path.exists(chunk_path) and get_duration(chunk_path) > 0:
                chunks.append((chunk_path, start))
    else:
        chunks = [(audio_path, 0.0)]

    entries = []; words = []; srt_lines = []; idx = 1

    for chunk_path, time_offset in chunks:
        try:
            with open(chunk_path, "rb") as af:
                audio_data = af.read()
            headers = {"Authorization": "Bearer {}".format(GROQ_API_KEY)}
            files = {"file": ("audio.mp3", audio_data, "audio/mpeg")}
            data = {
                "model": "whisper-large-v3-turbo",
                "response_format": "verbose_json",
                "language": "en",
                "timestamp_granularities[]": "word",
            }
            print("  Sending to Groq Whisper ({:.1f}MB)...".format(len(audio_data)/1024/1024))
            r = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers=headers, files=files, data=data, timeout=120
            )
            if not r.ok:
                print("  Groq Whisper error: {} {}".format(r.status_code, r.text[:300]))
                raise RuntimeError("Groq Whisper failed")
            result = r.json()
            print("  Groq response keys: {}".format(list(result.keys())))
            segs = result.get("segments") or []
            word_list = result.get("words") or []

            # If no segments but we have full text, build one segment
            if not segs and result.get("text"):
                full_text = result["text"].strip()
                dur = word_list[-1].get("end", len(full_text)*0.06) if word_list else len(audio_data)/(16000*2)
                segs = [{"start": 0.0, "end": dur, "text": full_text}]
                print("  No segments -- using full text ({:.1f}s)".format(dur))

            for seg in segs:
                s = float(seg.get("start", 0)) + time_offset
                e = float(seg.get("end", s+5)) + time_offset
                text = str(seg.get("text","")).strip()
                if not text: continue
                entries.append({"start": sec_to_ts(s), "end": sec_to_ts(e), "text": text})
                srt_lines.append("{}\n{} --> {}\n{}\n".format(idx, _srt_ts(s), _srt_ts(e), text))
                idx += 1
            for w in word_list:
                try:
                    words.append({"start": float(w["start"])+time_offset, "end": float(w["end"])+time_offset, "word": str(w.get("word","")).strip()})
                except: pass
            if chunk_path != audio_path:
                _safe_remove(chunk_path)
        except Exception as e:
            print("  Groq Whisper error: {}".format(e))
            if chunk_path != audio_path:
                _safe_remove(chunk_path)

    if not entries:
        print("  ERROR: No transcript segments returned"); sys.exit(1)

    with open(srt_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(srt_lines))
    _save_json(str(session_dir / "transcripts" / "words.json"), words)
    print("  {} segments, {} words transcribed via Groq".format(len(entries), len(words)))
    return entries, words



# ===================================================
#  SRT PARSER
# ===================================================
def parse_srt(path: str) -> list:
    if not os.path.exists(path): return []
    with open(path,"r",encoding="utf-8") as fh: content = fh.read()
    entries = []
    for block in re.split(r'\n\s*\n', content.strip()):
        lines = block.strip().splitlines()
        if len(lines)<3 or "-->" not in lines[1]: continue
        s, e = lines[1].split("-->")
        entries.append({"start":s.strip(),"end":e.strip(),
                        "text":" ".join(lines[2:]).strip()})
    return entries

def transcript_text(entries: list) -> str:
    return "\n".join(
        "[{} -> {}] {}".format(norm_ts(e["start"]),norm_ts(e["end"]),e["text"])
        for e in entries)


# ===================================================
#  SEGMENT VALIDATOR
# ===================================================
def _validate_seg(seg: dict, label: str, min_s: float, max_s: float) -> dict:
    try:
        s = ts_to_sec(seg["start"]); e = ts_to_sec(seg["end"])
    except Exception as ex:
        print("  Bad timestamp in {}: {}".format(label,ex)); sys.exit(1)
    if e-s < min_s:
        print("  WARNING: {} too short ({:.1f}s) -- extending".format(label,e-s))
        e = s + min_s
    if e-s > max_s: e = s + max_s
    seg["start"]    = "{}:{:02d}".format(int(s//60),int(s%60))
    seg["end"]      = "{}:{:02d}".format(int(e//60),int(e%60))
    seg["duration"] = round(e-s, 1)
    return seg


# ===================================================
#  GROQ STORY PICKERS
# ===================================================
def _injection_block(rules: str) -> str:
    return "" if not rules else "\n\nCUSTOM EDITOR INSTRUCTIONS:\n{}".format(rules)

def _replace_tokens(template: str, mapping: dict) -> str:
    result = template
    for token, value in mapping.items():
        result = result.replace("<<{}>>".format(token), str(value))
    return result

def groq_hbp(entries, min_total, injected=""):
    tx=transcript_text(entries); total_s=ts_to_sec(entries[-1]["end"])
    lims=FORMAT_DURATIONS["hbp"]
    prompt = (
        "You are a viral YouTube Shorts editor.\n\n"
        "Select 3 segments for Hook / Build / Payoff.\n\n"
        "DURATION RULES:\n"
        "  hook   : <<MINHOOK>>s - <<MAXHOOK>>s\n"
        "  build  : <<MINBUILD>>s - <<MAXBUILD>>s\n"
        "  payoff : <<MINPAYOFF>>s - <<MAXPAYOFF>>s\n"
        "  total  : at least <<MINTOTAL>>s combined.\n\n"
        "OTHER RULES:\n"
        "1. Every segment ends on a COMPLETE sentence.\n"
        "2. Segments from DIFFERENT parts, no overlaps.\n"
        "3. Payoff must be a satisfying CONCLUSION.<<INJBLOCK>>\n\n"
        "Total video: <<TOTALSEC>>s\n"
        "Transcript:\n<<TRANSCRIPT>>\n\n"
        "Return ONLY valid JSON with keys: hook, build, payoff, emotional_keywords.\n"
        "Each must have: start (MM:SS), end (MM:SS), text, reason, duration_seconds.\n"
        "emotional_keywords is a list of 4 strings."
    )
    prompt = _replace_tokens(prompt, {
        "MINHOOK":lims["hook"][0],"MAXHOOK":lims["hook"][1],
        "MINBUILD":lims["build"][0],"MAXBUILD":lims["build"][1],
        "MINPAYOFF":lims["payoff"][0],"MAXPAYOFF":lims["payoff"][1],
        "MINTOTAL":min_total,"TOTALSEC":int(total_s),
        "INJBLOCK":_injection_block(injected),"TRANSCRIPT":tx,
    })
    print("\n  [hbp] Groq building story...")
    for attempt in range(1, 3):
        story = _parse_json(groq_request(prompt))
        short_parts = []
        for part, (mn, _) in lims.items():
            try:
                s = ts_to_sec(story[part]["start"]); e = ts_to_sec(story[part]["end"])
                if e - s < mn * 0.85:
                    short_parts.append("{} ({:.0f}s < {}s)".format(part, e-s, mn))
            except Exception:
                short_parts.append("{} (bad timestamp)".format(part))
        if not short_parts or attempt == 2: break
        print("  [hbp] Short segments: {} -- retrying...".format(", ".join(short_parts)))
        prompt += "\n\nPREVIOUS ATTEMPT FAILED: {} were too short.".format(", ".join(short_parts))
    for part,(mn,mx) in lims.items():
        story[part]=_validate_seg(story[part],part,mn,mx)
    total=sum(story[p]["duration"] for p in ["hook","build","payoff"])
    print("  hook {:.0f}s | build {:.0f}s | payoff {:.0f}s | total {:.0f}s".format(
        story["hook"]["duration"],story["build"]["duration"],story["payoff"]["duration"],total))
    _save_json(os.path.join(_llm_output_dir(),"story_hbp.json"),story); return story

def groq_single(entries, min_total, injected=""):
    tx=transcript_text(entries); total_s=ts_to_sec(entries[-1]["end"])
    mn=max(FORMAT_DURATIONS["single"]["segment"][0],min_total)
    mx=FORMAT_DURATIONS["single"]["segment"][1]
    prompt = (
        "You are a viral YouTube Shorts editor.\n"
        "Find the SINGLE BEST continuous stretch.\n\n"
        "The segment MUST be at least <<MINS>> seconds long. Maximum: <<MAXS>>s.\n"
        "Start AND end on complete sentences. Self-contained story.\n"
        "<<INJBLOCK>>\n\n"
        "Total video: <<TOTALSEC>>s\nTranscript:\n<<TRANSCRIPT>>\n\n"
        "Return ONLY valid JSON with keys: segment, emotional_keywords.\n"
        "segment must have: start (MM:SS), end (MM:SS), text, reason, duration_seconds.\n"
        "emotional_keywords is a list of 3 strings."
    )
    prompt = _replace_tokens(prompt, {
        "MINS":mn,"MAXS":mx,"TOTALSEC":int(total_s),
        "INJBLOCK":_injection_block(injected),"TRANSCRIPT":tx,
    })
    print("\n  [single] Groq finding best segment...")
    for attempt in range(1, 3):
        data = _parse_json(groq_request(prompt))
        seg  = data.get("segment", {})
        try:
            actual_dur = ts_to_sec(seg["end"]) - ts_to_sec(seg["start"])
        except Exception:
            actual_dur = 0
        if actual_dur >= mn * 0.85: break
        if attempt < 2:
            print("  [single] {:.0f}s returned, need {}s -- retrying...".format(actual_dur, mn))
            prompt += "\n\nPREVIOUS ATTEMPT FAILED: {:.0f}s returned, need {}s minimum.".format(actual_dur, mn)
    data["segment"] = _validate_seg(data["segment"], "segment", mn, mx)
    print("  {} -> {} ({:.0f}s)".format(
        data["segment"]["start"],data["segment"]["end"],data["segment"]["duration"]))
    _save_json(os.path.join(_llm_output_dir(),"story_single.json"),data); return data

def groq_highlight(entries, min_total, injected=""):
    tx=transcript_text(entries); total_s=ts_to_sec(entries[-1]["end"])
    mn,mx=FORMAT_DURATIONS["highlight"]["moment"]
    n_min=max(5,min_total//mx); n_max=min(8,min_total//mn+2)
    prompt = (
        "You are a viral YouTube Shorts editor creating a highlight reel.\n"
        "Select <<NMIN>> to <<NMAX>> emotionally powerful moments.\n"
        "Each moment: <<MN>>s-<<MX>>s long, ends on a COMPLETE sentence.\n"
        "Total combined duration must be at least <<MINTOTAL>>s.\n"
        "<<INJBLOCK>>\n\nTotal video: <<TOTALSEC>>s\nTranscript:\n<<TRANSCRIPT>>\n\n"
        "Return ONLY valid JSON: moments (list with start, end, text, emotion), emotional_keywords (list of 3)."
    )
    prompt = _replace_tokens(prompt, {
        "NMIN":n_min,"NMAX":n_max,"MN":mn,"MX":mx,"MINTOTAL":min_total,
        "TOTALSEC":int(total_s),"INJBLOCK":_injection_block(injected),"TRANSCRIPT":tx,
    })
    print("\n  [highlight] Groq selecting moments...")
    data=_parse_json(groq_request(prompt))
    if "moments" not in data or not isinstance(data["moments"],list):
        print("  ERROR: no moments"); sys.exit(1)
    valid=[]
    for i,m in enumerate(data["moments"]):
        m=_validate_seg(m,"moment_{}".format(i+1),mn,mx); valid.append(m)
        print("  Moment {}: {} -> {} ({:.0f}s)".format(i+1,m["start"],m["end"],m["duration"]))
    data["moments"]=valid
    _save_json(os.path.join(_llm_output_dir(),"story_highlight.json"),data); return data

def groq_talking_head(entries, min_total, injected=""):
    tx=transcript_text(entries); total_s=ts_to_sec(entries[-1]["end"])
    mn,mx=FORMAT_DURATIONS["talking_head"]["segment"]
    n_segs=max(4,min_total//((mn+mx)//2))
    prompt = (
        "You are a viral YouTube Shorts editor.\n"
        "Select <<NSEGS>> segments alternating speech and narrative.\n"
        "Each: <<MN>>s-<<MX>>s, ends on COMPLETE sentence. Total >= <<MINTOTAL>>s.\n"
        "<<INJBLOCK>>\n\nTotal video: <<TOTALSEC>>s\nTranscript:\n<<TRANSCRIPT>>\n\n"
        "Return ONLY valid JSON: segments (list with start, end, type, text, reason), emotional_keywords (list of 3)."
    )
    prompt = _replace_tokens(prompt, {
        "NSEGS":n_segs,"MN":mn,"MX":mx,"MINTOTAL":min_total,
        "TOTALSEC":int(total_s),"INJBLOCK":_injection_block(injected),"TRANSCRIPT":tx,
    })
    print("\n  [talking_head] Groq building structure...")
    data=_parse_json(groq_request(prompt))
    if "segments" not in data: print("  ERROR: no segments"); sys.exit(1)
    valid=[]
    for i,s in enumerate(data["segments"]):
        s=_validate_seg(s,"seg_{}".format(i+1),mn,mx); valid.append(s)
        print("  Seg {} [{}]: {} -> {} ({:.0f}s)".format(i+1,s.get("type","?"),s["start"],s["end"],s["duration"]))
    data["segments"]=valid
    _save_json(os.path.join(_llm_output_dir(),"story_talking_head.json"),data); return data


# ===================================================
#  DRY RUN
# ===================================================
def dry_run_preview(fmt: str, story: dict) -> bool:
    _banner("DRY RUN -- {}".format(fmt.upper()))
    if fmt == "hbp":
        for p in ["hook","build","payoff"]:
            seg=story[p]
            print("  {:7s} {} -> {}  ({:.0f}s)  {}".format(
                p.upper(),seg["start"],seg["end"],seg.get("duration",0),seg.get("reason","")[:60]))
    elif fmt == "single":
        seg=story["segment"]
        print("  {} -> {}  ({:.0f}s)".format(seg["start"],seg["end"],seg.get("duration",0)))
        print("  {}".format(seg.get("text","")[:200]))
    elif fmt == "highlight":
        for i,m in enumerate(story["moments"],1):
            print("  Moment {} : {} -> {}  ({:.0f}s)".format(i,m["start"],m["end"],m["duration"]))
    elif fmt == "talking_head":
        for i,s in enumerate(story["segments"],1):
            print("  Seg {} [{}] : {} -> {}  ({:.0f}s)".format(i,s.get("type","?"),s["start"],s["end"],s["duration"]))
    print("\n  Keywords : {}".format(story.get("emotional_keywords",[])))
    ans = input("\n  Proceed with rendering this format? [Y/n]: ").strip().lower()
    return ans != "n"


# ===================================================
#  SMART CROP
# ===================================================
def _init_mediapipe(requested_mode="hybrid"):
    try:
        import mediapipe as mp
        fm = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=False, max_num_faces=2, refine_landmarks=False,
            min_detection_confidence=0.5, min_tracking_confidence=0.5)
        print("  Crop: MediaPipe ready  [mode: {}]".format(requested_mode))
        return fm, requested_mode
    except Exception as e:
        if requested_mode == "mediapipe":
            print("  Crop: MediaPipe failed ({}) -- auto-switching to hybrid".format(e))
            return None, "hybrid"
        print("  Crop: MediaPipe unavailable ({})".format(e))
        return None, "saliency" if requested_mode=="saliency" else "hybrid"

def _face_center(frame, face_mesh):
    if face_mesh is None: return None
    try:
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB); res=face_mesh.process(rgb)
        if res.multi_face_landmarks:
            lm=res.multi_face_landmarks[0].landmark
            return (float(np.clip(np.mean([p.x for p in lm]),0,1)),
                    float(np.clip(np.mean([p.y for p in lm]),0,1)))
    except: pass
    return None

def _salient_center(frame):
    small=cv2.resize(frame,(0,0),fx=SALIENCY_SCALE,fy=SALIENCY_SCALE)
    sal_obj=cv2.saliency.StaticSaliencySpectralResidual_create()
    ok,sal=sal_obj.computeSaliency(small)
    if not ok: return 0.5, 0.5
    sal=(sal*255).astype(np.uint8)
    _,mask=cv2.threshold(sal,np.percentile(sal,70),255,cv2.THRESH_BINARY)
    M=cv2.moments(mask)
    if M["m00"]==0: return 0.5, 0.5
    return (float(np.clip(M["m10"]/M["m00"]/small.shape[1],0,1)),
            float(np.clip(M["m01"]/M["m00"]/small.shape[0],0,1)))

def _smooth(values, sigma):
    arr = np.array(values, dtype=float)
    effective_sigma = min(sigma, max(1.0, len(arr) / 6.0))
    k    = int(6 * effective_sigma) | 1
    kern = np.exp(-0.5*(np.arange(k)-k//2)**2/effective_sigma**2)
    kern /= kern.sum()
    return np.convolve(arr, kern, mode="same")

def smart_crop(input_path, output_path, encoder_args, crop_mode, face_mesh=None):
    # Re-encode to H264 if needed -- OpenCV cannot read AV1/VP9/HEVC
    probe = subprocess.run([FFPROBE,"-v","error","-select_streams","v:0",
                            "-show_entries","stream=codec_name",
                            "-of","default=noprint_wrappers=1:nokey=1",input_path],
                           capture_output=True, text=True)
    codec = probe.stdout.strip().lower()
    if codec in ("av1","vp9","vp8","hevc","h265"):
        print("     [reenc] {} -> H264 for OpenCV...".format(codec))
        tmp_h264 = input_path.replace(".mp4","_h264.mp4")
        subprocess.run([FFMPEG,"-y","-i",input_path,
                        "-c:v","libx264","-preset","fast","-crf","23",
                        "-c:a","aac",tmp_h264],
                       check=True, stderr=subprocess.DEVNULL)
        os.replace(tmp_h264, input_path)
        print("     [reenc] done")

    cap=cv2.VideoCapture(input_path)
    src_w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); src_h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps=cap.get(cv2.CAP_PROP_FPS) or 25.0; cap.release()
    aspect=src_w/src_h if src_h>0 else 1.0
    if abs(aspect - TARGET_W/TARGET_H) < 0.02:
        print("     [crop skip] Source already 9:16 -- scaling only")
        cmd=[FFMPEG,"-y","-i",input_path,"-vf","scale={}:{}".format(TARGET_W,TARGET_H)]
        cmd+=encoder_args+["-c:a","copy",output_path]
        subprocess.run(cmd, check=True, stderr=subprocess.DEVNULL); return
    if crop_mode=="mediapipe" and face_mesh is None:
        print("     MediaPipe unavailable -- falling back to hybrid"); crop_mode="hybrid"
    cap=cv2.VideoCapture(input_path)
    crop_h=src_h; crop_w=int(src_h*TARGET_W/TARGET_H)
    if crop_w>src_w: crop_w=src_w; crop_h=int(src_w*TARGET_H/TARGET_W)
    print("     [{}] {}x{} -> {}x{}".format(crop_mode,src_w,src_h,TARGET_W,TARGET_H))
    scx,scy={},{};fi=0
    while True:
        ret,frame=cap.read()
        if not ret: break
        if fi%SAMPLE_EVERY==0:
            if crop_mode=="saliency": cx,cy=_salient_center(frame)
            elif crop_mode=="mediapipe":
                fc=_face_center(frame,face_mesh); cx,cy=fc if fc else (0.5,0.5)
            else:
                fc=_face_center(frame,face_mesh); cx,cy=fc if fc else _salient_center(frame)
            scx[fi],scy[fi]=cx,cy
        fi+=1
    cap.release(); total=fi
    if not scx: raise RuntimeError("No frames: {}".format(input_path))
    idxs=sorted(scx.keys())
    all_cx=_smooth(np.interp(np.arange(total),idxs,[scx[i] for i in idxs]),SMOOTH_SIGMA)
    all_cy=_smooth(np.interp(np.arange(total),idxs,[scy[i] for i in idxs]),SMOOTH_SIGMA)
    to_x=lambda cx: max(0,min(int(cx*src_w-crop_w/2),src_w-crop_w))
    to_y=lambda cy: max(0,min(int(cy*src_h-crop_h/2),src_h-crop_h))
    tmp=output_path.replace(".mp4","_noaudio.mp4")
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".",exist_ok=True)
    cmd=[FFMPEG,"-y","-f","rawvideo","-vcodec","rawvideo",
         "-s","{}x{}".format(crop_w,crop_h),"-pix_fmt","bgr24","-r",str(fps),
         "-i","pipe:0","-vf","scale={}:{}".format(TARGET_W,TARGET_H)]
    # Force ultrafast to minimize RAM usage during pipe-based crop
    cmd+=["-c:v","libx264","-preset","ultrafast","-crf","23","-pix_fmt","yuv420p",tmp]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.DEVNULL)
    cap2=cv2.VideoCapture(input_path); fi=0
    pipe_ok = True
    while True:
        ret,frame=cap2.read()
        if not ret: break
        x=to_x(all_cx[min(fi,total-1)]); y=to_y(all_cy[min(fi,total-1)])
        try:
            proc.stdin.write(frame[y:y+crop_h,x:x+crop_w].tobytes()); fi+=1
        except BrokenPipeError:
            pipe_ok = False
            break
    try:
        proc.stdin.close()
    except BrokenPipeError:
        pipe_ok = False
    proc.wait(); cap2.release()
    if not pipe_ok:
        proc.returncode = 1  # force fallback
    if proc.returncode != 0:
        print("     [crop] pipe failed -- falling back to ffmpeg crop filter")
        if os.path.exists(tmp): os.remove(tmp)
        # Fallback: use ffmpeg crop filter instead of OpenCV pipe
        mid_x = int(all_cx[total//2] * src_w - crop_w/2)
        mid_x = max(0, min(mid_x, src_w - crop_w))
        mid_y = int(all_cy[total//2] * src_h - crop_h/2)
        mid_y = max(0, min(mid_y, src_h - crop_h))
        vf = "crop={cw}:{ch}:{x}:{y},scale={tw}:{th}".format(
            cw=crop_w, ch=crop_h, x=mid_x, y=mid_y, tw=TARGET_W, th=TARGET_H)
        subprocess.run([FFMPEG,"-y","-i",input_path,"-vf",vf]+encoder_args+
                       ["-c:a","aac",output_path],check=True,stderr=subprocess.DEVNULL)
        return
    subprocess.run([FFMPEG,"-y","-i",tmp,"-i",input_path,"-c:v","copy","-c:a","aac",
                    "-map","0:v:0","-map","1:a:0","-shortest",output_path],
                   check=True,stderr=subprocess.DEVNULL)
    os.remove(tmp)


# ===================================================
#  CUT SEGMENT
# ===================================================
def cut_segment(video_path, seg, out_path, encoder_args, label="seg"):
    s=ts_to_sec(seg["start"]); e=ts_to_sec(seg["end"])
    # Use stream copy (no re-encoding) -- fast and low memory
    cmd=[FFMPEG,"-y","-ss",sec_to_ts(s),"-to",sec_to_ts(e),"-i",video_path,
         "-c:v","copy","-c:a","copy",out_path]
    r=subprocess.run(cmd,capture_output=True)
    if r.returncode!=0:
        # Fallback: re-encode only if copy fails
        cmd2=[FFMPEG,"-y","-ss",sec_to_ts(s),"-to",sec_to_ts(e),"-i",video_path,
              "-c:v","libx264","-preset","ultrafast","-crf","28","-c:a","aac",out_path]
        subprocess.run(cmd2,check=True,stderr=subprocess.DEVNULL)
    d=get_duration(out_path)
    print("     {} cut: {:.1f}s".format(label.upper(),d)); return d


# ===================================================
#  SILENCE REMOVAL + SPEED-UP
# ===================================================
def remove_silences(input_path, output_path):
    dur_before=get_duration(input_path)
    print("     Pacing ({:.1f}s)...".format(dur_before))
    no_sil=output_path.replace(".mp4","_ns.mp4")
    af=("silenceremove=start_periods=1:start_duration=0.05:start_threshold={t}"
        ":stop_periods=-1:stop_duration={d}:stop_threshold={t},aresample=async=1"
        ).format(t=SILENCE_THRESH,d=SILENCE_MIN_DUR)
    r1=subprocess.run([FFMPEG,"-y","-i",input_path,"-af",af,
                       "-c:v","copy","-c:a","aac",no_sil],capture_output=True,text=True)
    src=no_sil if (r1.returncode==0 and os.path.exists(no_sil)
                   and 0<get_duration(no_sil)<=dur_before*1.05) else input_path
    spd="[0:v]setpts={:.5f}*PTS[v];[0:a]atempo={:.3f}[a]".format(1.0/SPEED_FACTOR,SPEED_FACTOR)
    r2=subprocess.run([FFMPEG,"-y","-i",src,"-filter_complex",spd,
                       "-map","[v]","-map","[a]","-c:v","libx264","-preset","ultrafast",
                       "-crf","28","-c:a","aac",output_path],capture_output=True,text=True)
    if src==no_sil and os.path.exists(no_sil): os.remove(no_sil)
    if r2.returncode!=0 or not os.path.exists(output_path):
        shutil.copy2(input_path,output_path); return
    dur_after=get_duration(output_path)
    if dur_after<=0 or dur_after>dur_before*1.1:
        shutil.copy2(input_path,output_path); return
    print("     {:.1f}s -> {:.1f}s".format(dur_before,dur_after))


# ===================================================
#  HOOK ZOOM
# ===================================================
def apply_hook_zoom(input_path, output_path, encoder_args, zoom=1.06):
    cw=int(TARGET_W/zoom); ch=int(TARGET_H/zoom)
    ox=(TARGET_W-cw)//2; oy=(TARGET_H-ch)//2
    vf="crop={cw}:{ch}:{ox}:{oy},scale={w}:{h}".format(cw=cw,ch=ch,ox=ox,oy=oy,w=TARGET_W,h=TARGET_H)
    cmd=[FFMPEG,"-y","-i",input_path,"-vf",vf]+encoder_args+["-c:a","copy",output_path]
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode!=0 or get_duration(output_path)<=0:
        shutil.copy2(input_path,output_path)


# ===================================================
#  ╔══════════════════════════════════════════════╗
#  ║   CAPTION ENGINE  v9  --  ASS BURN-IN       ║
#  ╚══════════════════════════════════════════════╝
# ===================================================

def _ass_ts(sec: float) -> str:
    """Seconds -> ASS timestamp  H:MM:SS.cs  (centiseconds)"""
    sec  = max(0.0, sec)
    h    = int(sec // 3600)
    m    = int((sec % 3600) // 60)
    s    = int(sec % 60)
    cs   = int(round((sec % 1) * 100))
    return "{:01d}:{:02d}:{:02d}.{:02d}".format(h, m, s, cs)


def _ass_text(raw: str, uppercase: bool) -> str:
    """Clean text for ASS: strip problematic chars, optionally uppercase."""
    text = raw.strip()
    text = text.replace("\n", " ").replace("{", "").replace("}", "")
    if uppercase:
        text = text.upper()
    return text


def _resolve_fontname(cap_style: dict, font_path: Optional[str]) -> str:
    if font_path and os.path.isfile(font_path):
        stem = Path(font_path).stem
        for sfx in ["-ExtraBold", "-Bold", "-Black", "-SemiBold",
                    "-Medium", "-Regular", "-Light", "-Thin",
                    "_ExtraBold", "_Bold", "_Black"]:
            stem = stem.replace(sfx, "")
        stem = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', stem)
        return stem.strip()
    return cap_style.get("fontname", "Arial")


def _build_ass(chunks: list, cap_style: dict, font_path: Optional[str]) -> str:
    fontname   = _resolve_fontname(cap_style, font_path)
    primary    = cap_style["primary"]
    kw_primary = cap_style.get("kw_primary", primary)
    uppercase  = cap_style.get("uppercase", False)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: {w}\n"
        "PlayResY: {h}\n"
        "WrapStyle: 1\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
    ).format(w=TARGET_W, h=TARGET_H)

    style_line = (
        "Style: Default"
        ",{fontname}"
        ",{fontsize}"
        ",{primary}"
        ",&H000000FF"
        ",{outline_color}"
        ",{back_color}"
        ",{bold}"
        ",0,0,0"
        ",100,100"
        ",0,0"
        ",{border_style}"
        ",{outline}"
        ",{shadow}"
        ",{alignment}"
        ",40,40"
        ",{margin_v}"
        ",1"
    ).format(
        fontname     = fontname,
        fontsize     = cap_style["fontsize"],
        primary      = primary,
        outline_color= cap_style["outline_color"],
        back_color   = cap_style["back_color"],
        bold         = cap_style["bold"],
        border_style = cap_style["border_style"],
        outline      = cap_style["outline"],
        shadow       = cap_style["shadow"],
        alignment    = cap_style["alignment"],
        margin_v     = cap_style["margin_v"],
    )

    styles_section = (
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "{style}\n\n"
    ).format(style=style_line)

    events_header = (
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    dialogue_lines = []
    for chunk in chunks:
        text = _ass_text(chunk["text"], uppercase)
        if not text:
            continue
        if chunk.get("is_kw") and kw_primary != primary:
            text = "{{\\c{}}}".format(kw_primary) + text + "{\\r}"
        dialogue_lines.append(
            "Dialogue: 0,{start},{end},Default,,0,0,0,,{text}".format(
                start = _ass_ts(chunk["ts"]),
                end   = _ass_ts(chunk["te"]),
                text  = text,
            )
        )

    return header + styles_section + events_header + "\n".join(dialogue_lines) + "\n"


def _chunks_from_words(word_data, seg_start_sec, seg_end_sec, dur_before, clip_dur):
    ratio = (clip_dur / dur_before) if dur_before > 0 else 1.0
    seg_words = []
    for wd in word_data:
        rel_s = wd["start"] - seg_start_sec
        rel_e = wd["end"]   - seg_start_sec
        if rel_s < -0.1 or rel_s > dur_before + 0.1:
            continue
        seg_words.append({
            "start": max(0.0,    rel_s * ratio),
            "end":   min(clip_dur, rel_e * ratio),
            "word":  wd["word"],
        })
    if not seg_words:
        return []
    chunks = []
    for ci in range(0, len(seg_words), MAX_WORDS_LINE):
        group = seg_words[ci : ci + MAX_WORDS_LINE]
        chunks.append({
            "text":  " ".join(w["word"] for w in group),
            "ts":    max(0.0,    group[0]["start"] - 0.05),
            "te":    min(clip_dur, group[-1]["end"] + 0.10),
            "is_kw": False,
        })
    return chunks


def _chunks_from_srt(srt_entries, seg_start_sec, seg_end_sec, speed_ratio, clip_dur):
    chunks = []
    for entry in srt_entries:
        try:
            abs_s = ts_to_sec(entry["start"])
            abs_e = ts_to_sec(entry["end"])
        except Exception:
            continue
        if abs_e <= seg_start_sec or abs_s >= seg_end_sec:
            continue
        abs_s   = max(abs_s, seg_start_sec)
        abs_e   = min(abs_e, seg_end_sec)
        rel_s   = (abs_s - seg_start_sec) * speed_ratio
        rel_e   = (abs_e - seg_start_sec) * speed_ratio
        seg_dur = max(rel_e - rel_s, 0.1)
        words   = entry["text"].split()
        if not words:
            continue
        groups = [words[i : i + MAX_WORDS_LINE] for i in range(0, len(words), MAX_WORDS_LINE)]
        dt = seg_dur / len(groups)
        for ci, grp in enumerate(groups):
            chunks.append({
                "text":  " ".join(grp),
                "ts":    rel_s + ci * dt,
                "te":    min(clip_dur, rel_s + (ci + 1) * dt),
                "is_kw": False,
            })
    return chunks


def _chunks_evenly(part_text, clip_dur):
    words = part_text.split()
    if not words:
        return []
    groups = [words[i : i + MAX_WORDS_LINE] for i in range(0, len(words), MAX_WORDS_LINE)]
    dt = clip_dur / len(groups)
    return [
        {"text": " ".join(grp), "ts": ci * dt, "te": (ci + 1) * dt, "is_kw": False}
        for ci, grp in enumerate(groups)
    ]


def _tag_keywords(chunks: list, keywords: list) -> list:
    kw_lower = {re.sub(r'[^\w]', '', w).lower() for w in keywords}
    for chunk in chunks:
        words = chunk["text"].split()
        if any(re.sub(r'[^\w]', '', w).lower() in kw_lower for w in words):
            chunk["is_kw"] = True
    return chunks


def _burn_ass_into_video(input_path, output_path, ass_path, encoder_args, font_path):
    ass_posix   = ass_path.replace("\\", "/")
    ass_escaped = re.sub(r'^([A-Za-z]):', r'\1\\:', ass_posix)

    if font_path and os.path.isfile(font_path):
        fonts_dir         = os.path.dirname(font_path).replace("\\", "/")
        fonts_dir_escaped = re.sub(r'^([A-Za-z]):', r'\1\\:', fonts_dir)
        vf = "ass='{ass}':fontsdir='{fd}'".format(
            ass=ass_escaped, fd=fonts_dir_escaped)
    else:
        vf = "ass='{ass}'".format(ass=ass_escaped)

    cmd  = [FFMPEG, "-y", "-i", input_path, "-vf", vf] + encoder_args + ["-c:a", "copy", output_path]
    proc = subprocess.run(cmd, capture_output=True, text=True)

    if proc.returncode != 0:
        print("     [caption] ffmpeg error:\n{}".format(proc.stderr[-800:].strip()))
        return False

    out_dur = get_duration(output_path) if os.path.exists(output_path) else 0
    return out_dur > 0


def apply_text_overlay(input_path, output_path, seg, keywords, encoder_args,
                       caption_style, srt_entries=None, word_data=None,
                       seg_start_sec=0.0, dur_before=0.0):
    style_key = caption_style if caption_style else CAPTION_STYLE_DEFAULT

    if style_key == "none" or CAPTION_STYLES.get(style_key) is None:
        shutil.copy2(input_path, output_path)
        return

    cap_style = CAPTION_STYLES[style_key]
    clip_dur  = get_duration(input_path)
    part_text = seg.get("text", "")

    if clip_dur <= 0 or not part_text.strip():
        shutil.copy2(input_path, output_path)
        return

    font_path   = _find_font()
    seg_end_sec = seg_start_sec + (dur_before if dur_before > 0 else clip_dur)
    speed_ratio = (clip_dur / dur_before) if dur_before > 0 else 1.0

    chunks = []
    tier   = "none"

    if word_data:
        chunks = _chunks_from_words(
            word_data, seg_start_sec, seg_end_sec,
            dur_before if dur_before > 0 else clip_dur, clip_dur)
        if chunks:
            tier = "word-level"

    if not chunks and srt_entries:
        chunks = _chunks_from_srt(
            srt_entries, seg_start_sec, seg_end_sec, speed_ratio, clip_dur)
        if chunks:
            tier = "SRT-timed"

    if not chunks:
        chunks = _chunks_evenly(part_text, clip_dur)
        tier   = "even-split"

    if not chunks:
        print("     [caption] no chunks -- skipping")
        shutil.copy2(input_path, output_path)
        return

    chunks = _tag_keywords(chunks, keywords)

    ass_path = output_path.replace(".mp4", "_caps.ass")
    tmp_out  = output_path.replace(".mp4", "_captmp.mp4")
    try:
        ass_content = _build_ass(chunks, cap_style, font_path)
        with open(ass_path, "w", encoding="utf-8") as fh:
            fh.write(ass_content)

        success = _burn_ass_into_video(input_path, tmp_out, ass_path, encoder_args, font_path)

        if success:
            os.replace(tmp_out, output_path)
            print("     [caption] OK  tier={}  style={}  font={}".format(
                tier, style_key,
                os.path.basename(font_path) if font_path else "system default"))
        else:
            _safe_remove(tmp_out)
            print("     [caption] ASS failed -- trying drawtext fallback")
            # Simple drawtext fallback using built-in ffmpeg font
            try:
                all_text = " ".join(c["text"] for c in chunks[:8])[:80]
                safe_text = all_text.replace("'","").replace(":","").replace("\\","")
                vf_dt = ("drawtext=text='{}':fontsize=60:fontcolor=white"
                         ":borderw=3:bordercolor=black"
                         ":x=(w-text_w)/2:y=h-200").format(safe_text)
                r_dt = subprocess.run(
                    [FFMPEG,"-y","-i",input_path,"-vf",vf_dt,"-c:a","copy",output_path],
                    capture_output=True, text=True)
                if r_dt.returncode == 0 and get_duration(output_path) > 0:
                    print("     [caption] drawtext fallback OK")
                else:
                    shutil.copy2(input_path, output_path)
                    print("     [caption] all methods failed -- no captions")
            except Exception as e2:
                print("     [caption] drawtext error: {}".format(e2))
                shutil.copy2(input_path, output_path)
    finally:
        _safe_remove(ass_path)


# ===================================================
#  STITCH WITH TRANSITIONS
# ===================================================
def stitch_parts(part_paths, output_path, session_dir, encoder_args):
    print("\n  Stitching {} parts...".format(len(part_paths)))
    durations = []
    for p in part_paths:
        d=get_duration(p); durations.append(d)
        print("  Part {}: {:.1f}s".format(len(durations),d))
    print("  Total: {:.1f}s".format(sum(durations)))
    if len(part_paths)==1:
        shutil.copy2(part_paths[0],output_path); print("  Single part -- no stitch"); return
    fd=TRANSITION_DUR
    for transition in TRANSITION_PREF:
        try:
            total_so_far=durations[0]; vf_parts,af_parts=[],[]; prev_v,prev_a="0:v","0:a"
            for i in range(1,len(part_paths)):
                offset=max(0.05,total_so_far-fd)
                out_v="vout" if i==len(part_paths)-1 else "v{:02d}".format(i)
                out_a="aout" if i==len(part_paths)-1 else "a{:02d}".format(i)
                vf_parts.append("[{pv}][{iv}:v]xfade=transition={tr}:duration={fd}:offset={off}[{ov}]".format(
                    pv=prev_v,iv=i,tr=transition,fd=fd,off=offset,ov=out_v))
                af_parts.append("[{pa}][{ia}:a]acrossfade=d={fd}[{oa}]".format(
                    pa=prev_a,ia=i,fd=fd,oa=out_a))
                prev_v=out_v; prev_a=out_a; total_so_far+=durations[i]-fd
            fc=";".join(vf_parts+af_parts)
            cmd=[FFMPEG,"-y"]
            for p in part_paths: cmd+=["-i",p]
            cmd+=["-filter_complex",fc,"-map","[vout]","-map","[aout]"]
            cmd+=encoder_args+["-pix_fmt","yuv420p",output_path]
            r=subprocess.run(cmd,capture_output=True,text=True)
            if r.returncode==0:
                print("  Transition '{}' -- {:.1f}s".format(transition,get_duration(output_path))); return
            print("  Transition '{}' failed -- trying next...".format(transition))
        except Exception as e:
            print("  Transition '{}' error: {}".format(transition,e))
    print("  All transitions failed -- using concat")
    lst=str(session_dir/"concat.txt")
    with open(lst,"w") as fh:
        for p in part_paths: fh.write("file '{}'\n".format(p.replace("\\","/")))
    subprocess.run([FFMPEG,"-y","-f","concat","-safe","0","-i",lst,
                    "-c:v","copy","-c:a","aac",output_path],check=True,stderr=subprocess.DEVNULL)
    print("  Concat -- {:.1f}s".format(get_duration(output_path)))


# ===================================================
#  COLOR GRADE
# ===================================================
def apply_color_grade(input_path, output_path, encoder_args, preset="teal_orange"):
    vf = COLOR_GRADE_PRESETS.get(preset, "")
    compat = ["-c:v","libx264","-profile:v","main","-level","4.0","-preset","fast","-crf","20",
              "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","44100","-movflags","+faststart"]
    cmd = [FFMPEG,"-y","-i",input_path]
    if vf: cmd += ["-vf", vf]
    cmd += compat + [output_path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or get_duration(output_path) <= 0:
        print("  Final encode failed -- trying without grade...")
        cmd2 = [FFMPEG,"-y","-i",input_path] + compat + [output_path]
        r2 = subprocess.run(cmd2, capture_output=True, text=True)
        if r2.returncode != 0 or get_duration(output_path) <= 0:
            print("  ERROR: final encode failed"); shutil.copy2(input_path, output_path)
        else:
            print("  Final encode OK (no grade)")
    else:
        print("  Final encode OK  [grade: {}  H.264 main  yuv420p  AAC]".format(preset if vf else "none"))


# ===================================================
#  MUSIC MIX
# ===================================================
def _pick_music() -> Optional[str]:
    if MUSIC_PATH and os.path.exists(str(MUSIC_PATH)): return str(MUSIC_PATH)
    folder = Path(MUSIC_FOLDER)
    if folder.exists():
        tracks = list(folder.glob("*.mp3")) + list(folder.glob("*.wav"))
        if tracks:
            chosen = random.choice(tracks)
            print("  Music: auto-picked {}".format(chosen.name)); return str(chosen)
    return None

def mix_music(voice_path, output_path, encoder_args):
    music = _pick_music()
    if not music:
        print("  Music: skipped (add mp3s to ./music/ folder)"); return voice_path
    print("  Mixing music + sidechain ducking...")
    dur=get_duration(voice_path)
    af=("[1:a]aloop=loop=-1:size=2e+09,atrim=duration={d},volume={mv}[music];"
        "[0:a]volume={vv}[voice];"
        "[voice][music]sidechaincompress=threshold=0.1:ratio=8:attack=5:release=200[ducked];"
        "[voice][ducked]amix=inputs=2:duration=first:dropout_transition=0[aout]"
        ).format(d=dur,mv=MUSIC_VOLUME,vv=VOICE_BOOST)
    cmd=[FFMPEG,"-y","-i",voice_path,"-i",music,
         "-filter_complex",af,"-map","0:v","-map","[aout]"]+encoder_args+[output_path]
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode!=0:
        print("  Music failed -- voice only"); return voice_path
    print("  Music OK"); return output_path


# ===================================================
#  PROCESS ONE SEGMENT
# ===================================================
def process_segment(video_path, seg, label, parts_dir, encoder_args,
                    face_mesh, crop_mode, keywords,
                    caption_style, srt_entries,
                    apply_zoom=False, word_data=None):
    base   = str(parts_dir / label)
    raw    = base + "_01_raw.mp4"
    crop   = base + "_02_crop.mp4"
    paced  = base + "_03_paced.mp4"
    zoomed = base + "_04_zoom.mp4"
    final  = base + "_05_final.mp4"
    intermediates = []

    print("\n  {} | {} -> {} | {:.0f}s".format(
        label.upper(), seg["start"], seg["end"], seg.get("duration",0)))
    try:
        progress("Cut {}...".format(label), 0.1)
        cut_segment(video_path, seg, raw, encoder_args, label)
        verify_duration(raw, label+" raw", max_s=100); intermediates.append(raw)
        progress("Cut {}...".format(label), 1.0)

        progress("Crop {}...".format(label), 0.0)
        smart_crop(raw, crop, encoder_args, crop_mode, face_mesh)
        verify_duration(crop, label+" crop", max_s=100); intermediates.append(crop)
        _safe_remove(raw); intermediates.remove(raw)
        progress("Crop {}...".format(label), 1.0)

        dur_before_pacing = get_duration(crop)

        progress("Pace {}...".format(label), 0.0)
        remove_silences(crop, paced)
        verify_duration(paced, label+" paced", max_s=100); intermediates.append(paced)
        _safe_remove(crop); intermediates.remove(crop)
        progress("Pace {}...".format(label), 1.0)

        if apply_zoom:
            progress("Zoom {}...".format(label), 0.0)
            apply_hook_zoom(paced, zoomed, encoder_args)
            verify_duration(zoomed, label+" zoom", max_s=100); intermediates.append(zoomed)
            _safe_remove(paced); intermediates.remove(paced)
            progress("Zoom {}...".format(label), 1.0)
        else:
            os.rename(paced, zoomed)
            if paced in intermediates: intermediates.remove(paced)
            intermediates.append(zoomed)

        progress("Caption {}...".format(label), 0.0)
        seg_start = ts_to_sec(seg["start"])
        apply_text_overlay(
            zoomed, final, seg, keywords, encoder_args,
            caption_style = caption_style,
            srt_entries   = srt_entries,
            word_data     = word_data,
            seg_start_sec = seg_start,
            dur_before    = dur_before_pacing,
        )
        verify_duration(final, label+" final", max_s=100)

        if not verify_streams(final, label+" final"):
            print("  WARN: {} missing streams -- re-muxing...".format(label))
            tmp_remux = final.replace(".mp4","_remux.mp4")
            subprocess.run([FFMPEG,"-y","-i",final,"-c:v","copy","-c:a","aac",tmp_remux],
                           capture_output=True)
            if os.path.exists(tmp_remux) and verify_streams(tmp_remux):
                os.replace(tmp_remux, final)
            else:
                _safe_remove(tmp_remux)

        _safe_remove(zoomed)
        if zoomed in intermediates: intermediates.remove(zoomed)
        progress("Caption {}...".format(label), 1.0)
        return final

    except Exception:
        for fp in intermediates: _safe_remove(fp)
        raise


# ===================================================
#  FORMAT-AWARE MAX DURATION
# ===================================================
def _format_max_s(fmt: str, min_duration: int) -> int:
    if fmt == "highlight":
        return max(min_duration*2+30, 8*FORMAT_DURATIONS["highlight"]["moment"][1]+30)
    elif fmt == "talking_head":
        return max(min_duration*2+30, 10*FORMAT_DURATIONS["talking_head"]["segment"][1]+30)
    return min_duration*2+30


# ===================================================
#  RUN ONE FORMAT
# ===================================================
def run_format(fmt, video_path, entries, cfg, session_dir,
               enc, face_mesh, injected, word_data=None, srt_entries=None):
    fmt_dir=session_dir/fmt; parts_dir=fmt_dir/"parts"
    fmt_dir.mkdir(exist_ok=True); parts_dir.mkdir(exist_ok=True)
    _banner("Format: {}".format(fmt.upper()))
    caption_style = cfg.caption_style if cfg.caption_style else CAPTION_STYLE_DEFAULT
    try:
        if   fmt=="hbp":          story=groq_hbp(entries,cfg.min_duration,injected)
        elif fmt=="single":       story=groq_single(entries,cfg.min_duration,injected)
        elif fmt=="highlight":    story=groq_highlight(entries,cfg.min_duration,injected)
        elif fmt=="talking_head": story=groq_talking_head(entries,cfg.min_duration,injected)
        else: return {"format":fmt,"output":"","duration":0,"status":"unknown format"}

        if cfg.dry_run:
            proceed=dry_run_preview(fmt,story)
            if not proceed:
                return {"format":fmt,"output":"","duration":0,"status":"skipped (dry run)"}

        keywords=story.get("emotional_keywords",[]); part_files=[]

        if fmt=="hbp":
            segs=[(story["hook"],"hook",True),(story["build"],"build",False),(story["payoff"],"payoff",False)]
        elif fmt=="single":
            segs=[(story["segment"],"single",False)]
        elif fmt=="highlight":
            segs=[(m,"moment_{:02d}".format(i+1),False) for i,m in enumerate(story["moments"])]
        elif fmt=="talking_head":
            segs=[]
            for i,s in enumerate(story["segments"]):
                sc="mediapipe" if s.get("type")=="speech" else "saliency"
                fm=face_mesh if sc!="saliency" else None
                segs.append((s,"seg_{:02d}".format(i+1),False,sc,fm))

        for item in segs:
            check_cancel()
            if fmt=="talking_head":
                seg,label,zoom_bool,seg_crop,fm_use=item
            else:
                seg,label,zoom_bool=item; seg_crop=cfg.crop_mode; fm_use=face_mesh
            fp=process_segment(video_path, seg, label, parts_dir, enc,
                               fm_use, seg_crop, keywords,
                               caption_style=caption_style, srt_entries=srt_entries,
                               apply_zoom=zoom_bool, word_data=word_data)
            part_files.append(fp)

        stitched=str(fmt_dir/"stitched.mp4")
        stitch_parts(part_files,stitched,fmt_dir,enc)
        max_s=_format_max_s(fmt,cfg.min_duration)
        verify_duration(stitched,fmt+" stitched",max_s=max_s)
        for fp in part_files:
            try: os.remove(fp)
            except: pass

        current=stitched
        music_out=str(fmt_dir/"_tmp_music.mp4")
        result=mix_music(current,music_out,enc)
        if result==music_out and os.path.exists(music_out):
            _safe_remove(current); current=music_out

        grade_preset=cfg.color_grade if cfg.color_grade else COLOR_GRADE_DEFAULT
        graded=str(fmt_dir/"_tmp_graded.mp4")
        apply_color_grade(current,graded,enc,preset=grade_preset)
        _safe_remove(current); current=graded

        if not verify_streams(current, fmt+" graded"):
            return {"format":fmt,"output":"","duration":0,"status":"failed: missing streams"}

        final_path=str(fmt_dir/"SHORT_{}.mp4".format(fmt.upper()))
        os.rename(current,final_path)
        thumb=str(fmt_dir/"thumb_{}.jpg".format(fmt.upper()))
        extract_thumbnail(final_path,thumb,at_sec=2.0)
        dur=verify_duration(final_path,fmt+" final",max_s=max_s)
        print("\n  OK {} done: {:.1f}s -> {}".format(fmt.upper(),dur,final_path))
        return {"format":fmt,"output":final_path,"duration":dur,"status":"ok","thumbnail":thumb}

    except SystemExit: raise
    except Exception as e:
        import traceback; traceback.print_exc()
        print("\n  FAILED {} : {}".format(fmt.upper(),e))
        return {"format":fmt,"output":"","duration":0,"status":"failed: {}".format(e)}


# ===================================================
#  yt-dlp DOWNLOAD
# ===================================================
def download_video(url: str, output_path: str, max_retries: int = 3):
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--upgrade", "yt-dlp"], check=False)

    # Write cookies from base64 env var (most reliable method)
    cookies_path = "/app/youtube_cookies.txt"
    cookies_b64 = os.environ.get("YOUTUBE_COOKIES_B64", "")
    cookies_raw = os.environ.get("YOUTUBE_COOKIES_CONTENT", "")

    if cookies_b64:
        import base64
        decoded = base64.b64decode(cookies_b64).decode("utf-8")
        with open(cookies_path, "w") as cf:
            cf.write(decoded)
        print("  Cookies written from base64 env var ({} bytes)".format(len(decoded)))
    elif cookies_raw:
        with open(cookies_path, "w") as cf:
            cf.write(cookies_raw)
        print("  Cookies written from raw env var ({} bytes)".format(len(cookies_raw)))
    elif os.path.exists(cookies_path):
        print("  Using existing cookies file")
    else:
        print("  WARNING: No cookies found -- set YOUTUBE_COOKIES_B64 in Railway variables")

    cookies_args = ["--cookies", cookies_path] if os.path.exists(cookies_path) else []

    def _ensure_h264(path):
        """Re-encode to H264 if the video uses AV1/VP9 which OpenCV can't read."""
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=codec_name",
                            "-of", "default=noprint_wrappers=1:nokey=1", path],
                           capture_output=True, text=True)
        codec = r.stdout.strip().lower()
        print("  Video codec: {}".format(codec))
        if codec in ("av1", "vp9", "vp8", "hevc"):
            print("  Re-encoding {} -> H264 for OpenCV compatibility...".format(codec))
            tmp = path + "_h264.mp4"
            subprocess.run([FFMPEG, "-y", "-i", path,
                            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                            "-c:a", "aac", tmp], check=True, stderr=subprocess.DEVNULL)
            os.replace(tmp, path)
            print("  Re-encode done")

    # PO Token args (if set)
    visitor_data = os.environ.get("YOUTUBE_VISITOR_DATA", "")
    po_token     = os.environ.get("YOUTUBE_PO_TOKEN", "")
    po_args = []
    if visitor_data and po_token:
        po_args = [
            "--extractor-args",
            "youtube:visitor_data={};po_token=web+{}".format(visitor_data, po_token)
        ]
        print("  Using PO Token authentication")

    # Proxy support (helps bypass IP blocks on cloud servers)
    proxy = os.environ.get("YTDLP_PROXY", "")
    proxy_args = ["--proxy", proxy] if proxy else []
    if proxy:
        print("  Using proxy: {}".format(proxy))

    for attempt in range(1, max_retries+1):
        try:
            if attempt > 1:
                time.sleep(5 * attempt)  # back off on retries to avoid 429
            r = subprocess.run([
                sys.executable, "-m", "yt_dlp",
                "--no-check-certificate",
                "--extractor-retries", "3",
                "--sleep-interval", "2",
                "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "--add-header", "Accept-Language:en-US,en;q=0.9",
                "-f", "bestvideo[vcodec^=avc][ext=mp4]+bestaudio[ext=m4a]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/mp4",
                "-o", output_path, url
            ] + cookies_args + po_args + proxy_args)
            if r.returncode == 0:
                _ensure_h264(output_path)
                return
            r2 = subprocess.run([
                sys.executable, "-m", "yt_dlp",
                "--no-check-certificate",
                "--sleep-interval", "2",
                "-f", "bestvideo[vcodec^=avc]+bestaudio/best[ext=mp4]/best",
                "-o", output_path, url
            ] + cookies_args + po_args + proxy_args)
            if r2.returncode == 0:
                _ensure_h264(output_path)
                return
            raise subprocess.CalledProcessError(r2.returncode, "yt_dlp")
        except subprocess.CalledProcessError:
            if attempt == max_retries:
                print("  Download failed after {} attempts.".format(max_retries)); raise
            wait = 5 * attempt
            print("  Attempt {} failed -- retrying in {}s...".format(attempt, wait))
            time.sleep(wait)


# ===================================================
#  SESSION
# ===================================================
def save_session(session_dir, data):
    with open(session_dir/"session_data.json","w",encoding="utf-8") as fh:
        json.dump(data,fh,indent=2,ensure_ascii=False)

def load_session(session_dir):
    fp=session_dir/"session_data.json"
    if not fp.exists(): raise FileNotFoundError(str(fp))
    with open(fp) as fh: return json.load(fh)


# ===================================================
#  MAIN PIPELINE
# ===================================================
def run_pipeline(cfg: UserConfig):
    global _active_session_dir
    BASE=Path(os.getcwd())
    _banner("Pipeline v8  [{}] [{}] [min {}s]{}".format(
        "+".join(cfg.formats),cfg.crop_mode,cfg.min_duration,
        "  [DRY RUN]" if cfg.dry_run else ""))
    enc=detect_gpu_encoder()

    if cfg.resume_dir:
        session_dir=Path(cfg.resume_dir); _active_session_dir=session_dir
        session=load_session(session_dir)
        video_path=session["video_path"]; srt_path=session["srt_path"]
        entries=parse_srt(srt_path); srt_entries=entries
        injected=session.get("injected_rules","")
        words_path=session_dir/"transcripts"/"words.json"
        word_data=json.loads(words_path.read_text()) if words_path.exists() else []
        print("  Resuming: {}".format(session_dir))
    else:
        if not cfg.url: cfg.url=input("\n  Paste YouTube URL: ").strip()
        ts=datetime.now().strftime("%Y%m%d_%H%M%S")
        session_dir=BASE/"sessions"/ts; session_dir.mkdir(parents=True,exist_ok=True)
        _active_session_dir=session_dir
        for d in ["input_videos","audio","transcripts"]: (session_dir/d).mkdir(exist_ok=True)
        video_path=str(session_dir/"input_videos"/"video.mp4")
        audio_path=str(session_dir/"audio"/"audio.mp3")
        srt_path=str(session_dir/"transcripts"/"audio.srt")

        progress("Downloading...",0.0); download_video(cfg.url,video_path)
        progress("Downloading...",1.0); check_cancel()

        progress("Extracting audio...",0.0)
        subprocess.run([FFMPEG,"-y","-i",video_path,"-t","600","-vn","-acodec","mp3",audio_path],
                       check=True,stderr=subprocess.DEVNULL)
        progress("Extracting audio...",1.0); check_cancel()

        progress("Transcribing...",0.0)
        entries,word_data=transcribe(audio_path,session_dir)
        progress("Transcribing...",1.0); check_cancel()

        if not entries: print("  ERROR: Empty transcript"); sys.exit(1)
        srt_entries=parse_srt(srt_path) if os.path.exists(srt_path) else entries
        tx=transcript_text(entries); injected=""
        if cfg.custom_prompt: injected=run_prompt_agent(cfg.custom_prompt,tx)

        session={
            "url":cfg.url,"video_path":video_path,"srt_path":srt_path,
            "formats":cfg.formats,"crop_mode":cfg.crop_mode,"min_duration":cfg.min_duration,
            "custom_prompt":cfg.custom_prompt,"injected_rules":injected,
            "word_timestamps":len(word_data)>0,"caption_style":cfg.caption_style,
            "created_at":datetime.now().isoformat(),"status":"ready"
        }
        save_session(session_dir,session)
        caption_mode=cfg.caption_style if cfg.caption_style else CAPTION_STYLE_DEFAULT
        if caption_mode=="none": print("\n  Captions : disabled")
        elif word_data: print("\n  Captions : word-level + style={}".format(caption_mode))
        else: print("\n  Captions : SRT-timed + style={}".format(caption_mode))

    if cfg.crop_mode in ("mediapipe","hybrid"):
        face_mesh,cfg.crop_mode=_init_mediapipe(cfg.crop_mode)
    else:
        face_mesh=None; print("  Crop: saliency-only")

    results=[]
    for fmt in cfg.formats:
        check_cancel()
        result=run_format(fmt,video_path,entries,cfg,session_dir,enc,face_mesh,injected,
                          word_data=word_data,srt_entries=srt_entries)
        results.append(result)

    if face_mesh:
        try: face_mesh.close()
        except: pass

    _banner("ALL DONE -- Summary")
    print()
    print("  {:<14} {:<10} {:<10} {}".format("FORMAT","STATUS","DURATION","OUTPUT"))
    print("  " + "-"*60)
    for r in results:
        dur_str="{:.1f}s".format(r["duration"]) if r["duration"] else "-"
        status="OK" if r["status"]=="ok" else "FAIL"
        out=os.path.basename(r["output"]) if r["output"] else "-"
        print("  {:<14} {:<10} {:<10} {}".format(r["format"],status,dur_str,out))
    print()
    ok=[r for r in results if r["status"]=="ok"]
    if ok:
        print("  Output folder : {}".format(session_dir))
        caption_mode=cfg.caption_style if cfg.caption_style else CAPTION_STYLE_DEFAULT
        print("  Captions      : {}{}".format(
            "OFF" if caption_mode=="none" else caption_mode,
            " (word-level)" if word_data and caption_mode!="none" else
            " (SRT-timed)"  if caption_mode!="none" else ""))
        print("  Color grade   : {}".format(cfg.color_grade or COLOR_GRADE_DEFAULT))
        music=_pick_music()
        print("  Music         : {}".format(os.path.basename(music) if music else "none"))
        for r in ok:
            if r["duration"]<cfg.min_duration:
                print("  WARNING {} is {:.0f}s -- below {}s target".format(
                    r["format"],r["duration"],cfg.min_duration))
    else:
        print("  All formats failed.")
    print("="*62)
    return results  # ← CLOUD FIX 4: bot reads this to know output paths


# ===================================================
#  HELPERS
# ===================================================
def _safe_remove(path):
    try:
        if path and os.path.exists(path): os.remove(path)
    except Exception: pass

def _parse_json(raw):
    try: return json.loads(raw)
    except json.JSONDecodeError as e:
        print("  JSON parse error: {}".format(e))
        print("  Raw:\n{}".format(raw[:400])); sys.exit(1)

def _save_json(path, data):
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    with open(path,"w",encoding="utf-8") as fh:
        json.dump(data,fh,indent=2,ensure_ascii=False)


# ===================================================
#  ENTRY POINT
# ===================================================
if __name__=="__main__":
    parser=argparse.ArgumentParser(description="YouTube Shorts Generator v8")
    parser.add_argument("--url",     help="YouTube URL")
    parser.add_argument("--resume",  help="Resume from session directory")
    parser.add_argument("--dry-run", action="store_true")
    args=parser.parse_args()
    cfg=get_user_config(args)
    run_pipeline(cfg)
