"""Tests for full MP3 tagging from Exportify CSVs and Spotify's public pages. No network."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mutagen.id3 import ID3

from downloader import metadata, ytdlp_command
from downloader.ytdlp_command import DownloadResult, run_download
from spotify_api import track_page
from utils.loaders import parse_exportify_csv_for_queue

URI = "spotify:track:5YJ4BVvTFmVCxUyhKejHfR"
ALBUM = "6Q1kiSijkaHwoCwZUHW6IY"
JPEG = b"\xff\xd8\xff\xe0 fake cover"
TRACK_HTML = (
    '<meta property="og:image" content="https://i.scdn.co/image/abc"/>'
    f'<meta name="music:album" content="https://open.spotify.com/album/{ALBUM}"/>'
    '<meta name="music:album:track" content="5"/>'
    '<meta name="music:release_date" content="2003-07-01"/>'
)


def _album_html(count):
    entity = {"name": "El Abayarde", "subtitle": "Tego Calderón", "trackList": [{}] * count}
    data = {"props": {"pageProps": {"state": {"data": {"entity": entity}}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


def _fetch(count=20):
    return lambda url: TRACK_HTML if "/track/" in url else _album_html(count)


class TestTrackPage(unittest.TestCase):
    def setUp(self):
        track_page._cache.clear()
        self.addCleanup(track_page._cache.clear)

    def test_reads_cover_number_and_album_artist(self):
        self.assertEqual(track_page.fetch_track_details(URI, fetch=_fetch()), {
            "album": "El Abayarde", "album_artist": "Tego Calderón", "album_art_url": "https://i.scdn.co/image/abc",
            "track_number": "5", "track_total": "20", "release_date": "2003-07-01",
        })

    def test_drops_total_smaller_than_track_number(self):
        self.assertNotIn("track_total", track_page.fetch_track_details(URI, fetch=_fetch(3)))

    def test_network_failure_and_bad_uri_return_nothing(self):
        self.assertEqual(track_page.fetch_track_details(URI, fetch=mock.Mock(side_effect=OSError("offline"))), {})
        fetch = mock.Mock()
        self.assertEqual(track_page.fetch_track_details("spotify:local:x", fetch=fetch), {})
        fetch.assert_not_called()


class TestCsvDetails(unittest.TestCase):
    def test_queue_tracks_keep_all_csv_details(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "rap.csv")
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write("Track URI,ISRC,Track Name,Album Name,Artist Name(s),Release Date,Genres,Record Label\n"
                        f'{URI},US123,Song,Album,A;B,2003-07-01,"reggaeton,urbano",Label\n')
            track = parse_exportify_csv_for_queue(path)[0]
        self.assertEqual((track["artist"], track["artists"], track["playlist"]), ("A", "A, B", "rap"))
        self.assertEqual((track["uri"], track["isrc"], track["record_label"]), (URI, "US123", "Label"))
        self.assertEqual(track["release_date"], "2003-07-01")


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg to make an mp3")
class TestMp3Tags(unittest.TestCase):
    def test_comprehensive_writes_full_ipod_friendly_tags(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "a.mp3")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc", "-t", "0.2", path], check=True)
            track = {"artist": "A", "artists": "A, B", "track": "Song", "album": "CSV Album", "uri": URI, "isrc": "US123",
                     "genres": "reggaeton", "record_label": "Label", "release_date": "2003-07-01"}
            found = {"album": "Page Album", "album_artist": "A", "album_art_url": "u", "track_number": "5", "track_total": "20"}
            with mock.patch("spotify_api.track_page.fetch_track_details", return_value=found), \
                    mock.patch.object(metadata, "_download_album_art", return_value=JPEG):
                self.assertTrue(metadata.embed_track_metadata(path, track, template="comprehensive", allow_musicbrainz=False))
            raw = ID3(path, translate=False)
            self.assertEqual(raw.version[:2], (2, 3))
            got = {k: str(raw[k]) for k in ("TIT2", "TPE1", "TPE2", "TALB", "TRCK", "TYER", "TCON", "TSRC", "TPUB")}
            self.assertEqual(got, {"TIT2": "Song", "TPE1": "A, B", "TPE2": "A", "TALB": "CSV Album", "TRCK": "5/20",
                                   "TYER": "2003", "TCON": "reggaeton", "TSRC": "US123", "TPUB": "Label"})
            self.assertEqual([p.data for p in raw.getall("APIC")], [JPEG])


class TestForbiddenRetry(unittest.TestCase):
    def test_http_403_is_tried_again(self):
        results = [DownloadResult(False, None, "ERROR: HTTP Error 403: Forbidden"), DownloadResult(True, "x.mp3", None)]
        with mock.patch.object(ytdlp_command, "_run_once", side_effect=results) as once, \
                mock.patch.object(ytdlp_command, "FORBIDDEN_RETRY_DELAY", 0):
            self.assertTrue(run_download({"artist": "A", "track": "T"}, "out", "mp3", {}).success)
        self.assertEqual(once.call_count, 2)
        self.assertEqual(once.call_args_list[0].args[0], once.call_args_list[1].args[0])

    def test_hidden_search_results_get_a_longer_query(self):
        hidden = DownloadResult(False, None, ytdlp_command.NO_RESULTS_MESSAGE)
        results = [hidden, hidden, DownloadResult(True, "x.mp3", None)]
        with mock.patch.object(ytdlp_command, "_run_once", side_effect=results) as once:
            self.assertTrue(run_download({"artist": "Ne-Yo", "track": "Sexy Love"}, "out", "mp3", {}).success)
        self.assertIn("ytsearch1:Ne-Yo - Sexy Love official audio", once.call_args.args[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
