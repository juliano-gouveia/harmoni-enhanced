"""Picks the YouTube search result that is the wanted song, going by its title, channel and length."""

import re
import unicodedata
from typing import Iterable, Optional

EXTRA_LEEWAY = 5  # seconds allowed on top of the normal tolerance, since the names have to match as well
MAX_OTHER_WORDS = 3
OTHER_WORD_COST = 4  # one unexplained word in a video title counts as much as this many seconds
MIN_JOINED_LENGTH = 6

# A video with one of these is a different recording, unless the song's own title has the word too
VERSION_WORDS = frozenset(
    "live remix cover karaoke instrumental acoustic sped slowed reverb nightcore 8d mashup reaction tutorial "
    "choir clean bootleg demo parody performance performed".split()
)
FILLER_WORDS = frozenset(
    "the a an and by of ft feat featuring with x prod official music video audio lyric lyrics lyrical letra visualizer "
    "visualiser videoclip clip oficial hd hq 4k mv remaster remastered version original mix single album edit radio "
    "explicit topic vevo".split()
)


def _words(text: Optional[str]) -> list[str]:
    """Return the words of a text in lower case, without accents and punctuation.

    @param text: Title, artist or channel name.
    """
    text = unicodedata.normalize("NFKD", (text or "").replace("$", "s").casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", re.sub(r"['’`]", "", text))


def _by_artist(artist: list[str], title: set[str], channel: list[str]) -> bool:
    """Return whether the video title or the channel names the artist.

    @param artist: Words of the artist's name.
    @param title: Words of the video title.
    @param channel: Words of the channel name.
    """
    if set(artist) <= title or set(artist) <= set(channel):
        return True
    joined = "".join(artist)  # channels are often one word, such as "planetshakerstv"
    return len(joined) >= MIN_JOINED_LENGTH and joined in "".join(channel)


def _score(track: dict, title: str, video: dict, seconds: float, tolerance: float) -> Optional[float]:
    """Return how far a video is from the song, lower is better, or None when it is not the song.

    @param track: Track dict with artist, track and optionally artists.
    @param title: Song title to look for.
    @param video: Search result with title, channel and duration.
    @param seconds: Song length.
    @param tolerance: Allowed length difference in seconds.
    """
    try:
        difference = abs(float(video.get("duration")) - seconds)
    except (TypeError, ValueError):
        return None
    wanted, artist = _words(title), _words(track.get("artist"))
    artist = [w for w in artist if w != "the"] or artist
    found = set(_words(video.get("title")))
    if difference > tolerance + EXTRA_LEEWAY or not wanted or not artist or not set(wanted) <= found:
        return None
    if not _by_artist(artist, found, _words(video.get("channel") or video.get("uploader"))):
        return None

    versions = VERSION_WORDS & set(_words(track.get("track")))
    if VERSION_WORDS & found != versions:
        return None
    known = {*wanted, *artist, *_words(track.get("track")), *_words(track.get("artists")), *FILLER_WORDS}
    others = len(found - known)
    # "Song (Someone Else's Remix)" is not the remix the user has
    if others > (0 if versions else MAX_OTHER_WORDS):
        return None
    return difference + others * OTHER_WORD_COST


def best_match(track: dict, title: str, videos: Iterable[dict], seconds: float, tolerance: float) -> Optional[str]:
    """Return the id of the search result that is the song, or None when none is.

    @param track: Track dict with artist, track and optionally artists.
    @param title: Song title to look for, which may be simpler than the track's own.
    @param videos: Search results with id, title, channel and duration.
    @param seconds: Song length.
    @param tolerance: Allowed length difference in seconds.
    """
    scored = [(score, video["id"]) for video in videos
              if (score := _score(track, title, video, seconds, tolerance)) is not None]
    return min(scored, key=lambda pair: pair[0])[1] if scored else None
