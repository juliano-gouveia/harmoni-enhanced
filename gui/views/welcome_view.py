"""Welcome view with quick start guide and Exportify import."""

import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QSizePolicy,
    QMessageBox, QScrollArea
)
from PySide6.QtCore import Qt, Signal

from gui.notices import QUEUED_HINT, notify
from gui.resources.glyphs import glyph_pixmap
from gui.styles import COLORS
from gui.widgets import icon_button
from gui.workers.download_queue import DownloadQueue
from utils.loaders import parse_exportify_csv_for_queue


class DropZone(QFrame):
    """Drop zone widget for Exportify CSV files."""

    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(210)
        self.setCursor(Qt.PointingHandCursor)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(6)
        layout.setContentsMargins(40, 28, 40, 28)

        icon = QLabel()
        icon.setPixmap(glyph_pixmap("file", COLORS["accent_bright"], 48))
        icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon)
        layout.addSpacing(8)

        title = QLabel("Drop your playlist files here")
        title.setObjectName("section")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        hint = QLabel("CSV files from Exportify. You can also click to choose them.")
        hint.setObjectName("subtitle")
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith('.csv'):
                    event.acceptProposedAction()
                    self.setObjectName("dropZoneActive")
                    self.style().unpolish(self)
                    self.style().polish(self)
                    return
        event.ignore()

    def dragLeaveEvent(self, event):
        self.setObjectName("dropZone")
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event):
        self.setObjectName("dropZone")
        self.style().unpolish(self)
        self.style().polish(self)

        files = []
        for url in event.mimeData().urls():
            file_path = url.toLocalFile()
            if file_path.lower().endswith('.csv'):
                files.append(file_path)

        if files:
            self.files_dropped.emit(files)
            event.acceptProposedAction()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            from PySide6.QtWidgets import QFileDialog
            files, _ = QFileDialog.getOpenFileNames(
                self,
                "Select Exportify CSV Files",
                "",
                "CSV Files (*.csv)"
            )
            if files:
                self.files_dropped.emit(files)


