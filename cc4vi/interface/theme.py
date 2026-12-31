"""Colours, style sheet and icons of the window. Everything comes from the logo: white, black, orange to red, and pink."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from cc4vi import paths

BACK, PANEL, CARD, LINE = "#19181a", "#212022", "#2b292c", "#403d42"
TEXT, SOFT, ACCENT, ACCENT_TEXT = "#f5f3f4", "#b1abb0", "#ff4f21", "#000000"
RED, PINK, INK = "#fb2217", "#fe76c4", "#000000"
SIDE, SIDE_HOVER, SIDE_TEXT = "#3d150b", "#6a2413", "#ffffff"  # the orange of the logo, very dark
GOOD, WARN, BAD = "#5fcf95", "#f2bf5a", "#ff9298"
FILL = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {ACCENT}, stop:1 {RED})"  # as the letters of the logo
FILL_HOVER = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ff7a55, stop:1 #ff473d)"
SHADOW = f"border: 0 solid {INK}; border-right-width: 3px; border-bottom-width: 3px"  # its hard black shadow
BRAND = paths.RESOURCES / "brand"
ICONS = (paths.RESOURCES / "icons").as_posix()  # Qt style sheets only take pictures from files

STYLE = f"""
* {{ font-family: "Segoe UI"; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QDialog, QMessageBox, QInputDialog, QWidget#page {{ background: {BACK}; }}
QWidget#side {{ background: {SIDE}; }}
QWidget#side QLabel {{ color: {SIDE_TEXT}; }}
QWidget#side QLabel#caption, QWidget#side QLabel#soft {{ color: #f0c4b4; }}
QWidget#side QLabel#caption[tone="good"] {{ color: #7be0ab; }} QWidget#side QLabel#caption[tone="warn"] {{ color: {WARN}; }}
QWidget#side QLabel#caption[tone="bad"] {{ color: {BAD}; }}
QFrame#card, QWidget#column {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
QLabel {{ background: transparent; }}
QLabel#heading {{ font-size: 20pt; font-weight: 800; }}
QLabel#title {{ font-size: 13pt; font-weight: 700; }}
QLabel#soft {{ color: {SOFT}; }}
QLabel#caption {{ color: {SOFT}; font-size: 9pt; font-weight: 600; }}
QLabel[tone="good"] {{ color: {GOOD}; }} QLabel[tone="warn"] {{ color: {WARN}; }} QLabel[tone="bad"] {{ color: {BAD}; }}
QLabel#badge {{ border: 1px solid {LINE}; border-radius: 9px; padding: 2px 10px; background: {CARD}; font-size: 9pt; }}
QPushButton {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 7px; padding: 7px 14px; }}
QPushButton:hover, QPushButton:focus {{ border-color: {PINK}; }}
QPushButton:disabled {{ color: #6b707c; background: {PANEL}; }}
QPushButton#main {{ background: {FILL}; color: {ACCENT_TEXT}; {SHADOW}; padding: 8px 14px; font-weight: 700; }}
QPushButton#main:hover, QPushButton#main:focus {{ background: {FILL_HOVER}; }}
QPushButton#main:pressed {{ background: {RED}; }}
QPushButton#main:disabled {{ background: #55312a; color: #b09a95; }}
QPushButton#nav {{ background: transparent; color: {SIDE_TEXT}; border: 0 solid transparent; border-right-width: 3px;
    border-bottom-width: 3px; border-radius: 8px; padding: 10px 12px; text-align: left; font-weight: 600; }}
QPushButton#nav:hover, QPushButton#nav:focus {{ background: {SIDE_HOVER}; }}
QPushButton#nav:checked {{ background: {FILL}; {SHADOW}; font-weight: 700; }}
QPushButton#segment {{ border-radius: 7px; padding: 6px 12px; }}
QPushButton#segment:checked {{ background: {FILL}; color: {ACCENT_TEXT}; border-color: {RED}; font-weight: 600; }}
QLineEdit, QComboBox {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 7px; padding: 6px 9px;
    selection-background-color: {PINK}; selection-color: {ACCENT_TEXT}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {PINK}; }}
