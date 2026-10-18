"""Envoie out/episode.mp4 sur la chaine YouTube.

Les cles viennent des secrets GitHub (jamais ecrites dans le code) :
YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN.
YT_PRIVACY : private (defaut), unlisted ou public.
"""
import json
import os
import sys
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

OUT = Path("out")


def main():
    cid, secret, refresh = (os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        print("Cles YouTube absentes : la video est gardee dans GitHub, pas d'envoi.")
        return
    creds = Credentials(None, refresh_token=refresh, client_id=cid, client_secret=secret,
                        token_uri="https://oauth2.googleapis.com/token",
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    meta = json.loads((OUT / "meta.json").read_text())
    body = {
        "snippet": {"title": meta["title"], "description": meta["description"],
                    "tags": meta["tags"], "categoryId": "25", "defaultLanguage": "fr"},
        "status": {"privacyStatus": os.environ.get("YT_PRIVACY", "private"),
                   "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    media = MediaFileUpload(str(OUT / "episode.mp4"), mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    rep = None
    while rep is None:
        _, rep = req.next_chunk()
    vid = rep["id"]
    print("Video envoyee : https://youtu.be/" + vid)
    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(OUT / "miniature.jpg"))).execute()
    except Exception as e:
        print("Miniature non envoyee (compte YouTube a verifier par telephone) :", e)


if __name__ == "__main__":
    sys.exit(main())
