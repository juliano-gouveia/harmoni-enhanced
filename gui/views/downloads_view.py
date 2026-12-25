"""Downloads view showing the download queue and progress."""

import os
import sys

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTableWidgetItem,
    QHeaderView, QProgressBar, QMessageBox, QCheckBox, QComboBox, QLineEdit,
    QAbstractItemView, QApplication, QFrame, QMenu
)
from PySide6.QtCore import QCoreApplication, QPoint, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices

from downloader.rate_limit import rate_warning
from gui.notices import notify
from gui.resources.glyphs import glyph_icon
from gui.source_filter import SourceFilter
from gui.styles import COLORS
from gui.table_columns import ResizableColumns
from gui.widgets import (
    FILE_ROLE, CenteredWidgetDelegate, CountSpinBox, CoverLoader, HintTable, SongDelegate, StatusDelegate, WaveProgress, icon_button
)
from gui.workers.download_queue import DownloadQueue, DownloadStatus
from gui.workers.download_worker import MAX_PARALLEL_DOWNLOADS, DownloadWorker, parallel_downloads
from utils.system import show_in_folder

CANCEL_WAIT_MS = 6000
FILE_MANAGER = {"win32": "Show in Explorer", "darwin": "Show in Finder"}.get(sys.platform, "Show in Folder")

STATUS_COLORS = {
    DownloadStatus.COMPLETED: COLORS["success"],
    DownloadStatus.FAILED: COLORS["error"],
    DownloadStatus.DOWNLOADING: COLORS["accent_bright"],
}


ROW_HEIGHT = 60


