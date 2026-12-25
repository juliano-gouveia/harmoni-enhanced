"""Tests for finding a song further down the search results by its title, channel and length."""

import json
import unittest
from unittest import mock

from downloader import ytdlp_command
from downloader.video_match import best_match
from downloader.ytdlp_command import DownloadResult, run_download


def _video(n: int, title: str, channel: str, duration: float) -> dict:
    """Return a search result whose id ends in n."""
    return {"id": f"video{n:06d}", "title": title, "channel": channel, "duration": duration}


class TestBestMatch(unittest.TestCase):
    def _match(self, artist: str, title: str, *videos: dict, seconds: float = 200, **track):
        """Return the number of the chosen video, or None."""
        found = best_match({"artist": artist, "track": title, **track}, title, videos, seconds, 15)
        return int(found[5:]) if found else None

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


class TestWideSearch(unittest.TestCase):
    TRACK = {"artist": "Yudi Fox", "track": "Moça Louca", "duration_ms": "200000"}
    MISMATCH = DownloadResult(False, None, "No search result within 15s of the track length.")

    def _run(self, results: list, videos: list, config=None):
        """Run a download with made-up outcomes and return its result, the download commands and the search commands."""
        lines = ["WARNING: something", *(json.dumps(v) for v in videos)]
        with mock.patch.object(ytdlp_command, "_run_once", side_effect=results) as once, \
                mock.patch.object(ytdlp_command, "_run_ytdlp", return_value=(lines, None)) as search:
            result = run_download(self.TRACK, "out", "mp3", config or {})
        return result, [c.args[0] for c in once.call_args_list], [c.args[0] for c in search.call_args_list]

    def test_downloads_the_matching_video_after_a_length_mismatch(self):
        result, downloads, searches = self._run(
            [self.MISMATCH, DownloadResult(True, "x.mp3")], [_video(7, "Moça Louca", "Yudi Fox", 201)])
        self.assertTrue(result.success)
        self.assertIn("ytsearch15:Yudi Fox - Moça Louca", searches[0])
        self.assertIn("https://www.youtube.com/watch?v=video000007", downloads[1])

    def test_a_failed_match_is_retried_with_other_clients_and_reported(self):
        failed = DownloadResult(False, None, "This track is age-restricted")
        result, downloads, searches = self._run(
            [self.MISMATCH, failed, failed], [_video(7, "Moça Louca", "Yudi Fox", 201)])
        self.assertEqual(result.error, "This track is age-restricted")
        self.assertIn("--extractor-args", downloads[2])
        self.assertIn("https://www.youtube.com/watch?v=video000007", downloads[2])
        self.assertEqual(len(searches), 1)

    def test_no_match_keeps_the_length_error_without_repeating_the_search(self):
        result, downloads, _ = self._run([self.MISMATCH], [_video(7, "Other", "Nobody", 200)])
        self.assertEqual(result.error, self.MISMATCH.error)
        self.assertEqual(len(downloads), 1)

    def test_other_errors_do_not_search_again(self):
        _, _, searches = self._run([DownloadResult(False, None, "ERROR: x")] * 2, [])
        self.assertEqual(searches, [])


if __name__ == "__main__":
    unittest.main()
