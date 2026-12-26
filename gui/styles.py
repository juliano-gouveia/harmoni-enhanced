"""QSS stylesheet and the color themes of the HARMONI GUI."""

import os

_ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "icons").replace("\\", "/")
CHECK_ICON = f"{_ICONS}/check.png"
CHEVRON_ICON = f"{_ICONS}/chevron_down.png"

# The blues come from the app icon, on dark surfaces that get lighter the closer they are.
_HARMONI = {
    "background": "#12161f",
    "background_light": "#262d3b",
    "background_dark": "#0a0d13",
    "background_card": "#1a1f2a",
    "sidebar": "#0a0d13",
    "text": "#eef1f6",
    "text_secondary": "#a3adbd",
    "text_muted": "#8590a3",
    "text_disabled": "#535d6f",
    "accent": "#1f75e5",
    "accent_hover": "#3587f2",
    "accent_pressed": "#1862c4",
    "accent_bright": "#59bdff",
    "accent_muted": "rgba(53, 135, 242, 0.16)",
    "success": "#43cf96",
    "success_muted": "rgba(67, 207, 150, 0.12)",
    "error": "#ff6f74",
    "error_pressed": "#d2494f",
    "error_muted": "rgba(255, 111, 116, 0.12)",
    "warning": "#ffb454",
    "warning_muted": "rgba(255, 180, 84, 0.10)",
    "border": "#2a3140",
    "border_light": "#3b4457",
    "input_bg": "#1a1f2a",
    "track": "#2a3140",
    "on_accent": "#ffffff",  # text and icons on the accent color
    "menu_hover": "#1f75e5",
    "sidebar_hover": "#12161f",
    "sidebar_gap": 0,  # pixels around the sidebar, which make it a panel of its own
    "button_radius": "9px",
    "small_button_radius": "8px",
    "input_radius": "9px",
    "panel_radius": "14px",
}

# Black window, dark gray panels, one green for what matters and round buttons, as in the Spotify app
_SPOTIFY = {
    "background": "#121212",
    "background_light": "#2a2a2a",
    "background_dark": "#000000",
    "background_card": "#1f1f1f",
    "sidebar": "#121212",
    "text": "#ffffff",
    "text_secondary": "#b3b3b3",
    "text_muted": "#a0a0a0",
    "text_disabled": "#6a6a6a",
    "accent": "#1ed760",
    "accent_hover": "#3be477",
    "accent_pressed": "#169c46",
    "accent_bright": "#1ed760",
    "accent_muted": "rgba(30, 215, 96, 0.14)",
    "success": "#1ed760",
    "success_muted": "rgba(30, 215, 96, 0.12)",
    "error": "#ff6b78",
    "error_pressed": "#c92f42",
    "error_muted": "rgba(255, 107, 120, 0.12)",
    "warning": "#ffa42b",
    "warning_muted": "rgba(255, 164, 43, 0.10)",
    "border": "#2a2a2a",
    "border_light": "#4d4d4d",
    "input_bg": "#1f1f1f",
    "track": "#4d4d4d",
    "on_accent": "#000000",
    "menu_hover": "#3e3e3e",
    "sidebar_hover": "#1a1a1a",
    "sidebar_gap": 8,
    "button_radius": "16px",
    "small_button_radius": "15px",
    "input_radius": "18px",
    "panel_radius": "8px",
}

THEMES = {"harmoni": _HARMONI, "spotify": _SPOTIFY}
DEFAULT_THEME = "harmoni"
COLORS = dict(THEMES[DEFAULT_THEME])  # the colors in use, which apply_theme fills before any window is made