QComboBox::drop-down {{ border: 0; width: 22px; }}
QComboBox::down-arrow {{ image: url("{ICONS}/arrow.svg"); width: 13px; height: 13px; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {LINE}; selection-background-color: {LINE}; }}
QListWidget {{ background: transparent; border: 0; outline: 0; }}
QListWidget::item {{ padding: 6px; border-radius: 8px; border: 1px solid transparent; }}
QListWidget::item:hover {{ background: {CARD}; }}
QListWidget::item:selected {{ background: #45303c; color: {TEXT}; border-color: {PINK}; }}
QListWidget::indicator, QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #757b89; border-radius: 4px;
    background: {CARD}; }}
QListWidget::indicator:checked, QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT};
    image: url("{ICONS}/check.svg"); }}
QCheckBox, QRadioButton {{ background: transparent; spacing: 7px; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border: 1px solid #757b89; border-radius: 8px; background: {CARD}; }}
QRadioButton::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QTabWidget::pane {{ border: 0; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {SOFT}; padding: 8px 9px; border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom-color: {PINK}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::sub-page:horizontal:disabled {{ background: {LINE}; }}
QSlider::handle:horizontal {{ width: 10px; height: 10px; margin: -5px 0; border: 2px solid {PINK}; border-radius: 7px; background: #ffffff; }}
QSlider::handle:horizontal:disabled {{ background: #6b707c; border-color: #6b707c; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; border: 0;
    width: 0; height: 0; }}
QMenu {{ background: {CARD}; border: 1px solid {LINE}; padding: 5px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 5px; }}
QMenu::item:selected {{ background: {LINE}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 5px; }}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {LINE}; }}
QStatusBar QLabel {{ padding: 3px 12px; }}
QStatusBar::item {{ border: 0; }}
QProgressBar {{ background: {CARD}; border: 0; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {PINK}); border-radius: 4px; }}
QSplitter::handle {{ background: transparent; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
"""
# Titles and main buttons take the user's own font, if the library has one. None comes with the program: most fonts that
# look like the game's may not be passed on.
TITLED = "QLabel#heading, QLabel#title, QPushButton#nav, QPushButton#main"


def style(fonts=None):
    """The style sheet, with the font files of the `fonts` folder. Needs the application to exist."""
    families = []
    for file in sorted((fonts or paths.DATA / "fonts").glob("*")):
        if file.suffix.lower() in (".ttf", ".otf"):
            families += QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(file)))
    if not families:
        return STYLE
    family = min(families, key=lambda name: (len(name), name))  # the plain one, not "Condensed" or "Medium"
    return STYLE + f'{TITLED} {{ font-family: "{family}"; }}\n'


SHAPES = {  # drawn on a 24 x 24 grid
    "library": "M8 3 3 6l2 5 2-1v11h10V10l2 1 2-5-5-3c-1 2-7 2-8 0z",
    "collections": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    "game": "M7 8h10a5 5 0 0 1 4 8c-1 2-3 2-4 0l-1-1H8l-1 1c-1 2-3 2-4 0a5 5 0 0 1 4-8zM8 10v4M6 12h4M16 11v.01M18 13v.01",
    "components": "M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9",
    "settings": "M4 7h9M17 7h3M4 17h3M11 17h9M15 5a2 2 0 1 0 0 4 2 2 0 0 0 0-4M9 15a2 2 0 1 0 0 4 2 2 0 0 0 0-4",
    "help": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7M12 16.6v.01",
    "add": "M12 5v14M5 12h14", "folder": "M3 6h6l2 2h10v11H3z", "undo": "M9 7 4 12l5 5M4 12h10a5 5 0 0 1 5 5v1"}


def icon(name, colour=SOFT, checked=ACCENT):
    out = QIcon()
    out.addPixmap(picture(name, colour), QIcon.Normal, QIcon.Off)
    out.addPixmap(picture(name, checked), QIcon.Normal, QIcon.On)
    return out


def picture(name, colour, side=64):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{colour}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="{SHAPES[name]}"/></svg>')
    out = QPixmap(side, side)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return out


def logo(width, ratio=1.0):
    """The logo, sharp on screens that enlarge what they show."""
    out = QPixmap(str(BRAND / "logo.png")).scaledToWidth(round(width * ratio), Qt.SmoothTransformation)
    out.setDevicePixelRatio(ratio)
    return out
