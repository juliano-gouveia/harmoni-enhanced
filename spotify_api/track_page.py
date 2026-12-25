"""Read cover art, track number and album artist from Spotify's public pages, which need no login or developer app."""

import html
import json
import re
import threading
import urllib.request
from typing import Any, Callable, Dict, Optional

from utils.logger import log_warning

TRACK_URL = "https://open.spotify.com/track/{id}"
ALBUM_EMBED_URL = "https://open.spotify.com/embed/album/{id}"
USER_AGENT = "HARMONI (+https://github.com/juliano-gouveia/harmoni-enhanced)"

_ID = re.compile(r"[A-Za-z0-9]{22}")
_META = re.compile(r'<meta (?:name|property)="([^"]+)" content="([^"]*)"')
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)

_cache: Dict[str, Dict[str, Any]] = {}
_cache_lock = threading.Lock()


def _fetch(url: str) -> str:
    """Download a page as text.

    @param url: Page URL.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read().decode("utf-8", "replace")


def _cached(url: str, parse: Callable[[str], Dict[str, Any]], fetch: Callable[[str], str]) -> Dict[str, Any]:
    """Return the parsed page, remembering successes so songs from one album share a request.

    @param url: Page URL.
    @param parse: Turns the page into a dict.
    @param fetch: Downloads a URL as text.
    """
    with _cache_lock:
        if url in _cache:
            return _cache[url]
    try:
        details = parse(fetch(url))
    except (OSError, AttributeError, KeyError, TypeError, ValueError) as e:
        log_warning(f"Couldn't read Spotify details from {url}: {e}")
        return {}
    with _cache_lock:
        _cache[url] = details
    return details


def _parse_track(page: str) -> Dict[str, Any]:
    """Return album id, cover, track number and release date from a track page.

    @param page: HTML of the track page.
    """
    meta = {k: html.unescape(v) for k, v in _META.findall(page)}
    album = _ID.search(meta.get("music:album", "").rsplit("/", 1)[-1])
    return {
        "album_id": album.group(0) if album else "",
        "album_art_url": meta.get("og:image", ""),
        "track_number": meta.get("music:album:track", ""),
        "release_date": meta.get("music:release_date", ""),
    }


def _parse_album(page: str) -> Dict[str, Any]:
    """Return album name, album artist and track count from an album embed page.

    @param page: HTML of the album embed page.
    """
    entity = json.loads(_NEXT_DATA.search(page).group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    return {
        "album": entity.get("name") or "",
        "album_artist": (entity.get("subtitle") or "").replace("\u00a0", " ").strip(),
        "track_total": str(len(entity.get("trackList") or []) or ""),
    }


def fetch_track_details(uri: str, *, fetch: Callable[[str], str] = _fetch) -> Dict[str, Any]:
    """Return public details for a Spotify track, or an empty dict when they can't be read.

    Keys are album, album_artist, album_art_url, track_number, track_total and release_date. Empty values are left out.

    @param uri: A spotify:track: URI.
    @param fetch: Downloads a URL as text, replaceable in tests.
    """
    if not (uri or "").startswith("spotify:track:"):
        return {}
    track_id: Optional[str] = uri.rsplit(":", 1)[-1]
    if not _ID.fullmatch(track_id):
        return {}
    details = dict(_cached(TRACK_URL.format(id=track_id), _parse_track, fetch))
    album_id = details.pop("album_id", "")
    if album_id:
        details.update(_cached(ALBUM_EMBED_URL.format(id=album_id), _parse_album, fetch))
    # The embed page can shorten very long albums, so a total below the track's own number is wrong.
    number, total = details.get("track_number", ""), details.get("track_total", "")
    if number.isdigit() and total.isdigit() and int(total) < int(number):
        details.pop("track_total")
    return {k: v for k, v in details.items() if v}
