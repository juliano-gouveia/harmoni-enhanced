"""Keeps the download queue on disk, so closing the app doesn't lose it."""

from typing import List, Optional

from PySide6.QtCore import QCoreApplication, QObject, QTimer

from gui.workers.download_queue import DownloadQueue, DownloadStatus, QueueItem
from utils.jsonio import load_json, write_json_atomic
from utils.logger import log_warning

SAVE_DELAY_MS = 5000


def _to_dict(item: QueueItem) -> dict:
    """Return a queue item as JSON-ready data.

    @param item: Queue item to store.
    """
    return {**vars(item), "status": item.status.value}


def _from_dict(data: dict) -> Optional[QueueItem]:
    """Return the queue item stored in data, or None when it is unusable.

    A song that was downloading when the app closed goes back to pending.

    @param data: One entry of the saved queue.
    """
    try:
        item = QueueItem(**{**data, "status": DownloadStatus(data["status"])})
    except (KeyError, TypeError, ValueError):
        return None
    if not (item.id and isinstance(item.artist, str) and isinstance(item.track, str)
            and isinstance(item.track_data, dict) and isinstance(item.progress, int)):
        return None
    if item.status == DownloadStatus.DOWNLOADING:
        item.status = DownloadStatus.PENDING
        item.progress = 0
    return item


class QueueStorage(QObject):
    """Restores a saved queue, then saves it again within SAVE_DELAY_MS of a change and when the app quits."""

    def __init__(self, queue: DownloadQueue, path: str, parent=None):
        """Load the saved queue into queue and start watching it for changes.

        @param queue: Queue to restore and keep saved.
        @param path: JSON file holding the saved queue.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.queue = queue
        self.path = path
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SAVE_DELAY_MS)
        self._timer.timeout.connect(self.save)

        items = self._load()
        if items:
            queue.restore_items(items)
        queue.queue_updated.connect(self._schedule_save)
        QCoreApplication.instance().aboutToQuit.connect(self.save)

    def _load(self) -> List[QueueItem]:
        """Return the saved items, leaving out any that can't be read."""
        saved = load_json(self.path, [])
        if not isinstance(saved, list):
            return []
        return [item for item in map(_from_dict, saved) if item]

    def _schedule_save(self, *_):
        """Save soon, grouping the changes that arrive meanwhile into one write."""
        if not self._timer.isActive():
            self._timer.start()

    def save(self):
        """Write the queue to disk now."""
        self._timer.stop()
        try:
            write_json_atomic(self.path, [_to_dict(item) for item in self.queue.items], indent=None)
        except (OSError, TypeError, ValueError) as e:
            log_warning(f"Couldn't save the download queue: {e}")