def get_stylesheet() -> str:
    """Return the application stylesheet in the colors in use."""
    return f"""
/* ===================== GLOBAL ===================== */
QMainWindow, QDialog {{
    background-color: {COLORS["background_dark"]};
}}

QWidget {{
    color: {COLORS["text"]};
    font-family: 'Segoe UI Variable Text', 'Segoe UI', 'SF Pro Text', 'Helvetica Neue', 'Noto Sans', Arial;
    font-size: 14px;
}}

/* The page sits on the window as one lighter, rounded sheet */
QFrame#page {{
    background-color: {COLORS["background"]};
    border-radius: {COLORS["panel_radius"]};
}}

/* ===================== SIDEBAR ===================== */
QFrame#sidebarPanel {{
    background-color: {COLORS["sidebar"]};
    border-radius: {COLORS["panel_radius"]};
}}

QListWidget#sidebar {{
    background-color: transparent;
    border: none;
    padding: 6px 0;
    outline: none;
}}

QListWidget#sidebar::item {{
    padding: 0 14px;
    margin: 2px 10px;
    border-radius: 10px;
    color: {COLORS["text_secondary"]};
    font-weight: 600;
}}

QListWidget#sidebar::item:hover {{
    background-color: {COLORS["sidebar_hover"]};
    color: {COLORS["text"]};
}}

QListWidget#sidebar::item:selected {{
    background-color: {COLORS["background_card"]};
    color: {COLORS["text"]};
}}

/* ===================== LISTS ===================== */
QListWidget {{
    background-color: {COLORS["background_card"]};
    border: none;
    border-radius: 12px;
    padding: 6px;
    outline: none;
}}

QListWidget::item {{
    padding: 10px 12px;
    border-radius: 8px;
}}

QListWidget::item:hover {{
    background-color: {COLORS["background_light"]};
}}

QListWidget::item:selected {{
    background-color: {COLORS["accent_muted"]};
    color: {COLORS["text"]};
}}

/* ===================== MENUS ===================== */
QMenu {{
    background-color: {COLORS["background_light"]};
    border: 1px solid {COLORS["border_light"]};
    padding: 6px;
}}

QMenu::item {{
    padding: 8px 24px 8px 14px;
    border-radius: 6px;
}}

QMenu::item:selected {{
    background-color: {COLORS["menu_hover"]};
    color: white;
}}

QMenu::item:disabled {{
    color: {COLORS["text_disabled"]};
}}

/* ===================== BUTTONS ===================== */
QPushButton {{
    background-color: {COLORS["accent"]};
    color: {COLORS["on_accent"]};
    border: 1px solid transparent;
    padding: 8px 16px;
    border-radius: {COLORS["button_radius"]};
    font-weight: 600;
    font-size: 13px;
    min-width: 70px;
}}

QPushButton:hover {{
    background-color: {COLORS["accent_hover"]};
}}

QPushButton:pressed {{
    background-color: {COLORS["accent_pressed"]};
}}

QPushButton:focus {{
    border-color: {COLORS["accent_bright"]};
}}

QPushButton:disabled {{
    background-color: {COLORS["background_card"]};
    color: {COLORS["text_disabled"]};
}}

QPushButton#secondary {{
    background-color: {COLORS["background_light"]};
    color: {COLORS["text"]};
}}

QPushButton#secondary:hover {{
    background-color: {COLORS["border_light"]};
}}

QPushButton#secondary:pressed {{
    background-color: {COLORS["border"]};
}}

QPushButton#secondary:disabled {{
    background-color: {COLORS["background_card"]};
    color: {COLORS["text_disabled"]};
}}

QPushButton#tableBtn {{
    background-color: {COLORS["accent_muted"]};
    color: {COLORS["accent_bright"]};
    padding: 0 10px;
    font-size: 12px;
    border-radius: {COLORS["small_button_radius"]};
}}

QPushButton#tableBtn:hover {{
    background-color: {COLORS["accent"]};
    color: {COLORS["on_accent"]};
}}

QMessageBox QPushButton {{
    background-color: {COLORS["background_light"]};
    color: {COLORS["text"]};
}}

QMessageBox QPushButton:hover {{
    background-color: {COLORS["border_light"]};
}}

QMessageBox QPushButton:default {{
    background-color: {COLORS["accent"]};
    color: {COLORS["on_accent"]};
}}

QPushButton#danger {{
    background-color: {COLORS["error_muted"]};
    color: {COLORS["error"]};
}}

QPushButton#danger:hover {{
    background-color: {COLORS["error_pressed"]};
    color: white;
}}

QPushButton#danger:disabled {{
    background-color: {COLORS["background_card"]};
    color: {COLORS["text_disabled"]};
}}

QPushButton#success {{
    background-color: {COLORS["success"]};
    color: {COLORS["background_dark"]};
}}

QPushButton#ghost {{
    background-color: transparent;
    color: {COLORS["text_secondary"]};
    padding: 8px 12px;
    min-width: 40px;
}}

QPushButton#ghost:hover {{
    background-color: {COLORS["background_light"]};
    color: {COLORS["text"]};
}}

/* ===================== INPUT FIELDS ===================== */
QLineEdit, QTextEdit, QComboBox, QSpinBox {{
    background-color: {COLORS["input_bg"]};
    border: 1px solid {COLORS["border"]};
    border-radius: {COLORS["input_radius"]};
    padding: 8px 12px;
    color: {COLORS["text"]};
    selection-background-color: {COLORS["accent"]};
    selection-color: {COLORS["on_accent"]};
    min-height: 20px;
}}

QLineEdit:hover, QTextEdit:hover, QComboBox:hover, QSpinBox:hover {{
    border-color: {COLORS["border_light"]};
}}

QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border-color: {COLORS["accent_hover"]};
}}

QLineEdit:disabled, QLineEdit:read-only {{
    background-color: {COLORS["background_dark"]};
    color: {COLORS["text_secondary"]};
}}

QComboBox {{
    min-width: 120px;
}}

QComboBox::drop-down {{
    border: none;
    width: 30px;
}}

QComboBox::down-arrow {{
    image: url("{_ICONS}/chevron_down.png");
    width: 12px;
    height: 12px;
}}

QComboBox QAbstractItemView {{
    background-color: {COLORS["background_light"]};
    border: 1px solid {COLORS["border_light"]};
    selection-background-color: {COLORS["menu_hover"]};
    selection-color: white;
    outline: none;
    padding: 4px;
}}

QComboBox QAbstractItemView::item {{
    padding: 8px 10px;
    min-height: 20px;
    border-radius: 6px;
}}

QSpinBox {{
    padding-right: 26px;
}}

QSpinBox::up-button, QSpinBox::down-button {{
    border: none;
    width: 24px;
}}

QSpinBox::up-button {{
    subcontrol-position: top right;
    margin-top: 4px;
}}

QSpinBox::down-button {{
    subcontrol-position: bottom right;
    margin-bottom: 4px;
}}

QSpinBox::up-arrow {{
    image: url("{_ICONS}/chevron_up.png");
    width: 10px;
    height: 10px;
}}

QSpinBox::down-arrow {{
    image: url("{_ICONS}/chevron_down.png");
    width: 10px;
    height: 10px;
}}

/* ===================== TABLES ===================== */
QTableWidget {{
    background-color: transparent;
    border: none;
    outline: none;
    selection-background-color: {COLORS["accent_muted"]};
    selection-color: {COLORS["text"]};
}}

QTableWidget::item {{
    padding: 0 8px;
    border: none;
    border-bottom: 1px solid {COLORS["background_card"]};
}}

QTableWidget::item:selected {{
    background-color: {COLORS["accent_muted"]};
    color: {COLORS["text"]};
}}

QHeaderView, QTableCornerButton::section {{
    background-color: transparent;
    border: none;
}}

QHeaderView::section {{
    background-color: {COLORS["background"]};
    color: {COLORS["text_muted"]};
    padding: 8px 11px;
    border: none;
    border-bottom: 1px solid {COLORS["border"]};
    font-weight: 600;
    font-size: 12px;
}}

/* Lines between the columns show where to drag */
QTableWidget#queueTable QHeaderView::section {{
    border-right: 1px solid {COLORS["border"]};
}}

QPushButton#dropdown {{
    background-color: {COLORS["input_bg"]};
    border: 1px solid {COLORS["border"]};
    border-radius: {COLORS["input_radius"]};
    color: {COLORS["text"]};
    font-weight: normal;
    padding: 8px 34px 8px 12px;
    min-height: 20px;
    text-align: left;
}}

QPushButton#dropdown:hover {{
    border-color: {COLORS["border_light"]};
}}

QPushButton#dropdown:disabled {{
    color: {COLORS["text_disabled"]};
}}

QFrame#dropdownPopup {{
    background-color: {COLORS["background_light"]};
    border: 1px solid {COLORS["border_light"]};
}}

/* ===================== SCROLL BARS ===================== */
QScrollBar:vertical {{
    background-color: transparent;
    width: 10px;
    margin: 4px 2px;
}}

QScrollBar:horizontal {{
    background-color: transparent;
    height: 10px;
    margin: 2px 4px;
}}

QScrollBar::handle {{
    background-color: {COLORS["border"]};
    border-radius: 3px;
}}

QScrollBar::handle:vertical {{
    min-height: 40px;
}}

QScrollBar::handle:horizontal {{
    min-width: 40px;
}}

QScrollBar::handle:hover {{
    background-color: {COLORS["text_disabled"]};
}}

QScrollBar::add-line, QScrollBar::sub-line {{
    width: 0;
    height: 0;
}}

QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}

/* ===================== PROGRESS BAR ===================== */
QProgressBar {{
    background-color: {COLORS["track"]};
    border: none;
    border-radius: 3px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {COLORS["accent_bright"]};
    border-radius: 3px;
}}

/* ===================== LABELS ===================== */
QLabel {{
    background-color: transparent;
}}

QLabel#title {{
    font-family: 'Segoe UI Variable Display', 'Segoe UI', 'SF Pro Display', 'Helvetica Neue', 'Noto Sans', Arial;
    font-size: 30px;
    font-weight: 700;
}}

QLabel#subtitle {{
    color: {COLORS["text_secondary"]};
}}

QLabel#section {{
    font-size: 17px;
    font-weight: 600;
}}

QLabel#sectionSmall {{
    font-size: 12px;
    font-weight: 600;
    color: {COLORS["text_muted"]};
}}

QLabel#accent {{
    color: {COLORS["accent_bright"]};
}}

QLabel#muted {{
    color: {COLORS["text_muted"]};
    font-size: 13px;
}}

QLabel#statValue {{
    font-family: 'Segoe UI Variable Display', 'Segoe UI', 'SF Pro Display', 'Helvetica Neue', 'Noto Sans', Arial;
    font-size: 24px;
    font-weight: 700;
}}

QLabel#statLabel {{
    font-size: 12px;
    color: {COLORS["text_muted"]};
}}

/* ===================== GROUP BOX ===================== */
QGroupBox {{
    background-color: {COLORS["background_card"]};
    border: none;
    border-radius: {COLORS["panel_radius"]};
    padding: 50px 20px 18px 20px;
    font-size: 17px;
    font-weight: 600;
}}

QGroupBox::title {{
    subcontrol-origin: border;
    subcontrol-position: top left;
    left: 24px;
    top: 18px;
    color: {COLORS["text"]};
}}

QGroupBox QLineEdit, QGroupBox QTextEdit, QGroupBox QComboBox, QGroupBox QSpinBox {{
    background-color: {COLORS["background"]};
}}

/* ===================== CHECK BOX ===================== */
QCheckBox {{
    spacing: 10px;
}}

QCheckBox::indicator, QTableWidget::indicator, QListWidget::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid {COLORS["border_light"]};
    background-color: {COLORS["background"]};
}}

QCheckBox::indicator:checked, QTableWidget::indicator:checked, QListWidget::indicator:checked {{
    background-color: {COLORS["accent"]};
    border-color: {COLORS["accent"]};
    image: url("{CHECK_ICON}");
}}

QCheckBox::indicator:hover {{
    border-color: {COLORS["accent_bright"]};
}}

/* ===================== STATUS BAR ===================== */
QStatusBar {{
    background-color: transparent;
    padding: 0 8px;
}}

QStatusBar QLabel {{
    color: {COLORS["text_muted"]};
    font-size: 12px;
}}

QStatusBar::item {{
    border: none;
}}

/* ===================== TOOLTIPS ===================== */
QToolTip {{
    background-color: {COLORS["background_light"]};
    color: {COLORS["text"]};
    border: 1px solid {COLORS["border_light"]};
    padding: 6px 10px;
    font-size: 12px;
}}

/* ===================== CARDS ===================== */
QFrame#card {{
    background-color: {COLORS["background_card"]};
    border: none;
    border-radius: {COLORS["panel_radius"]};
}}

QFrame#cardLink {{
    background-color: {COLORS["background_card"]};
    border: 1px solid transparent;
    border-radius: {COLORS["panel_radius"]};
}}

QFrame#cardLink:hover {{
    background-color: {COLORS["background_light"]};
}}

QFrame#cardWarning {{
    background-color: {COLORS["warning_muted"]};
    border: none;
    border-radius: {COLORS["panel_radius"]};
}}

/* ===================== DROP ZONE ===================== */
QFrame#dropZone, QFrame#dropZoneActive {{
    background-color: {COLORS["background_card"]};
    border: 2px dashed {COLORS["border_light"]};
    border-radius: 16px;
}}

QFrame#dropZone:hover, QFrame#dropZoneActive {{
    border-color: {COLORS["accent_bright"]};
    background-color: {COLORS["accent_muted"]};
}}

/* ===================== DIVIDER ===================== */
QFrame#divider {{
    background-color: {COLORS["border"]};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}

/* ===================== SCROLL AREA ===================== */
QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{
    border: none;
    background-color: transparent;
}}

/* ===================== SPLITTER ===================== */
QSplitter::handle {{
    background-color: transparent;
}}
"""


