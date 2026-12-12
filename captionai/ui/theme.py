"""Colours and the Qt stylesheet: dark studio, warm amber accent."""

from __future__ import annotations

from PySide6.QtGui import QFont

from ..config import app_dir

COLORS = {
    "bg": "#0E1014",
    "sidebar": "#12161D",
    "card": "#171C25",
    "card_alt": "#1C222D",
    "border": "#252C39",
    "text": "#F1EBE2",
    "muted": "#98A2B3",
    "accent": "#E3A65B",
    "accent_dark": "#B57C35",
    "accent_soft": "#2A2114",
    "danger": "#E06C6C",
}

BODY_FONT = "Segoe UI"
DISPLAY_FONT = "Georgia"


def body_font(size: int = 14, weight: int = 400) -> QFont:
    font = QFont(BODY_FONT, size)
    font.setStyleStrategy(QFont.PreferAntialias)
    font.setWeight(QFont.Weight(weight))
    return font


def _arrow_files() -> tuple[str, str]:
    """Draw the combo and spin arrows once, so they show on every theme."""
    folder = app_dir() / "assets"
    folder.mkdir(parents=True, exist_ok=True)
    down = folder / "chevron-down-v1.png"
    up = folder / "chevron-up-v1.png"
    from PIL import Image, ImageDraw

    if not down.exists():
        image = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.line([(5, 9), (12, 16), (19, 9)], fill=(203, 211, 222, 255), width=3)
        image.save(down)
    if not up.exists():
        with Image.open(down) as source:
            source.transpose(Image.FLIP_TOP_BOTTOM).save(up)
    return down.as_posix(), up.as_posix()


