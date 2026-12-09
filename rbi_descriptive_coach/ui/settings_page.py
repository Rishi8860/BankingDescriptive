from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rbi_descriptive_coach.config import DEFAULT_MODEL, MODEL_CHOICES, STRICTNESS_LEVELS, app_data_dir
from rbi_descriptive_coach.services.keyring_service import ApiKeyStore
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.widgets import LoadingButton


class SettingsPage(QWidget):
    settings_saved = Signal()
    test_requested = Signal(str, str)

    def __init__(self, repo: Repository, key_store: ApiKeyStore, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.key_store = key_store

        title = QLabel("Settings")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Configure Gemini and your evaluation preferences. The key is stored in your operating system credential manager, not in the database.")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")

        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("Paste your Gemini API key")
        if self.key_store.exists():
            self.api_key_input.setPlaceholderText("A key is already saved — paste a new key only if replacing it")

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.addItems(MODEL_CHOICES)
        self.model_combo.setCurrentText(self.repo.get_setting("gemini_model", DEFAULT_MODEL) or DEFAULT_MODEL)

        self.strictness_combo = QComboBox()
        self.strictness_combo.addItems(STRICTNESS_LEVELS)
        self.strictness_combo.setCurrentText(self.repo.get_setting("strictness", "Strict RBI examiner") or "Strict RBI examiner")

        form = QFormLayout()
        form.addRow("Gemini API key", self.api_key_input)
        form.addRow("Gemini model", self.model_combo)
        form.addRow("Evaluation strictness", self.strictness_combo)

        self.save_button = LoadingButton("Save settings")
        self.save_button.setObjectName("primaryAction")
        self.test_button = LoadingButton("Test Gemini connection")
        self.test_button.setObjectName("secondaryAction")
        self.delete_button = QPushButton("Delete saved key")
        self.delete_button.setObjectName("dangerButton")
        for button in (self.save_button, self.test_button, self.delete_button):
            button.setMinimumHeight(40)
        buttons = QHBoxLayout()
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.test_button)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("muted")

        data_label = QLabel(f"Local data folder: {app_data_dir()}")
        data_label.setObjectName("muted")
        data_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(12)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.status_label)
        layout.addSpacing(20)
        layout.addWidget(data_label)
        layout.addStretch(1)

        self.save_button.clicked.connect(self.save_settings)
        self.test_button.clicked.connect(self.request_test)
        self.delete_button.clicked.connect(self.delete_key)

    def save_settings(self) -> None:
        if self.save_button.is_loading():
            return
        self.save_button.start_loading("Saving")
        try:
            api_key = self.api_key_input.text().strip()
            if api_key:
                self.key_store.save(api_key)
                self.api_key_input.clear()
            self.repo.set_setting("gemini_model", self.model_combo.currentText().strip() or DEFAULT_MODEL)
            self.repo.set_setting("strictness", self.strictness_combo.currentText())
            self.status_label.setText("Settings saved.")
            self.settings_saved.emit()
        except Exception as exc:
            QMessageBox.critical(self, "Could not save settings", str(exc))
        finally:
            self.save_button.stop_loading("Save settings")

    def request_test(self) -> None:
        if self.test_button.is_loading():
            return
        key = self.api_key_input.text().strip() or self.key_store.get() or ""
        if not key:
            QMessageBox.information(self, "No key available", "Enter or save a Gemini API key first.")
            return
        self.test_button.start_loading("Testing")
        self.test_requested.emit(key, self.model_combo.currentText().strip() or DEFAULT_MODEL)

    def delete_key(self) -> None:
        confirm = QMessageBox.question(self, "Delete API key", "Remove the saved Gemini key from this device?")
        if confirm == QMessageBox.StandardButton.Yes:
            self.key_store.delete()
            self.status_label.setText("Saved key deleted.")
            self.settings_saved.emit()

    def set_status_message(self, message: str) -> None:
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #64748b;")

    def set_test_status(self, ok: bool, message: str) -> None:
        self.test_button.stop_loading("Test Gemini connection")
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #15803d;" if ok else "color: #b91c1c;")
