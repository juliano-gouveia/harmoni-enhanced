"""Tests for finding a song further down the search results by its title, channel and length."""

import json
import unittest
from unittest import mock

from downloader import ytdlp_command
from downloader.video_match import EXACT, LOOSE, NORMAL, allowed_seconds, rank_matches
from downloader.ytdlp_command import DownloadResult, run_download


def _video(n: int, title: str, channel: str, duration: float) -> dict:
    """Return a search result whose id ends in n."""
    return {"id": f"video{n:06d}", "title": title, "channel": channel, "duration": duration}


class TestBestMatch(unittest.TestCase):
    def _match(self, artist: str, title: str, *videos: dict, seconds: float = 200, profile: str = NORMAL,
               loose: float = 60, **track):
        """Return the number of the best video, or None."""
        found = rank_matches({"artist": artist, "track": title, **track}, title, videos, seconds,
                             allowed_seconds(profile, 15, loose), profile)
        return int(found[0][5:]) if found else None

    def test_exact_wants_artist_title_and_length(self):
        for title, seconds, found in (
            ("Band A Song", 202, 1), ("Band - A Song (Official Audio)", 199, 1), ("Band - A Song", 203, None),
            ("Band - A Song (Radio Edit)", 200, None), ("Band - A Song live", 200, None), ("A Song", 200, None),
        ):
            self.assertEqual(self._match("Band", "A Song", _video(1, title, "Band", seconds), profile=EXACT), found, title)
        self.assertIsNone(self._match("Band", "Tarracha", _video(1, "Band Taracha", "Band", 200), profile=EXACT))

    def test_normal_allows_another_spelling_of_long_words(self):
        self.assertEqual(self._match("Band", "Ghetto Tarracha", _video(1, "Band - Ghetto Taracha 2007", "x", 200)), 1)
        self.assertIsNone(self._match("Band", "Love", _video(1, "Band - Live", "x", 200)))
        self.assertIsNone(self._match("Band", "Summer 12345", _video(1, "Band - Summer 12346", "x", 200)))

    def test_views_choose_between_videos_that_fit(self):
        def video(number: int, title: str, seconds: float, views) -> dict:
            return dict(_video(number, title, "Band", seconds), view_count=views)

        official = video(2, "Song (Official Audio)", 201, 180_000_000)
        self.assertEqual(self._match("Band", "Song", video(1, "Song", 200, 18_890), official), 2)
        self.assertEqual(self._match("Band", "Song", video(1, "Song", 200, None), official), 2)
        # A far more popular video still loses when it is much longer, and is refused when it is another version
        self.assertEqual(self._match("Band", "Song", video(1, "Song", 200, 18_890), video(2, "Song", 218, 9e8)), 1)
        for title in ("Song (Live)", "Song en vivo"):
            self.assertEqual(self._match("Band", "Song", video(1, "Song", 200, 10), video(2, title, 200, 9e9)), 1)

    def test_an_acoustic_song_may_name_its_series(self):
        self.assertEqual(self._match("Band", "Song - Acústico", _video(1, "Band | Song - Acústico #2OUMAIS", "Band", 200)), 1)
        self.assertIsNone(self._match("Band", "Song", _video(1, "Band | Song - Acústico", "Band", 200)))

    def test_loose_uses_its_own_length_difference(self):
        video = _video(1, "Song", "Someone", 255)
        self.assertEqual(self._match("Band", "Song", video, profile=LOOSE), 1)
        self.assertIsNone(self._match("Band", "Song", video, profile=LOOSE, loose=50))
        self.assertIsNone(self._match("Band", "Song", video))

    def test_loose_prefers_the_artist_and_version_and_needs_most_of_the_title(self):
        self.assertEqual(self._match("Band", "Song", _video(1, "Song", "Someone", 200), _video(2, "Band Song Live", "x", 202),
                                     _video(3, "Band - Song", "x", 215), profile=LOOSE), 3)
        self.assertEqual(self._match("Band", "One Two Three Four", _video(1, "one two three", "x", 200), profile=LOOSE), 1)
        self.assertIsNone(self._match("Band", "One Two Three Four", _video(1, "one two", "Band", 200), profile=LOOSE))

    def test_title_alone_counts_when_the_channel_is_the_artist(self):
        self.assertEqual(self._match("Yudi Fox", "Moça Louca", _video(1, "Moca Louca", "Yudi Fox", 201)), 1)
        self.assertEqual(self._match("Planetshakers", "Holy", _video(1, "Holy", "planetshakerstv", 200)), 1)
        self.assertEqual(self._match("Victony", "FRE$H", _video(1, "Fresh", "Victony - Topic", 200)), 1)
        self.assertIsNone(self._match("Yudi Fox", "Moça Louca", _video(1, "Moça Louca", "Someone Else", 200)))

    def test_short_artist_names_need_a_whole_word(self):
        self.assertIsNone(self._match("Kai", "Santa", _video(1, "Santa", "Kaito Videos", 200)))

    def test_allows_a_little_more_than_the_normal_tolerance(self):
        self.assertEqual(self._match("A", "Song", _video(1, "A - Song", "x", 220)), 1)
        self.assertIsNone(self._match("A", "Song", _video(1, "A - Song", "x", 221)))

    def test_prefers_the_closest_length(self):
        self.assertEqual(self._match("A", "Song", _video(1, "A - Song (Official Video)", "A", 215),
                                     _video(2, "Song", "A", 201)), 2)

    def test_other_recordings_are_refused(self):
        for title in ("A - Song (Live)", "A - Song Karaoke", "A - Song (Remix)", "A - Song sped up"):
            self.assertIsNone(self._match("A", "Song", _video(1, title, "A", 200)), title)
        self.assertIsNone(self._match("A", "Song - Remix", _video(1, "A - Song", "A", 200)))
        self.assertIsNone(self._match("A", "Song - Remix", _video(1, "A - Song (DJ Bob Remix)", "x", 200)))
        self.assertEqual(self._match("A", "Song - Remix", _video(1, "A, B - Song Remix", "A", 200), artists="A, B"), 1)

    def test_unrelated_videos_and_missing_lengths_are_refused(self):
        self.assertIsNone(self._match("Marty", "Working", _video(
            1, "Marty the Robot working at Stop and Shop Supermarket", "x", 200)))
        self.assertIsNone(self._match("A", "Song", _video(1, "A - Song", "A", None)))
        self.assertIsNone(self._match("", "Song", _video(1, "Song", "A", 200)))


