"""
Worker — wraps the pipeline for cloud execution.
Accepts a job_cfg dict with all user-selected options.
"""
import os
import sys
import logging
import glob
from pathlib import Path

logger = logging.getLogger(__name__)

PIPELINE_DIR = os.environ.get("PIPELINE_DIR", "/app/pipeline")
if PIPELINE_DIR not in sys.path:
    sys.path.insert(0, PIPELINE_DIR)


def process_job(url: str, job_cfg: dict, record_id: str) -> list:
    """
    Run the full pipeline for a single URL.

    job_cfg keys:
        formats        list[str]  e.g. ["hbp", "single"]
        crop_mode      str        "hybrid" | "mediapipe" | "saliency"
        min_duration   int        seconds
        caption_style  str        "impact_white" | "tiktok_box" | ...
        color_grade    str        "teal_orange" | "cinematic" | ...
        custom_prompt  str        free-text editor instruction

    Returns a list of result dicts, one per format:
        {"format", "status", "output_path", "duration", "airtable_id"}
    """
    from main import UserConfig, run_pipeline
    from airtable_client import AirtableClient

    airtable = AirtableClient(
        os.environ["AIRTABLE_API_KEY"],
        os.environ["AIRTABLE_BASE_ID"],
    )

    cfg               = UserConfig()
    cfg.url           = url
    cfg.formats       = job_cfg.get("formats",       ["single"])
    cfg.crop_mode     = job_cfg.get("crop_mode",     "hybrid")
    cfg.min_duration  = job_cfg.get("min_duration",  30)
    cfg.caption_style = job_cfg.get("caption_style", "impact_white")
    cfg.color_grade   = job_cfg.get("color_grade",   "teal_orange")
    cfg.custom_prompt = job_cfg.get("custom_prompt", "")
    cfg.dry_run       = False

    try:
        results = run_pipeline(cfg)
    except Exception as e:
        logger.exception("Pipeline crashed")
        airtable.update_status(record_id, "Failed", notes=str(e))
        return [{"format": fmt, "status": "failed", "error": str(e)}
                for fmt in cfg.formats]

    # Fallback: scan session dir if pipeline returned None
    if results is None:
        results = _collect_from_session(cfg)

    enriched = []
    for r in (results or []):
        if r.get("status") == "ok":
            at_out_id = airtable.create_output(
                parent_id  = record_id,
                fmt        = r["format"],
                url        = url,
                video_path = r.get("output", ""),
                duration   = r.get("duration", 0),
            )
            r["airtable_id"] = at_out_id
            r["output_path"] = r.get("output", "")
        enriched.append(r)

    airtable.update_status(record_id, "Done")
    return enriched


def _collect_from_session(cfg) -> list:
    """Scan the most-recently-modified session dir for output files."""
    sessions_dir = Path("/app/sessions")
    session_dirs = sorted(
        sessions_dir.glob("*"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not session_dirs:
        return []

    latest  = session_dirs[0]
    results = []

    for fmt in cfg.formats:
        pattern = str(latest / fmt / f"SHORT_{fmt.upper()}.mp4")
        matches = glob.glob(pattern)
        if matches:
            try:
                from main import get_duration
                video = matches[0]
                results.append({
                    "format":   fmt,
                    "status":   "ok",
                    "output":   video,
                    "duration": get_duration(video),
                })
            except Exception as e:
                results.append({"format": fmt, "status": "failed", "error": str(e)})
        else:
            results.append({
                "format": fmt,
                "status": "failed",
                "error":  "Output file not found",
            })

    return results
