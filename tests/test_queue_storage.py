"""Tests for keeping the download queue on disk between sessions."""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from downloader.ytdlp_command import DownloadResult
from gui.views.downloads_view import DownloadsView
from gui.workers import queue_storage
from gui.workers.download_queue import DownloadQueue, DownloadStatus
from gui.workers.download_worker import DownloadWorker, has_title_tag
from gui.workers.queue_storage import QueueStorage

APP = QApplication.instance() or QApplication([])


class TestQueueStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "data", "queue.json")

    def _open(self, queue=None):
        """Return a queue and its storage, as a fresh start of the app would build them."""
        queue = queue or DownloadQueue()
        storage = QueueStorage(queue, self.path)
        self.addCleanup(lambda: APP.aboutToQuit.disconnect(storage.save))
        return queue, storage

    def test_queue_comes_back_with_statuses_and_details(self):
        queue, storage = self._open()
        track = {"artist": "Beyoncé", "track": "Halo", "album": "X", "duration_ms": 1000}
        items = queue.add_tracks([track, dict(track, track="B"), dict(track, track="C"), dict(track, track="D")], "Pop")
        queue.update_item_status(items[0].id, DownloadStatus.COMPLETED, progress=100, file_path="a.mp3")
        queue.update_item_status(items[1].id, DownloadStatus.FAILED, error_message="boom")
        queue.update_item_status(items[2].id, DownloadStatus.DOWNLOADING, progress=40)
        storage.save()

        restored, _ = self._open()

        self.assertEqual([i.status.value for i in restored.items], ["completed", "failed", "pending", "pending"])
        self.assertEqual(restored.items[0], items[0])
        self.assertEqual(restored.items[1].error_message, "boom")
        self.assertEqual(restored.items[2].progress, 0)
        self.assertEqual(restored.items[3].track_data, dict(track, track="D"))

    def test_changes_are_saved_without_quitting(self):
        with mock.patch.object(queue_storage, "SAVE_DELAY_MS", 20):
            queue, _ = self._open()
        queue.add_track("A", "B")
        deadline = time.monotonic() + 5
        while not os.path.exists(self.path) and time.monotonic() < deadline:
            APP.processEvents()
            time.sleep(0.01)
        self.assertEqual(len(self._open()[0].items), 1)

    def test_cleared_queue_stays_cleared(self):
        queue, storage = self._open()
        queue.add_track("A", "B")
        storage.save()
        queue.clear_all()
        storage.save()
        self.assertEqual(self._open()[0].items, [])

    def test_unreadable_entries_and_files_do_not_stop_the_app(self):
        os.makedirs(os.path.dirname(self.path))
        good = {"id": "1", "artist": "A", "track": "B", "status": "pending"}
        for content, count in ((json.dumps([good, {"id": "2"}, 5, dict(good, status="?")]), 1), ('{"a": 1}', 0), ("[{", 0)):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(content)
            self.assertEqual(len(self._open()[0].items), count, content)

    def test_downloads_page_shows_the_restored_queue(self):
        queue, storage = self._open()
        done, bad, _ = (queue.add_track("A", t) for t in "xyz")
        queue.update_item_status(done.id, DownloadStatus.COMPLETED, progress=100)
        queue.update_item_status(bad.id, DownloadStatus.FAILED, error_message="boom")
        storage.save()

        restored = DownloadQueue()
        view = DownloadsView({}, restored)
        self.addCleanup(view.deleteLater)
        self._open(restored)

        self.assertEqual([view.table.item(r, 3).text() for r in range(3)], ["Completed", "Failed", "Pending"])
        self.assertEqual(view.table.item(1, 4).text(), "boom")
        self.assertEqual(view.progress_text.text(), "66%")
        self.assertEqual(view.pending_card.value_label.text(), "1")

    def test_songs_cut_off_by_quitting_are_pending_next_time(self):
        queue, storage = self._open()
        view = DownloadsView({"output_dir": self.tmp.name}, queue)
        self.addCleanup(view.deleteLater)
        item = queue.add_track("A", "B")
        started = threading.Event()

        def run(*args, cancel_check=None, **kwargs):
            started.set()
            while not cancel_check():
                time.sleep(0.01)
            return DownloadResult(False, None, "Cancelled")

        with mock.patch("gui.workers.download_worker.run_download", side_effect=run), \
             mock.patch("utils.ffmpeg.configure_ffmpeg_path"):
            view._start_downloads()
            self.assertTrue(started.wait(5))
            view._stop_for_quit()
            storage.save()
        self.assertEqual(item.status, DownloadStatus.PENDING)
        self.assertEqual(self._open()[0].pending_count, 1)
        APP.processEvents()

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_untagged_leftover_file_gets_its_tags(self):
        path = os.path.join(self.tmp.name, "A - B.mp3")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc", "-t", "1", path], check=True)
        self.assertFalse(has_title_tag(path))
        queue = DownloadQueue()
        item = queue.add_track("A", "B")
        config = {"output_dir": self.tmp.name, "enable_musicbrainz_lookup": False}
        self.assertTrue(DownloadWorker(queue, config)._download_single(item)[0])
        self.assertTrue(has_title_tag(path))

    def test_song_cut_off_mid_conversion_is_downloaded_again(self):
        queue = DownloadQueue()
        item = queue.add_track("A", "B")
        worker = DownloadWorker(queue, {"output_dir": self.tmp.name, "enable_metadata_embedding": False})
        mp3, webm = (os.path.join(self.tmp.name, "A - B" + ext) for ext in (".mp3", ".webm"))
        done = DownloadResult(True, mp3, None)
        listdir = os.listdir
        for files, again, backwards in (((mp3, webm), True, False), ((mp3, webm), True, True), ((webm,), True, False),
                                        ((mp3,), False, False)):
            for path in (mp3, webm):
                if os.path.exists(path):
                    os.remove(path)
            for path in files:
                open(path, "wb").close()
            with mock.patch("gui.workers.download_worker.run_download", return_value=done) as run, \
                 mock.patch("utils.track_checker.os.listdir",
                            side_effect=lambda d: sorted(listdir(d), reverse=backwards)), \
                 mock.patch("gui.workers.download_worker.has_title_tag", return_value=False):
                self.assertTrue(worker._download_single(item)[0])
            self.assertEqual(run.called, again, files)
            self.assertEqual(os.path.exists(mp3), not again)


if __name__ == "__main__":
    unittest.main()