class StepCard(QWidget):
    """One numbered step of the guide."""

    def __init__(self, number: int, title: str, description: str, parent=None):
        """Create the step.

        @param number: Position in the guide.
        @param title: What to do.
        @param description: How to do it.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        number_label = QLabel(str(number))
        number_label.setFixedSize(30, 30)
        number_label.setAlignment(Qt.AlignCenter)
        number_label.setStyleSheet(
            f"background-color: {COLORS['accent_muted']}; color: {COLORS['accent_bright']};"
            " font-size: 14px; font-weight: 700; border-radius: 15px;"
        )
        layout.addWidget(number_label)
        layout.addSpacing(6)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-weight: 600;")
        title_label.setWordWrap(True)
        layout.addWidget(title_label)
        desc_label = QLabel(description)
        desc_label.setObjectName("muted")
        desc_label.setWordWrap(True)
        layout.addWidget(desc_label)
        layout.addStretch()


class FeatureCard(QFrame):
    """A clickable card that opens another page."""

    clicked = Signal()

    def __init__(self, icon: str, title: str, description: str, parent=None):
        """Create the card.

        @param icon: Icon name from gui.resources.glyphs.
        @param title: Name of the page.
        @param description: What the page is for.
        @param parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setObjectName("cardLink")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(16)
        icon_label = QLabel()
        icon_label.setPixmap(glyph_pixmap(icon, COLORS["accent_bright"], 28))
        layout.addWidget(icon_label, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 15px; font-weight: 600;")
        text.addWidget(title_label)
        desc_label = QLabel(description)
        desc_label.setObjectName("muted")
        desc_label.setWordWrap(True)
        text.addWidget(desc_label)
        text.addStretch()
        layout.addLayout(text, 1)

    def mousePressEvent(self, event):
        """Open the page.

        @param event: The Qt mouse event.
        """
        if event.button() == Qt.LeftButton:
            self.clicked.emit()


class WelcomeView(QWidget):
    """Welcome screen with quick start instructions and Exportify import."""

    navigate_to = Signal(str)

    def __init__(self, config: dict, download_queue: DownloadQueue = None, parent=None):
        super().__init__(parent)
        self.config = config
        self.download_queue = download_queue
        self._setup_ui()

    def _setup_ui(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        scroll_widget = QWidget()
        layout = QVBoxLayout(scroll_widget)
        layout.setContentsMargins(32, 24, 32, 28)
        layout.setSpacing(16)

        title = QLabel("Welcome to HARMONI Enhanced")
        title.setObjectName("title")
        layout.addWidget(title)
        subtitle = QLabel("Turn your Spotify playlists into music files, with covers and song details included.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)
        layout.addSpacing(4)

        self.drop_zone = DropZone()
        self.drop_zone.files_dropped.connect(self._handle_dropped_files)
        layout.addWidget(self.drop_zone)

        # Guide to getting the files
        guide = QFrame()
        guide.setObjectName("card")
        guide_layout = QVBoxLayout(guide)
        guide_layout.setContentsMargins(24, 16, 16, 20)
        guide_layout.setSpacing(12)
        guide_header = QHBoxLayout()
        guide_title = QLabel("How to get your playlist files")
        guide_title.setObjectName("section")
        guide_header.addWidget(guide_title)
        guide_header.addStretch()
        self.toggle_help_btn = QPushButton("Hide Guide")
        self.toggle_help_btn.setObjectName("ghost")
        self.toggle_help_btn.clicked.connect(self._toggle_help)
        guide_header.addWidget(self.toggle_help_btn)
        exportify_btn = icon_button("Open Exportify", "external", "secondary")
        exportify_btn.clicked.connect(self._open_exportify)
        guide_header.addWidget(exportify_btn)
        guide_layout.addLayout(guide_header)

        self.help_container = QWidget()
        steps = QHBoxLayout(self.help_container)
        steps.setContentsMargins(0, 0, 8, 0)
        steps.setSpacing(24)
        for number, (step, how) in enumerate((
            ("Open Exportify", "A free website that saves Spotify playlists as files."),
            ("Log in with Spotify", "It then shows all of your playlists."),
            ("Export a playlist", "Press Export next to each one you want."),
            ("Drop the files above", "Then press Start Downloads."),
        ), 1):
            steps.addWidget(StepCard(number, step, how), 1)
        guide_layout.addWidget(self.help_container)
        layout.addWidget(guide)

        # Other ways to add music
        layout.addSpacing(4)
        other_label = QLabel("Other ways to add music")
        other_label.setObjectName("section")
        layout.addWidget(other_label)
        cards = QHBoxLayout()
        cards.setSpacing(16)
        for icon, name, text, page in (
            ("music", "Spotify", "Paste a playlist link, or connect your account to browse your playlists.", "spotify"),
            ("video", "YouTube", "Search for a song or paste a video link.", "youtube"),
        ):
            card = FeatureCard(icon, name, text)
            card.clicked.connect(lambda page=page: self.navigate_to.emit(page))
            cards.addWidget(card)
        layout.addLayout(cards)
        layout.addStretch()

        scroll.setWidget(scroll_widget)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

    def _toggle_help(self):
        visible = self.help_container.isVisible()
        self.help_container.setVisible(not visible)
        self.toggle_help_btn.setText("Show Guide" if visible else "Hide Guide")

    def _open_exportify(self):
        """Open Exportify website in browser."""
        import webbrowser
        webbrowser.open("https://exportify.net")

    def _handle_dropped_files(self, files: list):
        if not self.download_queue:
            QMessageBox.warning(self, "Error", "Download queue not available")
            return

        total_tracks = []

        for file_path in files:
            try:
                tracks = self._parse_exportify_csv(file_path)
                if tracks:
                    total_tracks.extend(tracks)
            except Exception as e:
                notify(f"Couldn't read {os.path.basename(file_path)}: {e}", "warning")

        if not total_tracks:
            notify("No tracks found in those files. Use a CSV exported from Exportify.", "warning")
            return

        self._add_tracks_to_queue(total_tracks)
        notify(f"Added {len(total_tracks)} tracks to the download queue. {QUEUED_HINT}", "success")
        self.navigate_to.emit("downloads")

    def _parse_exportify_csv(self, file_path: str) -> list:
        return parse_exportify_csv_for_queue(file_path)

    def _add_tracks_to_queue(self, tracks: list):
        if not self.download_queue:
            return

        self.download_queue.add_tracks(tracks)
