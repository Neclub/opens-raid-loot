"""Main window for Opens Raid Loot."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QObject, QThread, Qt, Signal
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QCalendarWidget,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.attendance import RosterFile, find_rosters_for_date
from app.core.config import AppConfig, load_config, save_config
from app.core.discord_upload import build_upload_items, upload_items
from app.core.log_parser import ScanResult, scan_log_for_day


class ScanWorker(QObject):
    progress = Signal(float, str)
    finished = Signal(object, list)  # ScanResult, list[RosterFile]
    failed = Signal(str)

    def __init__(self, log_path: str, attendance_folder: str, target: date) -> None:
        super().__init__()
        self.log_path = log_path
        self.attendance_folder = attendance_folder
        self.target = target

    def run(self) -> None:
        try:
            result = scan_log_for_day(
                self.log_path,
                self.target,
                progress=lambda pct, msg: self.progress.emit(pct, msg),
            )
            rosters = find_rosters_for_date(self.attendance_folder, self.target)
            self.finished.emit(result, rosters)
        except Exception as exc:  # noqa: BLE001 - surface any scan failure to UI
            self.failed.emit(str(exc))


class UploadWorker(QObject):
    progress = Signal(float, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, webhook: str, items) -> None:
        super().__init__()
        self.webhook = webhook
        self.items = items

    def run(self) -> None:
        try:
            result = upload_items(
                self.webhook,
                self.items,
                progress=lambda pct, msg: self.progress.emit(pct, msg),
            )
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class WebhookDialog(QDialog):
    def __init__(self, current_url: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Discord Webhook")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.url_edit = QLineEdit(current_url)
        self.url_edit.setPlaceholderText("https://discord.com/api/webhooks/…")
        self.url_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Webhook URL", self.url_edit)
        layout.addLayout(form)

        hint = QLabel("Stored locally in config.json. Shown only in this dialog.")
        hint.setStyleSheet("color: #8aa4bd;")
        layout.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        show_btn = buttons.addButton("Show", QDialogButtonBox.ButtonRole.ActionRole)
        show_btn.clicked.connect(self._toggle_visibility)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _toggle_visibility(self) -> None:
        if self.url_edit.echoMode() == QLineEdit.EchoMode.Password:
            self.url_edit.setEchoMode(QLineEdit.EchoMode.Normal)
        else:
            self.url_edit.setEchoMode(QLineEdit.EchoMode.Password)

    def webhook_url(self) -> str:
        return self.url_edit.text().strip()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Opens Raid Loot")
        self.resize(1180, 760)

        self.config = load_config()
        self.scan_result: ScanResult | None = None
        self.rosters: list[RosterFile] = []
        self._worker_thread: QThread | None = None
        self._worker: QObject | None = None

        self._build_menu()
        self._build_ui()
        self._apply_config_to_fields()
        self._update_webhook_chip()
        self._set_busy(False)
        self.statusBar().showMessage("Ready")

    def _build_menu(self) -> None:
        settings_menu = self.menuBar().addMenu("&Settings")
        webhook_action = QAction("Discord Webhook…", self)
        webhook_action.triggered.connect(self._edit_webhook)
        settings_menu.addAction(webhook_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction("About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("centralRoot")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 12)
        outer.setSpacing(12)

        outer.addWidget(self._build_hero())

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_left_panel())
        splitter.addWidget(self._build_right_panel())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([360, 800])
        outer.addWidget(splitter, stretch=1)

        outer.addWidget(self._build_action_row())

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        outer.addWidget(self.progress)

        status = QStatusBar()
        self.setStatusBar(status)

    def _build_hero(self) -> QFrame:
        banner = QFrame()
        banner.setObjectName("heroBanner")
        layout = QHBoxLayout(banner)
        layout.setContentsMargins(18, 14, 18, 14)

        text_col = QVBoxLayout()
        title = QLabel("OPENS RAID LOOT")
        title.setObjectName("brandTitle")
        subtitle = QLabel("EQ LOG EXTRACTOR  ·  RAID CHAT  ·  LOOT  ·  ATTENDANCE")
        subtitle.setObjectName("brandSubtitle")
        text_col.addWidget(title)
        text_col.addWidget(subtitle)
        layout.addLayout(text_col, stretch=1)

        self.webhook_chip = QLabel("Webhook not set")
        self.webhook_chip.setObjectName("statusChip")
        self.webhook_chip.setProperty("ok", False)
        layout.addWidget(self.webhook_chip, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return banner

    def _build_left_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        date_label = QLabel("RAID DATE")
        date_label.setObjectName("sectionLabel")
        layout.addWidget(date_label)

        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.setSelectedDate(QDate.currentDate())
        layout.addWidget(self.calendar)

        path_label = QLabel("SOURCES")
        path_label.setObjectName("sectionLabel")
        layout.addWidget(path_label)

        layout.addWidget(QLabel("EverQuest character log"))
        log_row = QHBoxLayout()
        self.log_path_edit = QLineEdit()
        self.log_path_edit.setPlaceholderText("eqlog_Character_server.txt")
        browse_log = QPushButton("Browse…")
        browse_log.setObjectName("accentButton")
        browse_log.clicked.connect(self._browse_log)
        log_row.addWidget(self.log_path_edit, stretch=1)
        log_row.addWidget(browse_log)
        layout.addLayout(log_row)

        layout.addWidget(QLabel("Attendance folder"))
        att_row = QHBoxLayout()
        self.attendance_edit = QLineEdit()
        self.attendance_edit.setPlaceholderText("Folder with RaidRoster_*.txt files")
        browse_att = QPushButton("Browse…")
        browse_att.setObjectName("accentButton")
        browse_att.clicked.connect(self._browse_attendance)
        att_row.addWidget(self.attendance_edit, stretch=1)
        att_row.addWidget(browse_att)
        layout.addLayout(att_row)

        layout.addStretch(1)
        return panel

    def _build_right_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        metrics = QHBoxLayout()
        self.metric_raid = self._metric_block("0", "RAID LINES")
        self.metric_loot = self._metric_block("0", "LOOT LINES")
        self.metric_roster = self._metric_block("0", "ROSTERS")
        self.metric_window = self._metric_block("—", "RAID WINDOW")
        metrics.addWidget(self.metric_raid)
        metrics.addWidget(self.metric_loot)
        metrics.addWidget(self.metric_roster)
        metrics.addWidget(self.metric_window)
        layout.addLayout(metrics)

        self.summary_label = QLabel("Scan a date to preview raid chat, loot, and attendance.")
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet("color: #8aa4bd;")
        layout.addWidget(self.summary_label)

        self.tabs = QTabWidget()
        mono = QFont("Cascadia Mono")
        if not mono.exactMatch():
            mono = QFont("Consolas")
        mono.setPointSize(11)
        self._preview_font = mono

        self.raid_preview = QPlainTextEdit()
        self.raid_preview.setReadOnly(True)
        self.raid_preview.setUndoRedoEnabled(False)
        self.raid_preview.setFont(mono)
        self.loot_preview = QPlainTextEdit()
        self.loot_preview.setReadOnly(True)
        self.loot_preview.setUndoRedoEnabled(False)
        self.loot_preview.setFont(mono)

        attendance_page = QWidget()
        att_layout = QHBoxLayout(attendance_page)
        att_layout.setContentsMargins(0, 0, 0, 0)
        self.roster_list = QListWidget()
        self.roster_list.currentRowChanged.connect(self._show_roster_preview)
        self.roster_preview = QPlainTextEdit()
        self.roster_preview.setReadOnly(True)
        self.roster_preview.setUndoRedoEnabled(False)
        self.roster_preview.setFont(mono)
        att_layout.addWidget(self.roster_list, stretch=1)
        att_layout.addWidget(self.roster_preview, stretch=2)

        self.tabs.addTab(self.raid_preview, "Raid Chat")
        self.tabs.addTab(self.loot_preview, "Looted")
        self.tabs.addTab(attendance_page, "Attendance")
        layout.addWidget(self.tabs, stretch=1)
        return panel

    def _metric_block(self, value: str, caption: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("panel")
        col = QVBoxLayout(frame)
        col.setContentsMargins(10, 8, 10, 8)
        value_label = QLabel(value)
        value_label.setObjectName("metricValue")
        caption_label = QLabel(caption)
        caption_label.setObjectName("metricCaption")
        col.addWidget(value_label)
        col.addWidget(caption_label)
        frame.value_label = value_label  # type: ignore[attr-defined]
        return frame

    def _build_action_row(self) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)

        self.scan_btn = QPushButton("Scan Logs")
        self.scan_btn.setObjectName("accentButton")
        self.scan_btn.clicked.connect(self._start_scan)

        self.upload_btn = QPushButton("Upload to Discord")
        self.upload_btn.setObjectName("primaryButton")
        self.upload_btn.clicked.connect(self._start_upload)

        layout.addWidget(self.scan_btn)
        layout.addStretch(1)
        layout.addWidget(self.upload_btn)
        return row

    def _apply_config_to_fields(self) -> None:
        self.log_path_edit.setText(self.config.eq_log_path)
        self.attendance_edit.setText(self.config.attendance_folder)

    def _persist_paths(self) -> None:
        self.config.eq_log_path = self.log_path_edit.text().strip()
        self.config.attendance_folder = self.attendance_edit.text().strip()
        save_config(self.config)

    def _update_webhook_chip(self) -> None:
        ok = self.config.webhook_configured
        self.webhook_chip.setText("Webhook set" if ok else "Webhook not set")
        self.webhook_chip.setProperty("ok", ok)
        self.webhook_chip.style().unpolish(self.webhook_chip)
        self.webhook_chip.style().polish(self.webhook_chip)

    def _selected_date(self) -> date:
        qd = self.calendar.selectedDate()
        return date(qd.year(), qd.month(), qd.day())

    def _browse_log(self) -> None:
        start = self.log_path_edit.text().strip() or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select EverQuest character log",
            start,
            "Text logs (*.txt);;All files (*.*)",
        )
        if path:
            self.log_path_edit.setText(path)
            self._persist_paths()

    def _browse_attendance(self) -> None:
        start = self.attendance_edit.text().strip() or str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "Select attendance folder", start)
        if path:
            self.attendance_edit.setText(path)
            self._persist_paths()

    def _edit_webhook(self) -> None:
        dialog = WebhookDialog(self.config.discord_webhook, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.config.discord_webhook = dialog.webhook_url()
            save_config(self.config)
            self._update_webhook_chip()
            self.statusBar().showMessage("Discord webhook saved")

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            "About Opens Raid Loot",
            "Opens Raid Loot 1.0.0\n\n"
            "Extracts raid chat and loot from large EverQuest logs,\n"
            "collects same-day attendance rosters, and uploads them to Discord.",
        )

    def _set_busy(self, busy: bool) -> None:
        self.scan_btn.setEnabled(not busy)
        self.upload_btn.setEnabled(not busy and self._can_upload())
        self.calendar.setEnabled(not busy)
        self.log_path_edit.setEnabled(not busy)
        self.attendance_edit.setEnabled(not busy)

    def _can_upload(self) -> bool:
        if not self.config.webhook_configured:
            return False
        if self.scan_result is None:
            return False
        return bool(self.scan_result.raid_lines or self.rosters)

    def _start_scan(self) -> None:
        self._persist_paths()
        log_path = self.config.eq_log_path
        attendance = self.config.attendance_folder
        if not log_path:
            QMessageBox.warning(self, "Missing log", "Select an EverQuest character log file.")
            return
        if not Path(log_path).is_file():
            QMessageBox.warning(self, "Missing log", f"Log file not found:\n{log_path}")
            return
        if not attendance:
            QMessageBox.warning(self, "Missing folder", "Select the attendance roster folder.")
            return
        if not Path(attendance).is_dir():
            QMessageBox.warning(self, "Missing folder", f"Folder not found:\n{attendance}")
            return

        self._set_busy(True)
        self.progress.setValue(0)
        target = self._selected_date()
        self.statusBar().showMessage(f"Scanning {target.isoformat()}…")

        thread = QThread(self)
        worker = ScanWorker(log_path, attendance, target)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_scan_finished)
        worker.failed.connect(self._on_scan_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._worker_thread = thread
        self._worker = worker
        thread.start()

    def _on_progress(self, pct: float, message: str) -> None:
        self.progress.setValue(int(max(0.0, min(1.0, pct)) * 100))
        self.statusBar().showMessage(message)

    def _on_scan_finished(self, result: ScanResult, rosters: list) -> None:
        self.scan_result = result
        self.rosters = list(rosters)
        self._populate_previews()
        self.progress.setValue(100)
        self.statusBar().showMessage(result.message or "Scan complete")
        self._set_busy(False)

    def _on_scan_failed(self, message: str) -> None:
        self.progress.setValue(0)
        self.statusBar().showMessage("Scan failed")
        self._set_busy(False)
        QMessageBox.critical(self, "Scan failed", message)

    def _populate_previews(self) -> None:
        result = self.scan_result or ScanResult()
        self.raid_preview.setPlainText("\n".join(result.raid_lines))
        self.loot_preview.setPlainText("\n".join(result.loot_lines))

        self.roster_list.clear()
        self.roster_preview.clear()
        for roster in self.rosters:
            self.roster_list.addItem(roster.name)
        if self.rosters:
            self.roster_list.setCurrentRow(0)

        self.metric_raid.value_label.setText(str(len(result.raid_lines)))  # type: ignore[attr-defined]
        self.metric_loot.value_label.setText(str(len(result.loot_lines)))  # type: ignore[attr-defined]
        self.metric_roster.value_label.setText(str(len(self.rosters)))  # type: ignore[attr-defined]
        if result.raid_start and result.raid_end:
            window = (
                f"{result.raid_start.strftime('%H:%M:%S')}–"
                f"{result.raid_end.strftime('%H:%M:%S')}"
            )
        else:
            window = "—"
        self.metric_window.value_label.setText(window)  # type: ignore[attr-defined]
        self.summary_label.setText(result.message or "Scan complete.")

    def _show_roster_preview(self, row: int) -> None:
        if row < 0 or row >= len(self.rosters):
            self.roster_preview.clear()
            return
        try:
            self.roster_preview.setPlainText(self.rosters[row].read_text())
        except OSError as exc:
            self.roster_preview.setPlainText(f"Could not read file:\n{exc}")

    def _start_upload(self) -> None:
        if not self.config.webhook_configured:
            QMessageBox.warning(
                self,
                "Webhook required",
                "Set a Discord webhook under Settings → Discord Webhook…",
            )
            return
        if self.scan_result is None:
            QMessageBox.warning(self, "Nothing to upload", "Scan logs first.")
            return
        if not self.scan_result.raid_lines and not self.rosters:
            QMessageBox.warning(self, "Nothing to upload", "No raid chat or rosters to send.")
            return

        target = self._selected_date()
        try:
            items = build_upload_items(
                target,
                self.scan_result.raid_lines,
                self.scan_result.loot_lines,
                [r.path for r in self.rosters],
            )
        except OSError as exc:
            QMessageBox.critical(self, "Upload failed", str(exc))
            return

        self._set_busy(True)
        self.progress.setValue(0)
        self.statusBar().showMessage("Uploading to Discord…")

        thread = QThread(self)
        worker = UploadWorker(self.config.discord_webhook, items)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_upload_finished)
        worker.failed.connect(self._on_upload_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._worker_thread = thread
        self._worker = worker
        thread.start()

    def _on_upload_finished(self, result) -> None:
        self._set_busy(False)
        if not result.ok:
            self.progress.setValue(0)
            self.statusBar().showMessage("Upload failed")
            QMessageBox.critical(self, "Upload failed", result.message)
            return

        self._clear_extracted_memory()
        self.progress.setValue(100)
        self.statusBar().showMessage("Files have been sent to Discord.")
        QMessageBox.information(
            self,
            "Sent",
            "The files have been sent to Discord.\nExtracted data has been cleared from memory.",
        )

    def _on_upload_failed(self, message: str) -> None:
        self.progress.setValue(0)
        self.statusBar().showMessage("Upload failed")
        self._set_busy(False)
        QMessageBox.critical(self, "Upload failed", message)

    def _clear_extracted_memory(self) -> None:
        self.scan_result = None
        self.rosters = []
        self.raid_preview.clear()
        self.loot_preview.clear()
        self.roster_list.clear()
        self.roster_preview.clear()
        self.metric_raid.value_label.setText("0")  # type: ignore[attr-defined]
        self.metric_loot.value_label.setText("0")  # type: ignore[attr-defined]
        self.metric_roster.value_label.setText("0")  # type: ignore[attr-defined]
        self.metric_window.value_label.setText("—")  # type: ignore[attr-defined]
        self.summary_label.setText("Files have been sent. Memory cleared.")
        self.upload_btn.setEnabled(False)