def stylesheet() -> str:
    c = COLORS
    try:
        down_arrow, up_arrow = _arrow_files()
    except Exception:
        down_arrow = up_arrow = ""
    return f"""
    * {{
        font-family: "{BODY_FONT}", "DejaVu Sans", sans-serif;
        color: {c['text']};
        font-size: 14px;
    }}
    QMainWindow, QWidget#Root {{ background: {c['bg']}; }}
    QWidget#Page {{ background: transparent; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; }}
    QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

    QFrame#Sidebar {{ background: {c['sidebar']}; border-right: 1px solid {c['border']}; }}
    QLabel#Brand {{ font-family: "{DISPLAY_FONT}", serif; font-size: 24px; font-weight: 600; color: {c['text']}; }}
    QLabel#BrandAccent {{ font-family: "{DISPLAY_FONT}", serif; font-size: 24px; font-weight: 600; color: {c['accent']}; }}
    QLabel#Tagline {{ color: {c['muted']}; font-size: 12px; }}
    QLabel#PageTitle {{ font-family: "{DISPLAY_FONT}", serif; font-size: 30px; font-weight: 600; }}
    QLabel#PageSub {{ color: {c['muted']}; font-size: 13px; }}
    QLabel#SectionTitle {{ font-size: 15px; font-weight: 600; }}
    QLabel#Muted {{ color: {c['muted']}; font-size: 13px; }}
    QLabel#Caption {{ font-size: 15px; }}
    QLabel#StatValue {{ font-family: "{DISPLAY_FONT}", serif; font-size: 28px; font-weight: 600; color: {c['text']}; }}
    QLabel#StatLabel {{ color: {c['muted']}; font-size: 12px; }}
    QLabel#ErrorText {{ color: {c['danger']}; font-size: 13px; }}
    QLabel#WarnText {{ color: {c['accent']}; font-size: 12px; }}

    QFrame#Card {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 14px; }}
    QFrame#CardSoft {{ background: {c['card_alt']}; border: 1px solid {c['border']}; border-radius: 12px; }}
    QFrame#DropZone {{ background: {c['card_alt']}; border: 1px dashed #38404F; border-radius: 14px; }}
    QFrame#DropZone[drag="true"] {{ border: 1px solid {c['accent']}; background: {c['accent_soft']}; }}
    QLabel#DropImage {{ color: {c['muted']}; font-size: 14px; }}

    QPushButton {{
        background: {c['card_alt']}; border: 1px solid {c['border']}; border-radius: 10px;
        padding: 8px 16px; color: {c['text']}; font-size: 13px;
    }}
    QPushButton:hover {{ border-color: #3A4354; background: #222A36; }}
    QPushButton:pressed {{ background: #1A2029; }}
    QPushButton:disabled {{ color: #5D6574; border-color: #1F2530; background: #151A22; }}
    QPushButton[variant="primary"] {{
        background: {c['accent']}; border: 1px solid {c['accent']}; color: #191307; font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover {{ background: #EFB570; border-color: #EFB570; }}
    QPushButton[variant="primary"]:disabled {{ background: #4A3A22; border-color: #4A3A22; color: #8C7A5E; }}
    QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid {c['border']}; color: {c['muted']}; }}
    QPushButton[variant="ghost"]:hover {{ color: {c['text']}; border-color: #3A4354; }}
    QPushButton[variant="danger"] {{ background: transparent; border: 1px solid #5A2A2A; color: {c['danger']}; }}
    QPushButton[variant="danger"]:hover {{ background: #2A1616; }}
    QPushButton#TurnButton {{ font-size: 19px; padding: 0px; }}
    QPushButton#NavButton {{
        text-align: left; border: none; background: transparent; border-radius: 10px;
        padding: 10px 14px; color: {c['muted']}; font-size: 14px;
    }}
    QPushButton#NavButton:hover {{ background: #1A2029; color: {c['text']}; }}
    QPushButton#NavButton:checked {{ background: {c['accent_soft']}; color: {c['accent']}; font-weight: 600; }}
    QPushButton#Chip {{
        background: {c['card_alt']}; border: 1px solid {c['border']}; border-radius: 12px;
        padding: 5px 10px; color: {c['muted']}; font-size: 12px;
    }}
    QPushButton#Chip:hover {{ color: {c['accent']}; border-color: {c['accent_dark']}; }}

    QLabel#Badge {{
        background: {c['accent_soft']}; color: {c['accent']}; border-radius: 9px;
        padding: 3px 10px; font-size: 11px; font-weight: 600;
    }}
    QLabel#BadgeMuted {{
        background: {c['card_alt']}; color: {c['muted']}; border-radius: 9px;
        padding: 3px 10px; font-size: 11px;
    }}

    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
        background: {c['card_alt']}; border: 1px solid {c['border']}; border-radius: 9px;
        padding: 8px 10px; selection-background-color: {c['accent_dark']};
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {c['accent_dark']}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{
        image: url("{down_arrow}"); width: 10px; height: 10px;
    }}
    QSpinBox::up-button {{
        subcontrol-origin: border; subcontrol-position: top right;
        width: 20px; border: none; background: transparent;
    }}
    QSpinBox::down-button {{
        subcontrol-origin: border; subcontrol-position: bottom right;
        width: 20px; border: none; background: transparent;
    }}
    QSpinBox::up-arrow {{ image: url("{up_arrow}"); width: 9px; height: 9px; }}
    QSpinBox::down-arrow {{ image: url("{down_arrow}"); width: 9px; height: 9px; }}
    QComboBox QAbstractItemView {{
        background: {c['card']}; border: 1px solid {c['border']};
        selection-background-color: {c['accent_soft']}; selection-color: {c['accent']};
        outline: none; padding: 4px;
    }}
    QCheckBox {{ spacing: 8px; color: {c['text']}; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px; border-radius: 5px;
        border: 1px solid #3A4354; background: {c['card_alt']};
    }}
    QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; }}
    QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 6px; }}
    QProgressBar {{
        background: {c['card_alt']}; border: 1px solid {c['border']}; border-radius: 6px;
        height: 8px; text-align: center; color: transparent;
    }}
    QProgressBar::chunk {{ background: {c['accent']}; border-radius: 6px; }}
    QMessageBox {{ background: {c['card']}; }}
    """
