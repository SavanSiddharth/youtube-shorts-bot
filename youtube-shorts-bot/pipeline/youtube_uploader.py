"""
YouTube uploader — uploads a video file as a YouTube Short.
Uses OAuth2 credentials stored in youtube_credentials.json.

First-time setup:
    python pipeline/youtube_uploader.py --auth   (run on your LOCAL machine)
    Copy the generated youtube_credentials.json to the server / Railway volume.
"""
import os
import logging
import argparse
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow

logger = logging.getLogger(__name__)

SCOPES           = ["https://www.googleapis.com/auth/youtube.upload"]
CREDENTIALS_FILE = os.environ.get("YOUTUBE_CREDENTIALS_FILE", "/app/youtube_credentials.json")
CLIENT_SECRET    = os.environ.get("YOUTUBE_CLIENT_SECRET_FILE", "/app/client_secret.json")


def _get_credentials() -> Credentials:
    creds = None
    if os.path.exists(CREDENTIALS_FILE):
        creds = Credentials.from_authorized_user_file(CREDENTIALS_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(CREDENTIALS_FILE, "w") as f:
                f.write(creds.to_json())
        else:
            raise RuntimeError(
                "YouTube credentials missing or expired.\n"
                "Run:  python pipeline/youtube_uploader.py --auth  on your local machine "
                "then upload youtube_credentials.json to the server."
            )
    return creds


def upload_short(video_path: str, title: str,
                 description: str = "", tags: list = None) -> str:
    """Upload a video as a YouTube Short. Returns the YouTube video URL."""
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")

    creds   = _get_credentials()
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title":       title[:100],
            "description": description or f"#Shorts\n\n{title}",
            "tags":        (tags or []) + ["Shorts", "YouTube Shorts"],
            "categoryId":  "22",   # People & Blogs
        },
        "status": {
            "privacyStatus":           "private",  # Start private — approve in YouTube Studio
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        video_path,
        mimetype  = "video/mp4",
        resumable = True,
        chunksize = 1024 * 1024 * 5,   # 5 MB chunks
    )

    logger.info(f"Uploading {video_path} to YouTube...")
    request  = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            logger.info(f"  Upload progress: {int(status.progress() * 100)}%")

    video_id = response["id"]
    yt_url   = f"https://www.youtube.com/shorts/{video_id}"
    logger.info(f"  Uploaded: {yt_url}")
    return yt_url


def run_auth():
    """
    Run this ONCE on your local machine to generate youtube_credentials.json.
    Usage:  python pipeline/youtube_uploader.py --auth
    """
    if not os.path.exists(CLIENT_SECRET):
        print("ERROR: client_secret.json not found.")
        print("Download it from: Google Cloud Console → APIs → Credentials → OAuth 2.0 Client")
        return
    flow  = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET, SCOPES)
    creds = flow.run_local_server(port=0)
    with open("youtube_credentials.json", "w") as f:
        f.write(creds.to_json())
    print("✅ youtube_credentials.json saved. Upload this file to your server.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--auth",   action="store_true", help="Run OAuth2 flow (local only)")
    parser.add_argument("--upload", metavar="VIDEO",     help="Upload a video file directly")
    parser.add_argument("--title",  default="My Short",  help="Video title")
    args = parser.parse_args()

    if args.auth:
        run_auth()
    elif args.upload:
        url = upload_short(args.upload, args.title)
        print(f"Uploaded: {url}")
