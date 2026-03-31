"""
Airtable client — manages the approval queue.
Table: "Shorts Queue"
"""
import requests
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class AirtableClient:
    TABLE = "Shorts Queue"

    def __init__(self, api_key: str, base_id: str):
        self.base = f"https://api.airtable.com/v0/{base_id}/{self.TABLE}"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    # ── Internal helpers ──────────────────────────────────────

    def _post(self, payload: dict):
        try:
            r = requests.post(self.base, headers=self.headers, json=payload)
            if not r.ok:
                logger.error(f"Airtable POST error {r.status_code}: {r.text[:300]}")
                return None
            return r.json().get("id")
        except Exception as e:
            logger.error(f"Airtable POST failed: {e}")
            return None

    def _patch(self, record_id: str, fields: dict):
        try:
            r = requests.patch(
                f"{self.base}/{record_id}",
                headers=self.headers,
                json={"fields": fields},
            )
            if not r.ok:
                logger.error(f"Airtable PATCH error {r.status_code}: {r.text[:300]}")
        except Exception as e:
            logger.error(f"Airtable PATCH failed: {e}")

    # ── Public API ────────────────────────────────────────────

    def create_job(self, url: str, formats: list, custom_prompt: str) -> str:
        """Create a parent job record (status: Processing)."""
        record_id = self._post({
            "fields": {
                "URL":          url,
                "Formats":      ", ".join(formats),
                "Status":       "Processing",
                "CustomPrompt": custom_prompt,
                "CreatedAt":    datetime.now(timezone.utc).isoformat(),
            }
        })
        return record_id or "no-airtable-id"

    def create_output(self, parent_id: str, fmt: str, url: str,
                      video_path: str, duration: float) -> str:
        """Create a child output record (status: Awaiting Approval)."""
        record_id = self._post({
            "fields": {
                "URL":       url,
                "Formats":   fmt,
                "Status":    "Awaiting Approval",
                "VideoPath": video_path,
                "Duration":  int(round(duration)),
                "ParentJob": parent_id,
                "CreatedAt": datetime.now(timezone.utc).isoformat(),
            }
        })
        return record_id or parent_id

    def update_status(self, record_id: str, status: str,
                      yt_url: str = "", notes: str = ""):
        """Update status, and optionally YouTubeURL / Notes."""
        if not record_id or record_id == "no-airtable-id":
            return
        fields = {
            "Status":    status,
            "UpdatedAt": datetime.now(timezone.utc).isoformat(),
        }
        if yt_url:
            fields["YouTubeURL"] = yt_url
        if notes:
            fields["Notes"] = notes[:1000]
        self._patch(record_id, fields)

    def get_record(self, record_id: str) -> dict:
        try:
            r = requests.get(f"{self.base}/{record_id}", headers=self.headers)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"Airtable get_record failed: {e}")
            return {"fields": {}}

    def get_pending(self) -> list:
        """Return up to 20 records with status Awaiting Approval or Processing."""
        try:
            params = {
                "filterByFormula":    'OR(Status="Awaiting Approval", Status="Processing")',
                "sort[0][field]":     "CreatedAt",
                "sort[0][direction]": "desc",
                "maxRecords":         20,
            }
            r = requests.get(self.base, headers=self.headers, params=params)
            r.raise_for_status()
            return r.json().get("records", [])
        except Exception as e:
            logger.error(f"Airtable get_pending failed: {e}")
            return []

    def get_all(self, limit: int = 50) -> list:
        try:
            params = {
                "sort[0][field]":     "CreatedAt",
                "sort[0][direction]": "desc",
                "maxRecords":         limit,
            }
            r = requests.get(self.base, headers=self.headers, params=params)
            r.raise_for_status()
            return r.json().get("records", [])
        except Exception as e:
            logger.error(f"Airtable get_all failed: {e}")
            return []