class TestSearch(unittest.TestCase):
    TRACK = {"artist": "Yudi Fox", "track": "Moça Louca", "duration_ms": "200000"}
    GOOD = DownloadResult(True, "x.mp3")
    BLOCKED = DownloadResult(False, None, "This track is age-restricted")

    def _run(self, results: list, *searches: list, config=None, track=None):
        """Run a download with made-up outcomes and return its result, the download commands and the search commands."""
        outputs = [(["WARNING: something", *(json.dumps(v) for v in videos)], None) for videos in searches]
        with mock.patch.object(ytdlp_command, "_run_once", side_effect=results) as once, \
                mock.patch.object(ytdlp_command, "_run_ytdlp", side_effect=outputs) as search:
            result = run_download(track or self.TRACK, "out", "mp3", config or {})
        return result, [c.args[0][1] for c in once.call_args_list], [c.args[0][1] for c in search.call_args_list]

    def test_downloads_the_matching_video(self):
        result, downloads, searches = self._run(
            [self.GOOD], [_video(1, "Other", "x", 200), _video(7, "Moça Louca", "Yudi Fox", 201)])
        self.assertTrue(result.success)
        self.assertEqual(searches, ["ytsearch15:Yudi Fox - Moça Louca"])
        self.assertEqual(downloads, ["https://www.youtube.com/watch?v=video000007"])

    def test_a_blocked_video_is_followed_by_the_next_match(self):
        videos = [_video(n, "Moça Louca", "Yudi Fox", 200 + n) for n in range(1, 6)]
        result, downloads, _ = self._run([self.BLOCKED, self.BLOCKED, self.GOOD], videos)
        self.assertTrue(result.success)
        self.assertEqual([d[-1] for d in downloads], ["1", "1", "2"])
        result, downloads, _ = self._run([self.BLOCKED] * 6, videos)
        self.assertEqual(result.error, self.BLOCKED.error)
        self.assertEqual([d[-1] for d in downloads], list("112233"))

    def test_no_match_says_what_to_do_in_each_profile(self):
        for profile, words in (("exact", "Normal profile"), ("normal", "Loose profile"), ("loose", "Nothing similar")):
            result, downloads, searches = self._run(
                [], *[[_video(7, "Other", "Nobody", 200)]] * 2, config={"match_profile": profile})
            self.assertIn(words, result.error)
            self.assertEqual((downloads, searches[1:]), ([], ['ytsearch15:"Yudi Fox" "Moça Louca"']))

    def test_profile_and_loose_seconds_come_from_the_config(self):
        videos = [_video(7, "Moça Louca", "Nobody", 290)]
        for config, good in (({}, False), ({"match_profile": "loose"}, False), ({"match_profile": "what"}, False),
                             ({"match_profile": "loose", "loose_match_seconds": 90}, True)):
            result, _, _ = self._run([self.GOOD], videos, videos, config=config)
            self.assertEqual(result.success, good, config)

    def test_hidden_results_get_a_longer_search(self):
        _, _, searches = self._run([self.GOOD], [], [], [_video(7, "Moça Louca", "Yudi Fox", 201)])
        self.assertEqual(searches[2], "ytsearch15:Yudi Fox - Moça Louca official audio")

    def test_unknown_length_takes_the_first_result_except_in_exact(self):
        track = {"artist": "A", "track": "B", "duration_ms": ""}
        _, downloads, searches = self._run([self.GOOD], track=track)
        self.assertEqual((downloads, searches), (["ytsearch1:A - B"], []))
        result, downloads, _ = self._run([], track=track, config={"match_profile": "exact"})
        self.assertIn("length isn't known", result.error)
        self.assertEqual(downloads, [])

    def test_the_isrc_is_searched_first(self):
        track = dict(self.TRACK, isrc="qz-zz8-25-91319")
        result, downloads, searches = self._run([self.GOOD], [_video(7, "Moca Louca", "Other Name", 203)], track=track)
        self.assertTrue(result.success)
        self.assertEqual((downloads[0][-1], searches), ("7", ["ytsearch5:QZZZ82591319"]))

    def test_the_name_is_searched_when_the_isrc_does_not_help(self):
        track, good = dict(self.TRACK, isrc="QZZZ82591319"), _video(8, "Moça Louca", "Yudi Fox", 200)
        for wrong in ([], [_video(7, "Moça Louca", "Yudi Fox", 210)], [_video(7, "Something Else", "Yudi Fox", 200)]):
            _, downloads, searches = self._run([self.GOOD], wrong, [good], track=track)
            self.assertEqual(([d[-1] for d in downloads], len(searches)), (["8"], 2))
        # A video that won't download is not tried twice
        first = _video(7, "Moça Louca", "Yudi Fox", 200)
        _, downloads, _ = self._run([self.BLOCKED, self.BLOCKED, self.GOOD], [first], [first, good], track=track)
        self.assertEqual([d[-1] for d in downloads], list("778"))
        result, _, _ = self._run([self.BLOCKED] * 2, [first], [first], track=track)
        self.assertEqual(result.error, self.BLOCKED.error)

    def test_a_bad_isrc_is_not_searched(self):
        _, _, searches = self._run([self.GOOD], [_video(7, "Moça Louca", "Yudi Fox", 201)],
                                   track=dict(self.TRACK, isrc="none"))
        self.assertEqual(searches, ["ytsearch15:Yudi Fox - Moça Louca"])

    def test_a_settings_problem_stops_after_one_search(self):
        bad = DownloadResult(False, None, ytdlp_command.BAD_ARGS_PREFIX + "x")
        with mock.patch.object(ytdlp_command, "_run_ytdlp", return_value=([], bad)) as search:
            self.assertEqual(run_download(self.TRACK, "out", "mp3", {}), bad)
        search.assert_called_once()


if __name__ == "__main__":
    unittest.main()
