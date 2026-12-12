"""Analyze page: drop a photo, read it, get captions and hashtags."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..config import TONES
from ..image_meta import PhotoInfo, analyze_photo, metadata_text
from .context import AppContext
from .widgets import (
    Badge,
    CaptionCard,
    Card,
    CopyButton,
    FlowLayout,
    IMAGE_FILTER,
    PageHeader,
    PhotoView,
    WrappedLabel,
    clear_layout,
)
from .workers import GenerateWorker

META_ROWS = ("camera", "lens", "exposure", "focal", "taken", "gps", "palette")


class AnalyzePage(QWidget):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.ctx = ctx
        self.worker: GenerateWorker | None = None
        self._info: PhotoInfo | None = None
        self._rotation = 0
        self._flip = False
        self._busy = False
        self._build()
        self._connect()

    # ---------------------------------------------------------------- layout
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        self.header = PageHeader(self.ctx.t("analyze"), self.ctx.t("drop_hint"))
        root.addWidget(self.header)

        body = QHBoxLayout()
        body.setSpacing(18)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        self.photo = PhotoView(self.ctx.t("drop_hint"))
        left_layout.addWidget(self.photo, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.browse_button = QPushButton(self.ctx.t("browse"))
        self.browse_button.setProperty("variant", "primary")
        self.open_button = QPushButton(self.ctx.t("open_file"))
        self.open_button.setProperty("variant", "ghost")
        buttons.addWidget(self.browse_button)
        buttons.addWidget(self.open_button)
        buttons.addStretch(1)
        self.rotate_left_button = QPushButton("↺")
        self.rotate_right_button = QPushButton("↻")
        self.flip_button = QPushButton("⇆")
        for button, tip in (
            (self.rotate_left_button, "rotate_left"),
            (self.rotate_right_button, "rotate_right"),
            (self.flip_button, "flip_image"),
        ):
            button.setObjectName("TurnButton")
            button.setProperty("variant", "ghost")
            button.setFixedSize(40, 34)
            button.setToolTip(self.ctx.t(tip))
            button.setAccessibleName(self.ctx.t(tip))
            buttons.addWidget(button)
        left_layout.addLayout(buttons)

        self.meta_card = Card()
        meta_layout = QVBoxLayout(self.meta_card)
        meta_layout.setContentsMargins(18, 14, 18, 14)
        meta_layout.setSpacing(10)
        meta_head = QHBoxLayout()
        meta_head.setSpacing(8)
        meta_title = QLabel(self.ctx.t("metadata"))
        meta_title.setObjectName("SectionTitle")
        self.copy_meta = CopyButton(self.ctx.t("copy_meta"))
        meta_head.addWidget(meta_title)
        meta_head.addStretch(1)
        meta_head.addWidget(self.copy_meta)
        meta_layout.addLayout(meta_head)
        self.meta_grid = QGridLayout()
        self.meta_grid.setHorizontalSpacing(12)
        self.meta_grid.setVerticalSpacing(6)
        self.meta_values: dict[str, QLabel] = {}
        for row, key in enumerate(META_ROWS):
            name = QLabel(self.ctx.t(key))
            name.setObjectName("Muted")
            value = QLabel("—")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.meta_grid.addWidget(name, row, 0)
            self.meta_grid.addWidget(value, row, 1)
            self.meta_values[key] = value
        self.meta_grid.setColumnStretch(1, 1)
        meta_layout.addLayout(self.meta_grid)
        self.gps_check = QCheckBox(self.ctx.t("include_gps"))
        self.gps_check.setToolTip(self.ctx.t("include_gps_hint"))
        self.gps_check.setChecked(self.ctx.settings.include_gps)
        self.gps_check.setEnabled(False)
        self.gps_check.toggled.connect(self._gps_toggled)
        meta_layout.addWidget(self.gps_check)
        left_layout.addWidget(self.meta_card)
        self.left_scroll = QScrollArea()
        self.left_scroll.setWidgetResizable(True)
        self.left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.left_scroll.setWidget(left)
        self.left_scroll.setMinimumWidth(300)
        self.left_scroll.setMaximumWidth(440)
        body.addWidget(self.left_scroll, 0)

        self.right_scroll = QScrollArea()
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        self.right = QVBoxLayout(host)
        self.right.setContentsMargins(0, 0, 8, 0)
        self.right.setSpacing(14)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.generate_button = QPushButton(self.ctx.t("generate"))
        self.generate_button.setProperty("variant", "primary")
        self.generate_button.setMinimumHeight(44)
        self.tone_box = QComboBox()
        self.tone_box.setMinimumWidth(132)
        for tone in TONES:
            self.tone_box.addItem(self.ctx.tone_label(tone), tone)
        index = self.tone_box.findData(self.ctx.settings.tone)
        if index >= 0:
            self.tone_box.setCurrentIndex(index)
        tone_label = QLabel(self.ctx.t("tone"))
        tone_label.setObjectName("Muted")
        self.engine_badge = Badge(self.ctx.settings.engine_label(), muted=True)
        actions.addWidget(self.generate_button)
        actions.addWidget(tone_label)
        actions.addWidget(self.tone_box)
        actions.addWidget(self.engine_badge)
        actions.addStretch(1)
        self.right.addLayout(actions)

        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        self.right.addWidget(self.status)

        self.note_card = Card()
        note_layout = QVBoxLayout(self.note_card)
        note_layout.setContentsMargins(18, 14, 18, 16)
        note_layout.setSpacing(8)
        note_title = QLabel(self.ctx.t("photographer_read"))
        note_title.setObjectName("StatLabel")
        self.note_label = WrappedLabel("")
        self.note_label.setObjectName("Caption")
        note_layout.addWidget(note_title)
        note_layout.addWidget(self.note_label)
        self.note_card.setVisible(False)
        self.right.addWidget(self.note_card)

        caption_head = QHBoxLayout()
        caption_title = QLabel(self.ctx.t("captions"))
        caption_title.setObjectName("SectionTitle")
        self.copy_all = CopyButton(self.ctx.t("copy_all"))
        caption_head.addWidget(caption_title)
        caption_head.addStretch(1)
        caption_head.addWidget(self.copy_all)
        self.right.addLayout(caption_head)

        self.captions_layout = QVBoxLayout()
        self.captions_layout.setSpacing(10)
        self.right.addLayout(self.captions_layout)

        placeholder = QLabel(self.ctx.t("result_empty"))
        placeholder.setObjectName("Muted")
        self.captions_layout.addWidget(placeholder)

        tags_head = QHBoxLayout()
        tags_title = QLabel(self.ctx.t("hashtags"))
        tags_title.setObjectName("SectionTitle")
        self.copy_tags = CopyButton(self.ctx.t("copy_tags"))
        tags_head.addWidget(tags_title)
        tags_head.addStretch(1)
        tags_head.addWidget(self.copy_tags)
        self.right.addLayout(tags_head)

        self.tags_host = QWidget()
        self.tags_layout = FlowLayout(self.tags_host, spacing=6)
        self.right.addWidget(self.tags_host)
        self.right.addStretch(1)

        self.right_scroll.setWidget(host)
        body.addWidget(self.right_scroll, 1)
        root.addLayout(body, 1)

    def _balance_columns(self) -> None:
        """Give the preview about 42% of the page, within usable limits."""
        available = max(0, self.width() - 56)
        target = max(300, min(440, int(available * 0.42)))
        if self.left_scroll.width() != target:
            self.left_scroll.setFixedWidth(target)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._balance_columns()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._balance_columns()

    def _connect(self) -> None:
        self.browse_button.clicked.connect(self.browse)
        self.open_button.clicked.connect(self.open_current)
        self.generate_button.clicked.connect(self.generate)
        self.rotate_left_button.clicked.connect(self.rotate_left)
        self.rotate_right_button.clicked.connect(self.rotate_right)
        self.flip_button.clicked.connect(self.flip)
        self.tone_box.currentIndexChanged.connect(self._tone_changed)
        self.photo.photoDropped.connect(lambda path: self.load_photo(path, auto=True))
        self.photo.clicked.connect(self._preview_clicked)

    def _preview_clicked(self) -> None:
        if not self.photo.path:
            self.browse()

    # ---------------------------------------------------------------- actions
    def browse(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            self.ctx.t("browse"),
            "",
            IMAGE_FILTER,
        )
        if files:
            self.load_photo(files[0], auto=True)

    def open_current(self) -> None:
        if self.photo.path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.photo.path))

    def open_path(self, path: str, auto: bool = True) -> None:
        self.load_photo(path, auto=auto)

    def rotate_left(self) -> None:
        self._turn(-90)

    def rotate_right(self) -> None:
        self._turn(90)

    def flip(self) -> None:
        if self._busy or not self.photo.path:
            return
        self._flip = not self._flip
        self._apply_photo_transform()

    def _turn(self, degrees: int) -> None:
        if self._busy or not self.photo.path:
            return
        self._rotation = (self._rotation + degrees) % 360
        if self._info is not None and degrees % 180:
            self._info.turn()
        self._apply_photo_transform()

    def _apply_photo_transform(self) -> None:
        self.photo.set_transform(self._rotation, self._flip)
        if self._info is not None:
            self._info.rotation = self._rotation
            self._info.flip = self._flip
        if not self._busy and self.status.objectName() != "ErrorText":
            self.status.setObjectName("Muted")
            self.status.setText(self.ctx.t("rotate_hint"))

    def load_photo(
        self, path: str, auto: bool = False, rotation: int = 0, flip: bool = False
    ) -> None:
        self._info = None
        self._rotation = int(rotation) % 360
        self._flip = bool(flip)
        if not self.photo.set_photo(path, self._rotation, self._flip):
            self.status.setObjectName("ErrorText")
            self.status.setText(self.ctx.t("analyze_error"))
            return
        self._reset_results()
        self.status.setObjectName("Muted")
        self.status.setText("")
        self._info = self.update_meta(path)
        if self._info is not None and self._rotation in (90, 270):
            self._info.turn()
        if self._info is not None:
            self._info.rotation = self._rotation
            self._info.flip = self._flip
        if auto:
            self.generate()

    def update_meta(self, path: str) -> PhotoInfo | None:
        try:
            info = analyze_photo(path)
        except Exception as exc:
            self.status.setObjectName("ErrorText")
            self.status.setText(f"{self.ctx.t('analyze_error')} {exc}")
            return None
        self.show_meta(info)
        return info

    def show_meta(self, info: PhotoInfo) -> None:
        self._info = info
        camera = info.camera or "—"
        lens = info.lens or "—"
        exposure = info.exposure_text or "—"
        focal = f"{info.focal_length:g} mm" if info.focal_length else "—"
        taken = info.taken_at or "—"
        gps = info.gps_position or "—"
        palette = " ".join(info.palette[:5]) or "—"
        for key, value in (
            ("camera", camera),
            ("lens", lens),
            ("exposure", exposure),
            ("focal", focal),
            ("taken", taken),
            ("gps", gps),
            ("palette", palette),
        ):
            self.meta_values[key].setText(value)
        self._sync_meta_actions()

    # ------------------------------------------------------------- copy meta
    def _meta_text(self) -> str:
        """Camera, lens and settings as plain lines, ready to paste."""
        info = self._info
        if info is None:
            return ""
        return metadata_text(
            info, self.ctx.settings.language, self.gps_check.isChecked()
        )

    def _sync_meta_actions(self) -> None:
        info = self._info
        self.gps_check.setEnabled(bool(info and info.gps_position))
        self.copy_meta.setEnabled(bool(info))
        self.copy_meta.set_payload(self._meta_text())

    def _gps_toggled(self, checked: bool) -> None:
        self.ctx.settings.include_gps = bool(checked)
        self.ctx.persist()
        self._update_meta_payload()

    def _update_meta_payload(self) -> None:
        self.copy_meta.set_payload(self._meta_text())

    def _reset_results(self) -> None:
        clear_layout(self.captions_layout)
        clear_layout(self.tags_layout)
        placeholder = QLabel(self.ctx.t("result_empty"))
        placeholder.setObjectName("Muted")
        self.captions_layout.addWidget(placeholder)
        self.copy_all.set_payload("")
        self.copy_tags.set_payload("")
        self._info = None
        self._sync_meta_actions()
        self.note_card.setVisible(False)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.generate_button.setEnabled(not busy)
        self.browse_button.setEnabled(not busy)
        self.tone_box.setEnabled(not busy)
        self.rotate_left_button.setEnabled(not busy)
        self.rotate_right_button.setEnabled(not busy)
        self.flip_button.setEnabled(not busy)
        self.generate_button.setText(
            self.ctx.t("generating") if busy else self.ctx.t("generate")
        )
        if busy:
            self.status.setObjectName("Muted")
            self.status.setText(self.ctx.t("loading"))

    def generate(self) -> None:
        if self._busy or not self.photo.path:
            return
        self._set_busy(True)
        self.worker = GenerateWorker(
            self.ctx.service, self.photo.path, self._info, parent=self
        )
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_error)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

    def _on_finished(self) -> None:
        self._set_busy(False)
        self.worker = None

    def _on_error(self, message: str) -> None:
        self.status.setObjectName("ErrorText")
        self.status.setText(f"{self.ctx.t('analyze_error')} {message}")

    def _tone_changed(self) -> None:
        """Use the new tone at once, and rewrite the photo when one is loaded."""
        tone = self.tone_box.currentData()
        if not tone or tone == self.ctx.settings.tone:
            return
        self.ctx.settings.tone = tone
        self.ctx.persist()
        if self.photo.path and not self._busy:
            self.generate()

    def _engine_label(self, generation=None) -> str:
        engine = getattr(generation, "engine", "")
        if engine == "local":
            return self.ctx.t("engine_local")
        if engine == "demo":
            return self.ctx.t("demo")
        if engine == "api":
            model = self.ctx.settings.api_model
            return f"{self.ctx.t('api')} · {model}" if model else self.ctx.t("api")
        return self.ctx.settings.engine_label()

    def _on_done(self, generation) -> None:
        self.ctx.remember(generation)
        self.show_generation(generation)
        self.engine_badge.setText(self._engine_label(generation))
        if generation.warning:
            self.status.setObjectName("WarnText")
            self.status.setText(f"{self.ctx.t('warning')}: {generation.warning}")
        else:
            self.status.setObjectName("Muted")
            self.status.setText(self.ctx.t("saved") if generation.entry_id else "")

    def show_generation(self, generation) -> None:
        self.show_meta(generation.info)
        if generation.note:
            self.note_label.setText(generation.note)
            self.note_card.setVisible(True)
            self.note_card.layout().activate()
        else:
            self.note_card.setVisible(False)

        clear_layout(self.captions_layout)
        for index, text in enumerate(generation.captions, start=1):
            self.captions_layout.addWidget(
                CaptionCard(index, text, self.ctx.t("copy_caption"))
            )
        if not generation.captions:
            empty = QLabel(self.ctx.t("result_empty"))
            empty.setObjectName("Muted")
            self.captions_layout.addWidget(empty)

        clear_layout(self.tags_layout)
        for tag in generation.hashtags:
            self.tags_layout.addWidget(Badge(f"#{tag}", muted=True))
        self.copy_all.set_payload(generation.full_text)
        self.copy_tags.set_payload(generation.hashtag_line)
        self.right.activate()

    def refresh(self) -> None:
        index = self.tone_box.findData(self.ctx.settings.tone)
        if index >= 0 and self.tone_box.currentIndex() != index:
            self.tone_box.blockSignals(True)
            self.tone_box.setCurrentIndex(index)
            self.tone_box.blockSignals(False)
        generation = self.ctx.last_generation
        self.engine_badge.setText(
            self._engine_label(generation)
            if generation and self.photo.path and generation.info.path == self.photo.path
            else self.ctx.settings.engine_label()
        )
        if self.photo.path and generation and generation.info.path == self.photo.path:
            self._info = generation.info
            self.show_generation(generation)
        elif self.photo.path:
            self._info = self.update_meta(self.photo.path)
        elif generation:
            self._rotation = generation.info.rotation
            self._flip = generation.info.flip
            if self.photo.set_photo(
                generation.info.path, self._rotation, self._flip
            ):
                self._info = generation.info
            self.show_generation(generation)