class StatCard(QWidget):
    """A count with its name below it."""

    def __init__(self, value: str, label: str, color: str = None, parent=None):
        """Create the count.

        @param value: First value to show.
        @param label: Name of the count.
        @param color: Optional color of the value.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setMinimumWidth(74)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("statValue")
        if color:
            self.value_label.setStyleSheet(f"color: {color};")
        layout.addWidget(self.value_label)
        self.label = QLabel(label)
        self.label.setObjectName("statLabel")
        layout.addWidget(self.label)

    def set_value(self, value: str):
        """Show a new value.

        @param value: Text to show.
        """
        self.value_label.setText(value)


STATUS_FILTERS = {
    "All songs": None,
    "Failed only": DownloadStatus.FAILED,
    "Waiting": DownloadStatus.PENDING,
    "Downloading": DownloadStatus.DOWNLOADING,
    "Completed": DownloadStatus.COMPLETED,
    "Cancelled": DownloadStatus.CANCELLED,
}


class DownloadsView(QWidget):
    """View showing download queue and controls."""

    running_changed = Signal(bool)
    choose_video_requested = Signal(str)  # item_id

    def __init__(self, config: dict, queue: DownloadQueue, parent=None):
        super().__init__(parent)
        self.config = config
        self.queue = queue
        self.worker = None
        self._held = False
        self._first_cells = {}  # item id -> the row's first cell, which knows its current row
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 20)
        layout.setSpacing(16)

        header = QHBoxLayout()
        title = QLabel("Downloads")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        self.waiting_label = QLabel()
        self.waiting_label.setObjectName("accent")
        self.waiting_label.hide()
        header.addWidget(self.waiting_label, 0, Qt.AlignBottom)
        layout.addLayout(header)

        # Progress of the whole queue
        progress_frame = QFrame()
        progress_frame.setObjectName("card")
        progress_layout = QHBoxLayout(progress_frame)
        progress_layout.setContentsMargins(24, 16, 16, 16)
        progress_layout.setSpacing(20)
        self.progress_text = QLabel("0%")
        self.progress_text.setObjectName("title")
        self.progress_text.setMinimumWidth(76)
        progress_layout.addWidget(self.progress_text)
        self.overall_progress = WaveProgress()
        self.overall_progress.setRange(0, 100)
        self.overall_progress.setValue(0)
        self.overall_progress.setToolTip("How much of the queue is finished")
        progress_layout.addWidget(self.overall_progress, 1)
        progress_layout.addSpacing(8)
        self.pending_card = StatCard("0", "Waiting", COLORS["text"])
        self.completed_card = StatCard("0", "Completed", COLORS["success"])
        self.failed_card = StatCard("0", "Failed", COLORS["error"])
        for card in (self.pending_card, self.completed_card, self.failed_card):
            progress_layout.addWidget(card)
        layout.addWidget(progress_frame)

        # Actions
        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(8)
        self.start_btn = icon_button("Start Downloads", "play")
        self.start_btn.clicked.connect(self._start_downloads)
        controls_layout.addWidget(self.start_btn)

        self.pause_btn = icon_button("Pause", "pause", "secondary")
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.pause_btn.setEnabled(False)
        controls_layout.addWidget(self.pause_btn)

        self.cancel_btn = icon_button("Cancel", "close", "danger")
        self.cancel_btn.clicked.connect(self._cancel_downloads)
        self.cancel_btn.setEnabled(False)
        controls_layout.addWidget(self.cancel_btn)
        controls_layout.addStretch()

        self.retry_btn = icon_button("Retry Failed", "retry", "secondary")
        self.retry_btn.clicked.connect(self._retry_failed)
        controls_layout.addWidget(self.retry_btn)

        self.clear_done_btn = icon_button("Clear Done", "check", "secondary")
        self.clear_done_btn.clicked.connect(self._clear_completed)
        controls_layout.addWidget(self.clear_done_btn)

        self.clear_all_btn = icon_button("Clear All", "trash", "danger")
        self.clear_all_btn.clicked.connect(self._clear_all)
        controls_layout.addWidget(self.clear_all_btn)
        layout.addLayout(controls_layout)

        # Filters and download options
        options = QHBoxLayout()
        options.setSpacing(10)
        self.text_filter = QLineEdit()
        self.text_filter.setPlaceholderText("Search the queue")
        self.text_filter.addAction(glyph_icon("search", COLORS["text_muted"]), QLineEdit.LeadingPosition)
        self.text_filter.setToolTip("Search by artist, song or source")
        self.text_filter.setClearButtonEnabled(True)
        self.text_filter.textChanged.connect(self._apply_filters)
        options.addWidget(self.text_filter, 1)
        self.status_filter = QComboBox()
        for label, status in STATUS_FILTERS.items():
            self.status_filter.addItem(label, status)
        self.status_filter.currentIndexChanged.connect(self._apply_filters)
        options.addWidget(self.status_filter)
        self.source_filter = SourceFilter()
        self.source_filter.changed.connect(self._apply_filters)
        options.addWidget(self.source_filter)
        options.addSpacing(10)

        self.save_by_source_check = QCheckBox("Save in source folders")
        self.save_by_source_check.setChecked(bool(self.config.get("save_by_source_folder", False)))
        self.save_by_source_check.setToolTip(
            "When checked, tracks from different sources go in their own folders "
            "(for example music/Rap and music/Pop). Tracks with no source stay in the music folder."
        )
        self.save_by_source_check.toggled.connect(self._on_save_by_source_toggled)
        options.addWidget(self.save_by_source_check)
        options.addSpacing(10)

        options.addWidget(QLabel("Songs at once"))
        self.parallel_spin = CountSpinBox(MAX_PARALLEL_DOWNLOADS)
        self.parallel_spin.set_count(parallel_downloads(self.config))
        self.parallel_spin.setToolTip(
            "How many songs download at the same time. The arrows go past 100 to no limit (∞), "
            "and then only the memory limit in Settings holds songs back."
        )
        self.parallel_spin.valueChanged.connect(self._on_parallel_changed)
        self.parallel_spin.setFixedWidth(74)
        options.addWidget(self.parallel_spin)
        layout.addLayout(options)
        self.rate_label = QLabel()
        self.rate_label.setWordWrap(True)
        self.rate_label.hide()
        layout.addWidget(self.rate_label)

        # Queue. The artist column is hidden because the song column draws it under the title.
        self.table = HintTable("music", "Your queue is empty. Add a playlist from Home, Spotify or YouTube.")
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["Artist", "Song", "Source", "Status", "Details", ""])
        self.table.setColumnHidden(0, True)
        header_view = self.table.horizontalHeader()
        header_view.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header_view.setHighlightSections(False)
        # Fixed widths, since fitting them to their contents re-measures the rows on every update
        self.table.setObjectName("queueTable")
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        header_view.setSectionResizeMode(5, QHeaderView.Fixed)  # just the Choose Video button
        self.table.setColumnWidth(5, 132)
        self.columns = ResizableColumns(
            self.table, {1: 340, 2: 140, 3: 120, 4: 200}, 1, self.config.get("queue_column_widths")
        )
        self.columns.changed.connect(lambda widths: self._save_option("queue_column_widths", widths))

        self.covers = CoverLoader(self)
        self.covers.changed.connect(self.table.viewport().update)
        self.table.setItemDelegateForColumn(1, SongDelegate(self.covers, self.table))
        self.table.setItemDelegateForColumn(3, StatusDelegate(self.table))
        self.table.setItemDelegateForColumn(4, CenteredWidgetDelegate(6, self.table))
        self.table.setItemDelegateForColumn(5, CenteredWidgetDelegate(32, self.table))

        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalScrollBar().setSingleStep(20)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self.table, 1)

    def _connect_signals(self):
        self.queue.item_added.connect(self._on_item_added)
        self.queue.items_added.connect(self._on_items_added)
        self.queue.item_updated.connect(self._on_item_updated)
        self.queue.item_removed.connect(self._on_item_removed)
        self.queue.queue_updated.connect(self._update_stats)
        QCoreApplication.instance().aboutToQuit.connect(self._stop_for_quit)

    def _on_item_added(self, item):
        self._on_items_added([item])

    def _on_items_added(self, items: list):
        """Add table rows for a batch of queue items with repaints held until the end.

        @param items: QueueItems added in one add_tracks call.
        """
        first = self.table.rowCount()
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(first + len(items))
            # Every cell would announce each of its changes, and the whole table is painted afterwards anyway
            self.table.model().blockSignals(True)
            for row, item in enumerate(items, first):
                self._fill_row(row, item)
        finally:
            self.table.model().blockSignals(False)
            self.table.setUpdatesEnabled(True)
        self._update_sources()
        self._update_overall_progress()

    def _update_sources(self):
        """Count the songs of each source again."""
        self.source_filter.set_sources(item.playlist for item in self.queue.items)

    def _fill_row(self, row: int, item):
        """Show a queue item in an empty table row.

        @param row: Table row to fill.
        @param item: QueueItem to show.
        """
        artist_item = QTableWidgetItem(item.artist)
        artist_item.setData(Qt.UserRole, item.id)
        self.table.setItem(row, 0, artist_item)
        self._first_cells[item.id] = artist_item

        self.table.setItem(row, 1, QTableWidgetItem(item.track))
        self.table.setItem(row, 2, QTableWidgetItem(item.playlist or "—"))

        self.table.setItem(row, 3, QTableWidgetItem())
        self._set_status_cell(row, item)
        self._set_details_cell(row, item)
        if not self._matches_filters(item):
            self.table.setRowHidden(row, True)

    def _matches_filters(self, item) -> bool:
        """Return whether the chosen filters show an item.

        @param item: QueueItem to check.
        """
        if not self.source_filter.shows(item.playlist):
            return False
        status = self.status_filter.currentData()
        if status is not None and item.status != status:
            return False
        text = self.text_filter.text().strip().casefold()
        return not text or any(text in (v or "").casefold() for v in (item.artist, item.track, item.playlist))

    def _apply_filters(self, *_):
        """Show only the rows that match the chosen filters. Downloads are not affected."""
        items = {item.id: item for item in self.queue.items}
        self.table.setUpdatesEnabled(False)
        try:
            for row in range(self.table.rowCount()):
                item = items.get(self.table.item(row, 0).data(Qt.UserRole))
                hidden = item is None or not self._matches_filters(item)
                if hidden != self.table.isRowHidden(row):
                    self.table.setRowHidden(row, hidden)
        finally:
            self.table.setUpdatesEnabled(True)

    def _set_status_cell(self, row: int, item):
        """Show the item's status in its color.

        @param row: Table row of the item.
        @param item: QueueItem shown in that row.
        """
        status_item = self.table.item(row, 3)
        status_item.setText(item.status.value.title())
        status_item.setToolTip((item.error_message or "") if item.status == DownloadStatus.FAILED else "")
        status_item.setForeground(QColor(STATUS_COLORS.get(item.status, COLORS["text_secondary"])))
        if item.status == DownloadStatus.COMPLETED and item.file_path:
            self.table.item(row, 1).setData(FILE_ROLE, item.file_path)

    def _set_details_cell(self, row: int, item):
        """Show the failure reason and a Choose Video button for a failed item, or progress for a downloading one.

        @param row: Table row of the item.
        @param item: QueueItem shown in that row.
        """
        if item.status == DownloadStatus.FAILED:
            self.table.removeCellWidget(row, 4)
            reason = item.error_message or "Download failed with no error message."
            reason_item = QTableWidgetItem(reason)
            reason_item.setToolTip(reason)
            reason_item.setForeground(QColor(COLORS["text_secondary"]))
            self.table.setItem(row, 4, reason_item)
            choose_btn = QPushButton("Choose Video")
            choose_btn.setObjectName("tableBtn")
            choose_btn.setToolTip("Search YouTube and pick the video to download for this song.")
            choose_btn.clicked.connect(lambda: self.choose_video_requested.emit(item.id))
            self.table.setCellWidget(row, 5, choose_btn)
            return
        if self.table.cellWidget(row, 5) is not None:
            self.table.removeCellWidget(row, 5)
        progress = self.table.cellWidget(row, 4)
        if self.table.item(row, 4) is not None:
            self.table.setItem(row, 4, None)
        # A bar in every row makes a queue of thousands slow, and only running downloads have progress to show
        if item.status != DownloadStatus.DOWNLOADING:
            if progress is not None:
                self.table.removeCellWidget(row, 4)
            return
        if progress is None:
            progress = QProgressBar()
            progress.setMinimum(0)
            progress.setMaximum(100)
            progress.setTextVisible(False)
            progress.setFixedHeight(6)
            self.table.setCellWidget(row, 4, progress)
        progress.setValue(item.progress)

    def _on_item_updated(self, item):
        row = self._row_of(item.id)
        if row >= 0:
            self._set_status_cell(row, item)
            self._set_details_cell(row, item)
            hidden = not self._matches_filters(item)
            if hidden != self.table.isRowHidden(row):
                self.table.setRowHidden(row, hidden)

        self._update_overall_progress()

    def _on_track_progress(self, item_id: str, progress: int):
        """Move a downloading song's progress bar.

        @param item_id: Queue item being downloaded.
        @param progress: Percentage done.
        """
        item = self.queue.get_item(item_id)
        row = self._row_of(item_id)
        if row >= 0 and item and item.status == DownloadStatus.DOWNLOADING:
            item.progress = progress
            self._set_details_cell(row, item)

    def _row_of(self, item_id: str) -> int:
        """Return the table row showing an item, or -1.

        @param item_id: Queue item to look for.
        """
        cell = self._first_cells.get(item_id)
        return self.table.row(cell) if cell is not None else -1

    def _rebuild_table(self):
        """Fill the table again from the queue, which is much faster than removing many rows one by one."""
        self.table.setRowCount(0)
        self._first_cells.clear()
        self._on_items_added(self.queue.items)

    def _on_item_removed(self, item_id: str):
        row = self._row_of(item_id)
        if row >= 0:
            self.table.removeRow(row)
        self._first_cells.pop(item_id, None)
        self._update_sources()
        self._update_overall_progress()

    def _update_stats(self, pending: int):
        self.pending_card.set_value(f"{pending:,}")
        self.completed_card.set_value(f"{self.queue.completed_count:,}")
        self.failed_card.set_value(f"{self.queue.failed_count:,}")
        self._update_waiting_hint()
        self._update_rate_warning()

    def _on_held_changed(self, reason: str):
        """Say why fewer songs download at once than the user asked for.

        @param reason: What new downloads wait for, or an empty text when they don't.
        """
        self.waiting_label.setText(f"{reason}, so new songs wait." if reason else "")
        self._held = bool(reason)
        self._update_waiting_hint()

    def _update_waiting_hint(self):
        """Tell the user queued tracks wait for Start Downloads while nothing is running."""
        pending = self.queue.pending_count
        if pending and self.worker is None:
            noun = "track is" if pending == 1 else "tracks are"
            self.waiting_label.setText(f"{pending:,} {noun} waiting. Press Start Downloads to begin.")
            self.waiting_label.show()
        else:
            self.waiting_label.setVisible(self._held and self.worker is not None)

    def _update_overall_progress(self):
        total = self.table.rowCount()
        if total == 0:
            self.overall_progress.setValue(0)
            self.progress_text.setText("0%")
            return

        completed = self.queue.completed_count + self.queue.failed_count
        percent = int((completed / total) * 100)
        self.overall_progress.setValue(percent)
        self.progress_text.setText(f"{percent}%")

    def _on_worker_finished(self, worker):
        """Release a finished worker and re-enable Start once nothing is running.

        @param worker: The DownloadWorker whose finished signal fired.
        """
        worker.deleteLater()
        if self.worker is not worker:
            return
        self.worker = None
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.pause_btn.setText("Pause")
        self._update_waiting_hint()
        self.running_changed.emit(False)

    def use_config(self, config: dict):
        """Switch to newly saved settings, also for downloads that are already running.

        @param config: The saved app config.
        """
        self.config = config
        if self.worker is not None:
            self.worker.config = config
        self._update_rate_warning()

    def _on_queue_completed(self, success: int, failed: int):
        if self.worker is not None and self.worker.stop_reason:
            notify(f"Downloads stopped. {self.worker.stop_reason}", "warning")
        elif failed > 0:
            notify(
                f"Downloaded {success} tracks. {failed} failed, see Details for why.",
                "warning", "Retry Failed", self._retry_failed,
            )
        elif success > 0:
            notify(f"Downloaded {success} tracks.", "success")

    def showEvent(self, event):
        """Match the download options to the config, which Settings can reset while this page is hidden.

        @param event: The Qt show event.
        """
        self.save_by_source_check.blockSignals(True)
        self.save_by_source_check.setChecked(bool(self.config.get("save_by_source_folder", False)))
        self.save_by_source_check.blockSignals(False)
        self.parallel_spin.blockSignals(True)
        self.parallel_spin.set_count(parallel_downloads(self.config))
        self.parallel_spin.blockSignals(False)
        self._update_rate_warning()
        super().showEvent(event)

    def _on_save_by_source_toggled(self, checked: bool):
        """Remember whether downloads should land in a folder named after each source.

        @param checked: Checkbox state.
        """
        self._save_option("save_by_source_folder", bool(checked))

    def _on_parallel_changed(self, *_):
        """Remember how many songs to download at once. A running download picks it up straight away."""
        self._save_option("parallel_downloads", self.parallel_spin.count())
        self._update_rate_warning()

    def _update_rate_warning(self):
        """Warn when this many songs at once is more than YouTube puts up with."""
        warning = rate_warning(parallel_downloads(self.config), self.queue.pending_count, self.config)
        if warning:
            severe, text = warning
            self.rate_label.setText(text)
            self.rate_label.setStyleSheet(f"color: {COLORS['error' if severe else 'warning']};")
        self.rate_label.setVisible(warning is not None)

    def _save_option(self, key: str, value):
        """Set a config value and write the config to disk.

        @param key: Config key.
        @param value: New value.
        """
        self.config[key] = value
        try:
            from config import save_config
            save_config(self.config)
        except Exception:
            pass

    def _start_downloads(self):
        if self.worker is not None:
            return

        if not self.queue.has_pending():
            notify("Nothing to download yet. Add tracks from Spotify or YouTube first.")
            return

        worker = DownloadWorker(self.queue, self.config, parent=self)
        worker.all_completed.connect(self._on_queue_completed)
        worker.track_progress.connect(self._on_track_progress)
        worker.held_changed.connect(self._on_held_changed)
        worker.finished.connect(lambda: self._on_worker_finished(worker))
        self.worker = worker
        self._held = False
        worker.start()
        self._update_waiting_hint()
        self.running_changed.emit(True)

        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)

    def _on_context_menu(self, position: QPoint):
        """Open the menu of the song under the mouse.

        @param position: Where the user right-clicked, inside the table.
        """
        row = self.table.rowAt(position.y())
        if row < 0:
            return
        self.table.selectRow(row)
        item = self.queue.get_item(self.table.item(row, 0).data(Qt.UserRole))
        if item is not None:
            menu = self._song_menu(item)
            menu.exec(self.table.viewport().mapToGlobal(position))
            menu.deleteLater()

    def _song_menu(self, item) -> QMenu:
        """Return the right-click menu for a song.

        @param item: QueueItem the menu is for.
        """
        menu = QMenu(self)

        def add(text: str, icon: str, action):
            menu.addAction(glyph_icon(icon, COLORS["text_secondary"]), text, action)

        if item.status == DownloadStatus.COMPLETED:
            add("Play", "play", lambda: self._with_file(item, self._play))
            add(FILE_MANAGER, "folder", lambda: self._with_file(item, show_in_folder))
        if item.status in (DownloadStatus.FAILED, DownloadStatus.CANCELLED):
            add("Retry", "retry", lambda: self._retry_song(item.id))
        if item.status == DownloadStatus.FAILED:
            add("Choose Video", "video", lambda: self.choose_video_requested.emit(item.id))
        add("Copy Artist and Title", "file",
            lambda: QApplication.clipboard().setText(f"{item.artist} - {item.track}"))
        if item.status != DownloadStatus.DOWNLOADING:
            menu.addSeparator()
            add("Remove from Queue", "trash", lambda: self._remove_song(item.id))
        return menu

    @staticmethod
    def _play(path: str):
        """Open a song in the default music player.

        @param path: The audio file.
        """
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path)))

    @staticmethod
    def _with_file(item, action):
        """Do something with a finished song's file, or say that it is gone.

        @param item: QueueItem of the song.
        @param action: Called with the path of the file.
        """
        if not item.file_path or not os.path.isfile(item.file_path):
            notify(f"The file of {item.artist} - {item.track} was moved or deleted.", "warning")
            return
        try:
            action(item.file_path)
        except OSError as e:
            notify(f"Could not open the file: {e}", "warning")

    def _retry_song(self, item_id: str):
        """Queue one failed song again. Starts right away unless other songs wait for Start Downloads.

        @param item_id: Failed queue item.
        """
        if self.queue.retry_item(item_id) and self.worker is None and self.queue.pending_count == 1:
            self._start_downloads()

    def _remove_song(self, item_id: str):
        """Take a song out of the queue, unless it started downloading while the menu was open. Its file stays.

        @param item_id: Queue item to remove.
        """
        item = self.queue.get_item(item_id)
        if item is not None and item.status != DownloadStatus.DOWNLOADING:
            self.queue.remove_item(item_id)

    def use_video(self, item_id: str, video_id: str):
        """Download a failed song from the video the user picked.

        Starts right away, unless other songs are waiting for the user to press Start Downloads.

        @param item_id: Failed queue item.
        @param video_id: YouTube video id.
        """
        item = self.queue.use_video(item_id, video_id)
        if item is None:
            return
        if self.worker is None and self.queue.pending_count == 1:
            self._start_downloads()
        notify(f"Using your video for {item.artist} - {item.track}.", "success")

    def _stop_for_quit(self):
        """Stop running downloads when the app closes, so they don't keep it alive in the background.

        Songs cut off this way go back to pending, ready for the next start.
        """
        if self.worker is None:
            return
        interrupted = [i for i in self.queue.items if i.status == DownloadStatus.DOWNLOADING]
        self.worker.cancel()
        self.worker.wait(CANCEL_WAIT_MS)
        for item in interrupted:
            if item.status == DownloadStatus.CANCELLED:
                item.status = DownloadStatus.PENDING
                item.error_message = None

    def _toggle_pause(self):
        if not self.worker:
            return

        if self.worker.is_paused:
            self.worker.resume()
            self.pause_btn.setText("Pause")
        else:
            self.worker.pause()
            self.pause_btn.setText("Resume")

    def _cancel_downloads(self):
        reply = QMessageBox.question(
            self,
            "Cancel Downloads",
            "Are you sure you want to cancel all downloads?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes and self.worker:
            self.worker.cancel()
            self.pause_btn.setEnabled(False)
            self.cancel_btn.setEnabled(False)

    def _retry_failed(self):
        self.queue.retry_failed()
        self._update_stats(self.queue.pending_count)

    def _clear_completed(self):
        self.queue.clear_completed()
        self._rebuild_table()
        self._update_stats(self.queue.pending_count)
        self._update_overall_progress()

    def _clear_all(self):
        if self.table.rowCount() == 0:
            return

        reply = QMessageBox.question(
            self,
            "Clear Queue",
            "This will remove all items from the queue.\n\nAre you sure?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            # Cancel any running downloads first
            if self.worker and self.worker.isRunning():
                self.worker.cancel()
                self.worker.wait(CANCEL_WAIT_MS)

            self.queue.clear_all()
            self._rebuild_table()
            self._update_stats(0)
            self._update_overall_progress()
            if self.worker is None:
                self.start_btn.setEnabled(True)
                self.pause_btn.setEnabled(False)
                self.cancel_btn.setEnabled(False)