def apply_theme(app, theme: str = DEFAULT_THEME):
    """Give the whole app its look. Windows made earlier keep some of their old colors.

    @param app: The QApplication.
    @param theme: Key of THEMES. An unknown one gives the default look.
    """
    from PySide6.QtGui import QColor, QPalette

    COLORS.update(THEMES.get(theme, THEMES[DEFAULT_THEME]))
    # The native windows11 style paints its own accent bar on every selected cell under the stylesheet.
    app.setStyle("Fusion")
    # The stylesheet does not reach everything, for example placeholder text
    palette = QPalette()
    for role, color in (
        (QPalette.Window, "background_dark"), (QPalette.Base, "background_card"), (QPalette.Button, "background_light"),
        (QPalette.AlternateBase, "background_light"), (QPalette.WindowText, "text"), (QPalette.Text, "text"),
        (QPalette.ButtonText, "text"), (QPalette.PlaceholderText, "text_muted"), (QPalette.Highlight, "accent"),
        (QPalette.HighlightedText, "on_accent"), (QPalette.Link, "accent_bright"),
    ):
        palette.setColor(role, QColor(COLORS[color]))
    app.setPalette(palette)
    app.setStyleSheet(get_stylesheet())


def get_colors() -> dict:
    """Get the color palette dictionary."""
    return COLORS.copy()
