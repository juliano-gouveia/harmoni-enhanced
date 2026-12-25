"""Warns before the queue downloads faster than YouTube allows."""

from typing import Optional

from downloader.ytdlp_command import uses_cookies
from utils.ytdlp_args import build_extra_ytdlp_args

# From yt-dlp's wiki: about 300 videos an hour as a guest and 2,000 with an account. YouTube does not publish them.
GUEST_LIMIT = 300
ACCOUNT_LIMIT = 2000
# Measured over 4,000 songs at 8 at once, which gave 1,400 to 1,900 songs an hour. A slow connection gives less.
SONGS_PER_HOUR_EACH = 200
CLOSE_TO_LIMIT = 0.9
OVER_LIMIT = 1.2


def rate_warning(count: int, waiting: int, config: dict) -> Optional[tuple[bool, str]]:
    """Return whether being blocked is very likely and what to tell the user, or None when the speed is fine.

    @param count: Songs downloading at once.
    @param waiting: Songs left in the queue. A short queue ends before the limit is reached.
    @param config: App config, read for cookies in ytdlp_extra_args.
    """
    signed_in = uses_cookies(build_extra_ytdlp_args(config))
    limit = ACCOUNT_LIMIT if signed_in else GUEST_LIMIT
    speed = count * SONGS_PER_HOUR_EACH
    if waiting:
        speed = min(speed, waiting)
    if speed <= limit * CLOSE_TO_LIMIT:
        return None
    severe = speed > limit * OVER_LIMIT
    best = int(limit * CLOSE_TO_LIMIT // SONGS_PER_HOUR_EACH)
    chance = "will very likely" if severe else "might"
    who = "when signed in" if signed_in else "without signing in"
    text = (f"YouTube {chance} block you for a while at this speed. It allows about {limit:,} songs an hour {who}, "
            f"which is around {best} at once.")
    if not signed_in:
        text += f" Signing in raises it to about {ACCOUNT_LIMIT:,}."
    return severe, text
