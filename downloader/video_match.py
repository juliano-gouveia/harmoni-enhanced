"""Picks the YouTube search results that are the wanted song, going by their title, channel, length and views."""

import math
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Iterable, Optional

EXACT, NORMAL, LOOSE = "exact", "normal", "loose"
PROFILES = (EXACT, NORMAL, LOOSE)

EXACT_SECONDS = 2  # YouTube rounds lengths, so the same recording can be a second or so off
EXTRA_LEEWAY = 5  # seconds the normal profile allows on top of the tolerance, since the names match as well
MAX_OTHER_WORDS = 3
OTHER_WORD_COST = 4  # one unexplained word in a video title counts as much as this many seconds
MIN_JOINED_LENGTH = 6
MIN_FUZZY_LENGTH = 5
FUZZY_RATIO = 0.85
VIEWS_WORTH = 2  # ten times the views make up for this many seconds
LOOSE_TITLE_SHARE = 0.6
LOOSE_OTHER_WORD_COST = 2
LOOSE_COST = 30  # seconds a missing artist or another version counts for in the loose profile

# A video with one of these is a different recording, unless the song's own title has the word too
VERSION_WORDS = frozenset(
    "live remix cover karaoke instrumental acoustic sped slowed reverb nightcore 8d mashup reaction tutorial "
    "choir clean bootleg demo parody performance performed vivo concert concierto unplugged acustico acustica".split()
)
# Uploads of these often name the show or series, where another word in a remix means another remixer
ACOUSTIC_WORDS = frozenset("unplugged acustico acustica".split())
# Words that say what kind of upload it is, not which recording
LABEL_WORDS = frozenset(
    "the a an and by of ft feat featuring with x prod official music video audio lyric lyrics lyrical letra visualizer "
    "visualiser videoclip clip oficial hd hq 4k mv topic vevo".split()
)
FILLER_WORDS = LABEL_WORDS | frozenset(
    "remaster remastered version original mix single album edit radio explicit".split()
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


def _find_word(word: str, found: set[str]) -> Optional[str]:
    """Return the word of a video title that is this word, allowing another spelling of longer words.

    @param word: Word of the song title.
    @param found: Words of the video title.
    """
    if word in found:
        return word
    if len(word) < MIN_FUZZY_LENGTH or word.isdigit():
        return None
    return next((other for other in found if len(other) >= MIN_FUZZY_LENGTH and not other.isdigit()
                 and SequenceMatcher(None, word, other).ratio() >= FUZZY_RATIO), None)


def allowed_seconds(profile: str, tolerance: float, loose_seconds: float) -> float:
    """Return how far a video's length may be from the song's.

    @param profile: One of PROFILES.
    @param tolerance: Tolerance of the normal profile.
    @param loose_seconds: Tolerance of the loose profile.
    """
    return {EXACT: EXACT_SECONDS, LOOSE: loose_seconds}.get(profile, tolerance + EXTRA_LEEWAY)


def _score(track: dict, title: str, video: dict, seconds: float, allowed: float, profile: str) -> Optional[float]:
    """Return how far a video is from the song, lower is better, or None when the profile refuses it.

    @param track: Track dict with artist, track and optionally artists.
    @param title: Song title to look for.
    @param video: Search result with title, channel and duration.
    @param seconds: Song length.
    @param allowed: Allowed length difference in seconds.
    @param profile: One of PROFILES.
    """
    try:
        difference = abs(float(video.get("duration")) - seconds)
    except (TypeError, ValueError):
        return None
    wanted, artist = _words(title), _words(track.get("artist"))
    artist = [w for w in artist if w != "the"] or artist
    found = set(_words(video.get("title")))
    if difference > allowed or not wanted or not artist:
        return None

    own_title = _words(track.get("track"))
    same_version = VERSION_WORDS & found == VERSION_WORDS & set(own_title)
    fillers = LABEL_WORDS if profile == EXACT else FILLER_WORDS
    known = {*wanted, *artist, *own_title, *_words(track.get("artists")), *fillers}

    if profile == EXACT:
        if set(wanted) <= found and set(artist) <= found and same_version and not found - known:
            return difference
        return None

    matches = [_find_word(word, found) for word in wanted]
    others = len(found - known - set(matches))
    by_artist = _by_artist(artist, found, _words(video.get("channel") or video.get("uploader")))
    if profile == LOOSE:
        share = sum(m is not None for m in matches) / len(matches)
        if share < LOOSE_TITLE_SHARE:
            return None
        return (difference + others * LOOSE_OTHER_WORD_COST
                + LOOSE_COST * ((not by_artist) + (not same_version) + 2 * (1 - share)))

    if None in matches or not by_artist or not same_version:
        return None
    # "Song (Someone Else's Remix)" is not the remix the user has
    if others > (0 if (VERSION_WORDS - ACOUSTIC_WORDS) & set(own_title) else MAX_OTHER_WORDS):
        return None
    return difference + others * OTHER_WORD_COST


def _popularity(video: dict) -> float:
    """Return how many seconds a video's views are worth, 0 when they are unknown.

    @param video: Search result, read for view_count.
    """
    try:
        return VIEWS_WORTH * math.log10(max(1, int(video.get("view_count"))))
    except (TypeError, ValueError):
        return 0


def rank_matches(
    track: dict, title: str, videos: Iterable[dict], seconds: float, allowed: float, profile: str = NORMAL
) -> list[str]:
    """Return the ids of the search results that are the song, the best one first.

    Views only choose between videos that all fit, so a popular video of another version is still refused.

    @param track: Track dict with artist, track and optionally artists.
    @param title: Song title to look for, which may be simpler than the track's own.
    @param videos: Search results with id, title, channel, duration and view_count.
    @param seconds: Song length.
    @param allowed: Allowed length difference in seconds.
    @param profile: One of PROFILES.
    """
    scored = [(score - _popularity(video), video["id"]) for video in videos
              if (score := _score(track, title, video, seconds, allowed, profile)) is not None]
    return [video_id for _, video_id in sorted(scored, key=lambda pair: pair[0])]
