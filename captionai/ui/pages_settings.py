"""Settings page: language, tone, local AI and the API engine."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..config import DEFAULT_API_BASE, DEFAULT_API_MODEL, ENGINES, LANGUAGES, TONES
from ..local_ai import (
    MODEL_FILE,
    MODEL_SIZE,
    MMPROJ_FILE,
    MMPROJ_SIZE,
    local_ai,
)
from .context import AppContext
from .widgets import Card, PageHeader
from .workers import ApiCheckWorker, LocalDownloadWorker


class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.ctx = ctx
        self.worker: LocalDownloadWorker | None = None
        self.api_worker: ApiCheckWorker | None = None
        self._downloading = False
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        self.header = PageHeader(
            self.ctx.t("settings_title"), self.ctx.t("settings_sub")
        )
        root.addWidget(self.header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(14)

        general = Card()
        general_layout = QVBoxLayout(general)
        general_layout.setContentsMargins(20, 18, 20, 18)
        general_layout.setSpacing(12)
        general_title = QLabel(self.ctx.t("general"))
        general_title.setObjectName("SectionTitle")
        general_layout.addWidget(general_title)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(form.labelAlignment())

        self.language_box = QComboBox()
        for code, name in LANGUAGES.items():
            self.language_box.addItem(name, code)
        index = self.language_box.findData(self.ctx.settings.language)
        if index >= 0:
            self.language_box.setCurrentIndex(index)
        self.language_box.currentIndexChanged.connect(self._engine_changed)
        form.addRow(self.ctx.t("language"), self.language_box)

        self.tone_box = QComboBox()
        for tone in TONES:
            self.tone_box.addItem(self.ctx.tone_label(tone), tone)
        index = self.tone_box.findData(self.ctx.settings.tone)
        if index >= 0:
            self.tone_box.setCurrentIndex(index)
        form.addRow(self.ctx.t("tone"), self.tone_box)

        self.caption_count = QSpinBox()
        self.caption_count.setRange(1, 5)
        self.caption_count.setValue(self.ctx.settings.caption_count)
        form.addRow(self.ctx.t("captions_per_photo"), self.caption_count)

        self.hashtag_count = QSpinBox()
        self.hashtag_count.setRange(5, 30)
        self.hashtag_count.setValue(self.ctx.settings.hashtag_count)
        form.addRow(self.ctx.t("hashtags_per_photo"), self.hashtag_count)

        self.photographer = QCheckBox(self.ctx.t("photographer_mode"))
        self.photographer.setChecked(self.ctx.settings.photographer_mode)
        form.addRow("", self.photographer)
        hint = QLabel(self.ctx.t("photographer_hint"))
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        form.addRow("", hint)
        general_layout.addLayout(form)
        layout.addWidget(general)

        engine = Card()
        engine_layout = QVBoxLayout(engine)
        engine_layout.setContentsMargins(20, 18, 20, 18)
        engine_layout.setSpacing(12)
        engine_title = QLabel(self.ctx.t("ai_group"))
        engine_title.setObjectName("SectionTitle")
        engine_layout.addWidget(engine_title)

        engine_form = QFormLayout()
        engine_form.setSpacing(12)
        self.engine_box = QComboBox()
        for key in ENGINES:
            label = {
                "auto": self.ctx.t("engine_auto"),
                "local": self.ctx.t("local_ai"),
                "demo": self.ctx.t("demo"),
                "api": self.ctx.t("api"),
            }[key]
            self.engine_box.addItem(label, key)
        index = self.engine_box.findData(self.ctx.settings.engine)
        if index >= 0:
            self.engine_box.setCurrentIndex(index)
        self.engine_box.currentIndexChanged.connect(self._engine_changed)
        engine_form.addRow(self.ctx.t("engine"), self.engine_box)
        self.engine_hint = QLabel("")
        self.engine_hint.setObjectName("Muted")
        self.engine_hint.setWordWrap(True)
        engine_form.addRow("", self.engine_hint)
        engine_layout.addLayout(engine_form)

        local = Card(soft=True)
        local_layout = QVBoxLayout(local)
        local_layout.setContentsMargins(16, 14, 16, 14)
        local_layout.setSpacing(8)
        local_head = QHBoxLayout()
        local_title = QLabel(self.ctx.t("local_ai"))
        local_title.setObjectName("SectionTitle")
        self.local_status = QLabel("")
        self.local_status.setObjectName("Muted")
        self.local_status.setWordWrap(True)
        local_head.addWidget(local_title)
        local_head.addStretch(1)
        local_head.addWidget(self.local_status)
        local_layout.addLayout(local_head)

        self.local_hint = QLabel(
            self.ctx.t("local_hint", size=local_ai.total_label())
        )
        self.local_hint.setObjectName("Muted")
        self.local_hint.setWordWrap(True)
        local_layout.addWidget(self.local_hint)

        self.local_progress = QProgressBar()
        self.local_progress.setRange(0, 100)
        self.local_progress.setTextVisible(False)
        self.local_progress.setVisible(False)
        local_layout.addWidget(self.local_progress)

        local_buttons = QHBoxLayout()
        local_buttons.setSpacing(8)
        self.local_download_button = QPushButton(self.ctx.t("local_download"))
        self.local_download_button.setProperty("variant", "primary")
        self.local_remove_button = QPushButton(self.ctx.t("local_remove"))
        self.local_remove_button.setProperty("variant", "danger")
        self.license_button = QPushButton(self.ctx.t("local_licenses"))
        self.license_button.setProperty("variant", "ghost")
        local_buttons.addWidget(self.local_download_button)
        local_buttons.addWidget(self.local_remove_button)
        local_buttons.addStretch(1)
        local_buttons.addWidget(self.license_button)
        local_layout.addLayout(local_buttons)

        local_terms = QLabel(self.ctx.t("local_terms"))
        local_terms.setObjectName("Muted")
        local_terms.setWordWrap(True)
        local_layout.addWidget(local_terms)
        engine_layout.addWidget(local)

        api_form = QFormLayout()
        api_form.setSpacing(12)
        self.api_key = QLineEdit(self.ctx.settings.api_key)
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("sk-...")
        self.api_key.textChanged.connect(self._engine_changed)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        key_row.addWidget(self.api_key, 1)
        self.show_key = QPushButton("•••")
        self.show_key.setFixedWidth(52)
        self.show_key.setProperty("variant", "ghost")
        self.show_key.clicked.connect(self._toggle_key)
        key_row.addWidget(self.show_key)
        api_form.addRow(self.ctx.t("api_key"), key_row)

        self.api_model = QLineEdit(self.ctx.settings.api_model)
        api_form.addRow(self.ctx.t("api_model"), self.api_model)

        self.api_base = QLineEdit(self.ctx.settings.api_base_url)
        api_form.addRow(self.ctx.t("api_base"), self.api_base)

        key_hint = QLabel(self.ctx.t("api_key_hint"))
        key_hint.setObjectName("Muted")
        key_hint.setWordWrap(True)
        api_form.addRow("", key_hint)
        engine_layout.addLayout(api_form)

        self.api_test_button = QPushButton(self.ctx.t("api_test"))
        self.api_test_button.setProperty("variant", "ghost")
        test_row = QHBoxLayout()
        test_row.setSpacing(8)
        test_row.addWidget(self.api_test_button)
        test_row.addStretch(1)
        engine_layout.addLayout(test_row)

        self.api_test_result = QLabel("")
        self.api_test_result.setObjectName("Muted")
        self.api_test_result.setWordWrap(True)
        self.api_test_result.setVisible(False)
        engine_layout.addWidget(self.api_test_result)

        self.api_test_button.clicked.connect(self.test_api)
        for field in (self.api_key, self.api_model, self.api_base):
            field.textChanged.connect(self._clear_api_result)

        get_key = QPushButton("platform.openai.com/api-keys")
        get_key.setProperty("variant", "ghost")
        get_key.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://platform.openai.com/api-keys"))
        )
        engine_layout.addWidget(get_key, 0)
        layout.addWidget(engine)

        about = Card()
        about_layout = QVBoxLayout(about)
        about_layout.setContentsMargins(20, 16, 20, 16)
        about_layout.setSpacing(6)
        about_title = QLabel(self.ctx.t("about"))
        about_title.setObjectName("SectionTitle")
        about_text = QLabel(self.ctx.t("about_text"))
        about_text.setObjectName("Muted")
        about_text.setWordWrap(True)
        about_layout.addWidget(about_title)
        about_layout.addWidget(about_text)
        layout.addWidget(about)

        layout.addStretch(1)

        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        actions = QHBoxLayout()
        self.save_button = QPushButton(self.ctx.t("save_settings"))
        self.save_button.setProperty("variant", "primary")
        self.save_button.setMinimumHeight(40)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        actions.addWidget(self.save_button)
        actions.addWidget(self.status)
        actions.addStretch(1)
        root.addLayout(actions)
        self.save_button.clicked.connect(self.save)

        self.local_download_button.clicked.connect(self.download_local)
        self.local_remove_button.clicked.connect(self.remove_local)
        self.license_button.clicked.connect(self.show_licenses)

        if self.ctx.pending_message:
            self.status.setText(self.ctx.pending_message)
            self.ctx.pending_message = ""
        self._refresh_local_status()
        self._engine_changed()

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _select(box, value) -> None:
        index = box.findData(value)
        if index >= 0 and box.currentIndex() != index:
            box.blockSignals(True)
            box.setCurrentIndex(index)
            box.blockSignals(False)

    @staticmethod
    def _set_style(label: QLabel, name: str) -> None:
        label.setObjectName(name)
        label.style().unpolish(label)
        label.style().polish(label)

    def _engine_changed(self) -> None:
        engine = self.engine_box.currentData()
        if engine == "local":
            text = self.ctx.t("engine_local_hint")
            if self.language_box.currentData() == "sv":
                text += " " + self.ctx.t("local_language_warning")
        elif engine == "demo":
            text = self.ctx.t("engine_demo_hint")
        elif engine == "api":
            text = self.ctx.t("engine_api_hint")
            key = self.api_key.text().strip() or self.ctx.settings.resolved_key()
            if not key:
                text += " " + self.ctx.t("api_key_missing")
        else:
            text = self.ctx.t("engine_auto_hint")
        if hasattr(self, "engine_hint"):
            self.engine_hint.setText(text)

    def _refresh_local_status(self) -> None:
        status = local_ai.status()
        size = local_ai.total_label()
        if not status.server:
            self.local_status.setText(self.ctx.t("local_server_missing"))
            self._set_style(self.local_status, "ErrorText")
            self.local_download_button.setEnabled(False)
            self.local_remove_button.setEnabled(False)
        elif status.ready:
            self.local_status.setText(self.ctx.t("local_status_ready", size=size))
            self._set_style(self.local_status, "Muted")
            self.local_download_button.setText(self.ctx.t("local_redownload"))
            self.local_download_button.setEnabled(not self._downloading)
            self.local_remove_button.setEnabled(not self._downloading)
        else:
            self.local_status.setText(self.ctx.t("local_status_missing", size=size))
            self._set_style(self.local_status, "Muted")
            self.local_download_button.setText(self.ctx.t("local_download"))
            self.local_download_button.setEnabled(not self._downloading)
            self.local_remove_button.setEnabled(False)
        if not self._downloading:
            self.local_progress.setVisible(False)

    # ------------------------------------------------------------- downloads
    def download_local(self) -> None:
        if self._downloading or self.worker is not None:
            return
        if not local_ai.server_available():
            self.local_status.setText(self.ctx.t("local_server_missing"))
            self._set_style(self.local_status, "ErrorText")
            return
        self._downloading = True
        self.local_progress.setValue(0)
        self.local_progress.setVisible(True)
        self.local_status.setText(self.ctx.t("local_downloading", percent=0))
        self._set_style(self.local_status, "Muted")
        self.local_download_button.setEnabled(False)
        self.local_remove_button.setEnabled(False)
        self.worker = LocalDownloadWorker(self, self.ctx.settings.language)
        self.worker.progress.connect(self._on_download_progress)
        self.worker.done.connect(self._on_download_done)
        self.worker.failed.connect(self._on_download_failed)
        self.worker.start()

    def _on_download_progress(self, name: str, done: int, total: int) -> None:
        total_all = MODEL_SIZE + MMPROJ_SIZE
        if name == MODEL_FILE:
            base = 0
        elif name == MMPROJ_FILE:
            base = MODEL_SIZE
        else:
            base = total_all
        percent = min(100, max(0, int((base + done) * 100 / max(1, total_all))))
        self.local_progress.setValue(percent)
        self.local_status.setText(self.ctx.t("local_downloading", percent=percent))

    def _on_download_done(self) -> None:
        self.worker = None
        self._downloading = False
        self._refresh_local_status()
        self.local_status.setText(self.ctx.t("local_ready"))
        self._set_style(self.local_status, "Muted")
        self._engine_changed()

    def _on_download_failed(self, message: str) -> None:
        self.worker = None
        self._downloading = False
        self._refresh_local_status()
        self.local_status.setText(f"{self.ctx.t('local_failed')} {message}".strip())
        self._set_style(self.local_status, "ErrorText")

    def remove_local(self) -> None:
        if self._downloading or self.worker is not None or not local_ai.is_ready():
            return
        answer = QMessageBox.question(
            self,
            self.ctx.t("local_remove"),
            self.ctx.t("confirm_remove_local"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            local_ai.remove_model()
            self._refresh_local_status()
            self._engine_changed()

    def show_licenses(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(self.ctx.t("local_licenses"))
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(local_ai.license_text() or self.ctx.t("none"))
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    # --------------------------------------------------------------- api test
    def _clear_api_result(self) -> None:
        if hasattr(self, "api_test_result"):
            self.api_test_result.setText("")
            self.api_test_result.setVisible(False)

    def test_api(self) -> None:
        if self.api_worker is not None:
            return
        base = self.api_base.text().strip() or DEFAULT_API_BASE
        model = self.api_model.text().strip() or DEFAULT_API_MODEL
        key = self.api_key.text().strip() or self.ctx.settings.resolved_key()
        self.api_test_result.setVisible(True)
        self.api_test_result.setText(self.ctx.t("api_testing"))
        self._set_style(self.api_test_result, "Muted")
        self.api_test_button.setEnabled(False)
        worker = ApiCheckWorker(base, key, model, self.ctx.settings.language, self)
        worker.done.connect(self._on_api_test_done)
        worker.finished.connect(worker.deleteLater)
        self.api_worker = worker
        worker.start()

    def _api_fields_saved(self) -> bool:
        settings = self.ctx.settings
        return (
            self.api_key.text().strip() == settings.api_key.strip()
            and self.api_model.text().strip() == settings.api_model
            and self.api_base.text().strip() == settings.api_base_url
        )

    def _on_api_test_done(self, ok: bool, message: str) -> None:
        self.api_worker = None
        self.api_test_button.setEnabled(True)
        if ok and not self._api_fields_saved():
            message = f"{message} {self.ctx.t('api_test_save')}"
        self.api_test_result.setVisible(True)
        self.api_test_result.setText(message)
        self._set_style(self.api_test_result, "Muted" if ok else "ErrorText")

    # --------------------------------------------------------------- refresh
    def refresh(self) -> None:
        settings = self.ctx.settings
        self._select(self.language_box, settings.language)
        self._select(self.tone_box, settings.tone)
        self._select(self.engine_box, settings.engine)
        self.caption_count.setValue(settings.caption_count)
        self.hashtag_count.setValue(settings.hashtag_count)
        self.photographer.setChecked(settings.photographer_mode)
        self.api_key.setText(settings.api_key)
        self.api_model.setText(settings.api_model)
        self.api_base.setText(settings.api_base_url)
        self._refresh_local_status()
        self._engine_changed()

    def _toggle_key(self) -> None:
        visible = self.api_key.echoMode() == QLineEdit.Normal
        self.api_key.setEchoMode(QLineEdit.Password if visible else QLineEdit.Normal)
        self.show_key.setText("•••" if visible else "👁")

    def save(self) -> None:
        settings = self.ctx.settings
        previous_language = settings.language
        settings.language = self.language_box.currentData()
        settings.tone = self.tone_box.currentData()
        settings.caption_count = int(self.caption_count.value())
        settings.hashtag_count = int(self.hashtag_count.value())
        settings.photographer_mode = self.photographer.isChecked()
        settings.engine = self.engine_box.currentData() or "auto"
        settings.use_api = settings.engine != "demo"
        settings.api_key = self.api_key.text().strip()
        settings.api_model = self.api_model.text().strip() or DEFAULT_API_MODEL
        settings.api_base_url = self.api_base.text().strip() or DEFAULT_API_BASE
        message = self.ctx.t("settings_saved")
        if settings.engine == "local" and not local_ai.is_ready():
            message += " " + self.ctx.t("local_not_ready")
        self.ctx.pending_message = message
        self.ctx.save()
        if self.ctx.settings.language == previous_language:
            self.status.setText(message)
            self.status.setObjectName("Muted")
            self.ctx.pending_message = ""
        self._refresh_local_status()
        self._engine_changed()
