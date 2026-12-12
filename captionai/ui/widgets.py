"""Reusable widgets: drop zone, cards, captions, chips, copy buttons."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage, QImageReader, QPixmap, QTransform
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..image_meta import SUPPORTED_SUFFIXES

IMAGE_FILTER = (
    "Images (" + " ".join(f"*{suffix}" for suffix in sorted(SUPPORTED_SUFFIXES)) + ")"
)


class FlowLayout(QLayout):
    """Lay widgets left to right and wrap them when the width runs out."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 8) -> None:
        super().__init__(parent)
        self._items: list = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802 - Qt API
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802 - Qt API
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # noqa: N802 - Qt API
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802 - Qt API
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self) -> bool:  # noqa: N802 - Qt API
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 - Qt API
        return self._arrange(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802 - Qt API
        super().setGeometry(rect)
        self._arrange(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802 - Qt API
        size = QSize(0, 0)
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )

    def _arrange(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        area = rect.adjusted(
            margins.left(), margins.top(), -margins.right(), -margins.bottom()
        )
        x, y, line_height = area.x(), area.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._spacing
            if next_x - self._spacing > area.right() and line_height > 0:
                x = area.x()
                y = y + line_height + self._spacing
                next_x = x + hint.width() + self._spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class WrappedLabel(QLabel):
    """A label whose height follows the wrapped text, also inside scroll areas."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        width = self.width() or 320
        height = self.heightForWidth(width)
        if height > 0:
            hint.setHeight(height)
        return hint

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.updateGeometry()


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, soft: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("CardSoft" if soft else "Card")


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.title = QLabel(title)
        self.title.setObjectName("PageTitle")
        layout.addWidget(self.title)
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("PageSub")
        self.subtitle.setWordWrap(True)
        self.subtitle.setVisible(bool(subtitle))
        layout.addWidget(self.subtitle)


class StatCard(Card):
    def __init__(self, label: str, value: str = "0", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(2)
        self.value = QLabel(value)
        self.value.setObjectName("StatValue")
        self.label = QLabel(label)
        self.label.setObjectName("StatLabel")
        layout.addWidget(self.value)
        layout.addWidget(self.label)

    def set_value(self, value: str) -> None:
        self.value.setText(str(value))


class Badge(QLabel):
    def __init__(self, text: str = "", muted: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("BadgeMuted" if muted else "Badge")
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class CopyButton(QPushButton):
    """Copies text and shows a short confirmation."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(label, parent)
        self.setProperty("variant", "ghost")
        self.setCursor(Qt.PointingHandCursor)
        self._label = label
        self._payload = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self.setText(self._label))
        self.clicked.connect(self._copy)

    def set_payload(self, text: str) -> None:
        self._payload = text or ""

    def _copy(self) -> None:
        if not self._payload:
            return
        QGuiApplication.clipboard().setText(self._payload)
        self.setText("✓ " + self._label)
        self._timer.start(1300)


class CaptionCard(Card):
    def __init__(self, index: int, text: str, copy_label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        head = QHBoxLayout()
        number = QLabel(f"0{index}")
        number.setObjectName("Muted")
        head.addWidget(number)
        head.addStretch(1)
        self.copy_button = CopyButton(copy_label)
        self.copy_button.set_payload(text)
        head.addWidget(self.copy_button)
        layout.addLayout(head)
        body = WrappedLabel(text)
        body.setObjectName("Caption")
        layout.addWidget(body)


class PhotoView(QFrame):
    """Preview area that accepts a drag and drop of one photo."""

    photoDropped = Signal(str)
    clicked = Signal()

    def __init__(self, hint: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._pixmap = QPixmap()
        self._path = ""
        self._source = QImage()
        self._rotation = 0
        self._flip = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(8)
        self.image = QLabel()
        self.image.setObjectName("DropImage")
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setWordWrap(True)
        self.image.setMinimumHeight(160)
        # The preview must follow the layout, never push it: a pixmap size hint
        # would make the whole column grow when a large photo is loaded.
        self.image.setMinimumSize(1, 1)
        self.image.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.image.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.hint = QLabel(hint)
        self.hint.setObjectName("Muted")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        self.hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.image, 1)
        layout.addWidget(self.hint)
        self.set_placeholder(hint)

    def set_placeholder(self, text: str) -> None:
        self._pixmap = QPixmap()
        self._path = ""
        self._source = QImage()
        self._rotation = 0
        self._flip = False
        self.image.setPixmap(QPixmap())
        self.image.setText(text)
        self.hint.setVisible(True)

    @property
    def path(self) -> str:
        return self._path

    def set_photo(self, path: str, rotation: int = 0, flip: bool = False) -> bool:
        # QImageReader applies the EXIF turn, so phone photos arrive upright.
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            return False
        self._path = path
        self._source = image
        self._rotation = rotation % 360
        self._flip = bool(flip)
        self._apply_transform()
        return True

    def set_transform(self, rotation: int, flip: bool) -> None:
        self._rotation = rotation % 360
        self._flip = bool(flip)
        self._apply_transform()

    def _apply_transform(self) -> None:
        if self._source.isNull():
            return
        image = self._source
        if self._flip:
            image = image.transformed(QTransform().scale(-1, 1))
        if self._rotation:
            image = image.transformed(QTransform().rotate(self._rotation))
        self._pixmap = QPixmap.fromImage(image)
        self.image.setText("")
        self.hint.setVisible(False)
        self._render()

    def _render(self) -> None:
        if self._pixmap.isNull():
            return
        area = self.image.size()
        if area.width() < 20 or area.height() < 20:
            return
        self.image.setPixmap(
            self._pixmap.scaled(area, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._render()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    @staticmethod
    def _local_images(event) -> list[str]:
        mime = event.mimeData()
        if not mime.hasUrls():
            return []
        files = []
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if Path(path).suffix.lower() in SUPPORTED_SUFFIXES:
                files.append(path)
        return files

    def _set_drag(self, active: bool) -> None:
        self.setProperty("drag", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if self._local_images(event):
            self._set_drag(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._set_drag(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._set_drag(False)
        files = self._local_images(event)
        if files:
            event.acceptProposedAction()
            self.photoDropped.emit(files[0])


class RowCard(Card):
    """A compact row: thumbnail, title, subtitle and buttons."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(14, 12, 14, 12)
        self.layout.setSpacing(14)
        self.thumb = QLabel()
        self.thumb.setFixedSize(64, 64)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setObjectName("BadgeMuted")
        self.layout.addWidget(self.thumb)
        self.texts = QVBoxLayout()
        self.texts.setSpacing(3)
        self.title = QLabel()
        self.title.setObjectName("SectionTitle")
        self.subtitle = QLabel()
        self.subtitle.setObjectName("Muted")
        self.subtitle.setWordWrap(True)
        self.texts.addWidget(self.title)
        self.texts.addWidget(self.subtitle)
        self.layout.addLayout(self.texts, 1)

    def set_thumbnail(self, data: bytes | None, fallback: str = "") -> None:
        if data:
            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                self.thumb.setPixmap(
                    pixmap.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                )
                self.thumb.setText("")
                return
        self.thumb.setText(fallback[:2])


def hline() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setStyleSheet("color: #252C39; background: #252C39; max-height: 1px;")
    return line


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())
