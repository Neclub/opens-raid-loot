"""Main window for Opens Raid Loot."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QByteArray, QDate, QObject, QThread, Qt, Signal
from PySide6.QtGui import QAction, QCloseEvent, QColor, QFont, QTextCharFormat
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

from app import __version__
from app.core.attendance import RosterFile, find_rosters_for_date, format_roster_table
from app.core.config import load_config, save_config
from app.core.discord_upload import (
    build_upload_items,
    looks_like_discord_webhook,
    upload_items,
)
from app.core.log_parser import ScanResult, scan_log_for_day
from app.core.updater import UpdateInfo, check_for_update, download_update, launch_installer


class WorkCancelled(Exception):
    """Raised inside a worker when the user closes the window mid-task."""


class _BaseWorker(QObject):
    progress = Signal(float, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def _report(self, pct: float, message: str) -> None:
        if self._cancelled:
            raise WorkCancelled()
        self.progress.emit(pct, message)


class ScanWorker(_BaseWorker):
    def __init__(self, log_path: str, attendance_folder: str, target: date) -> None:
        super().__init__()
        self.log_path = log_path
        self.attendance_folder = attendance_folder
        self.target = target

    def run(self) -> None:
        try:
            result = scan_log_for_day(self.log_path, self.target, progress=self._report)
            rosters = find_rosters_for_date(self.attendance_folder, self.target)
            self.finished.emit((result, rosters))
        except Exception as exc:  # noqa: BLE001 - surface any scan failure to UI
            self.failed.emit(str(exc))


class UploadWorker(_BaseWorker):
    def __init__(self, webhook: str, items) -> None:
        super().__init__()
        self.webhook = webhook
        self.items = items

    def run(self) -> None:
        try:
            result = upload_items(self.webhook, self.items, progress=self._report)
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class UpdateCheckWorker(_BaseWorker):
    def run(self) -> None:
        try:
            info = check_for_update(__version__)
        except Exception:  # noqa: BLE001 - offline / GitHub down: stay quiet
            info = None
        self.finished.emit(info)


class UpdateDownloadWorker(_BaseWorker):
    def __init__(self, info: UpdateInfo) -> None:
        super().__init__()
        self.info = info

    def run(self) -> None:
        try:
            path = download_update(self.info, progress=self._report)
            self.finished.emit(path)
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
        hint.setObjectName("mutedLabel")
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

    def accept(self) -> None:
        url = self.webhook_url()
        if url and not looks_like_discord_webhook(url):
            answer = QMessageBox.question(
                self,
                "Check webhook URL",
                "This does not look like a Discord webhook URL\n"
                "(https://discord.com/api/webhooks/…).\n\nSave it anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        super().accept()

    def webhook_url(self) -> str:
        return self.url_edit.text().strip()


class MetricBlock(QFrame):
    """A small panel showing one big number with a caption underneath."""

    def __init__(self, value: str, caption: str) -> None:
        super().__init__()
        self.setObjectName("panel")
        col = QVBoxLayout(self)
        col.setContentsMargins(10, 8, 10, 8)
        self._value_label = QLabel(value)
        self._value_label.setObjectName("metricValue")
        caption_label = QLabel(caption)
        caption_label.setObjectName("metricCaption")
        col.addWidget(self._value_label)
        col.addWidget(caption_label)

    def set_value(self, value: str) -> None:
        self._value_label.setText(value)


def _make_preview(font: QFont) -> QPlainTextEdit:
    """A read-only monospace text box used for the preview tabs."""
    box = QPlainTextEdit()
    box.setReadOnly(True)
    box.setUndoRedoEnabled(False)
    box.setFont(font)
    return box


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Opens Raid Loot")
        self.resize(1180, 760)

        self.config = load_config()
        self.scan_result: ScanResult | None = None
        self.rosters: list[RosterFile] = []
        self._worker_thread: QThread | None = None
        self._worker: _BaseWorker | None = None
        self._update_thread: QThread | None = None
        self._update_worker: UpdateCheckWorker | None = None
        self._busy = False
        self._closing = False

        self._build_menu()
        self._build_ui()
        self._apply_config_to_fields()
        self._restore_layout()
        self._update_webhook_chip()
        self._set_busy(False)
        self.statusBar().showMessage("Ready")

    # ----- building the UI -------------------------------------------------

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

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self._build_left_panel())
        self.splitter.addWidget(self._build_right_panel())
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([360, 800])
        outer.addWidget(self.splitter, stretch=1)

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
        self._highlighted_date: QDate | None = None
        self.calendar.selectionChanged.connect(self._highlight_selected_day)
        self.calendar.setSelectedDate(QDate.currentDate())
        self._highlight_selected_day()
        layout.addWidget(self.calendar)

        path_label = QLabel("SOURCES")
        path_label.setObjectName("sectionLabel")
        layout.addWidget(path_label)

        layout.addWidget(QLabel("EverQuest character log"))
        log_row = QHBoxLayout()
        self.log_path_edit = QLineEdit()
        self.log_path_edit.setPlaceholderText("eqlog_Character_server.txt")
        self.log_path_edit.editingFinished.connect(self._persist_paths)
        self.browse_log_btn = QPushButton("Browse…")
        self.browse_log_btn.setObjectName("accentButton")
        self.browse_log_btn.clicked.connect(self._browse_log)
        log_row.addWidget(self.log_path_edit, stretch=1)
        log_row.addWidget(self.browse_log_btn)
        layout.addLayout(log_row)

        layout.addWidget(QLabel("Attendance folder"))
        att_row = QHBoxLayout()
        self.attendance_edit = QLineEdit()
        self.attendance_edit.setPlaceholderText("Folder with RaidRoster_*.txt files")
        self.attendance_edit.editingFinished.connect(self._persist_paths)
        self.browse_att_btn = QPushButton("Browse…")
        self.browse_att_btn.setObjectName("accentButton")
        self.browse_att_btn.clicked.connect(self._browse_attendance)
        att_row.addWidget(self.attendance_edit, stretch=1)
        att_row.addWidget(self.browse_att_btn)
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
        self.metric_raid = MetricBlock("0", "RAID LINES")
        self.metric_loot = MetricBlock("0", "LOOT LINES")
        self.metric_roster = MetricBlock("0", "ROSTERS")
        self.metric_window = MetricBlock("—", "RAID WINDOW")
        metrics.addWidget(self.metric_raid)
        metrics.addWidget(self.metric_loot)
        metrics.addWidget(self.metric_roster)
        metrics.addWidget(self.metric_window)
        layout.addLayout(metrics)

        self.summary_label = QLabel("Scan a date to preview raid chat, loot, and attendance.")
        self.summary_label.setObjectName("mutedLabel")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.tabs = QTabWidget()
        mono = QFont("Cascadia Mono")
        if not mono.exactMatch():
            mono = QFont("Consolas")
        mono.setPointSize(11)

        self.raid_preview = _make_preview(mono)
        self.loot_preview = _make_preview(mono)

        attendance_page = QWidget()
        att_layout = QHBoxLayout(attendance_page)
        att_layout.setContentsMargins(0, 0, 0, 0)
        self.roster_list = QListWidget()
        self.roster_list.currentRowChanged.connect(self._show_roster_preview)
        self.roster_preview = _make_preview(mono)
        att_layout.addWidget(self.roster_list, stretch=1)
        att_layout.addWidget(self.roster_preview, stretch=2)

        self.tabs.addTab(self.raid_preview, "Raid Chat")
        self.tabs.addTab(self.loot_preview, "Looted")
        self.tabs.addTab(attendance_page, "Attendance")
        layout.addWidget(self.tabs, stretch=1)
        return panel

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

    # ----- settings and layout ---------------------------------------------

    def _apply_config_to_fields(self) -> None:
        self.log_path_edit.setText(self.config.eq_log_path)
        self.attendance_edit.setText(self.config.attendance_folder)

    def _persist_paths(self) -> None:
        self.config.eq_log_path = self.log_path_edit.text().strip()
        self.config.attendance_folder = self.attendance_edit.text().strip()
        save_config(self.config)

    def _restore_layout(self) -> None:
        if self.config.window_geometry:
            data = QByteArray.fromBase64(self.config.window_geometry.encode("ascii", "ignore"))
            self.restoreGeometry(data)
        sizes = self.config.splitter_sizes
        if len(sizes) == 2 and sum(sizes) > 0:
            self.splitter.setSizes(sizes)

    def _save_layout(self) -> None:
        self.config.window_geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        self.config.splitter_sizes = list(self.splitter.sizes())

    def _update_webhook_chip(self) -> None:
        ok = self.config.webhook_configured
        self.webhook_chip.setText("Webhook set" if ok else "Webhook not set")
        self.webhook_chip.setProperty("ok", ok)
        self.webhook_chip.style().unpolish(self.webhook_chip)
        self.webhook_chip.style().polish(self.webhook_chip)

    def _highlight_selected_day(self) -> None:
        # Per-date formats override the red weekend text, which is unreadable on the orange highlight.
        if self._highlighted_date is not None:
            self.calendar.setDateTextFormat(self._highlighted_date, QTextCharFormat())
        selected = self.calendar.selectedDate()
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#1a1005"))
        fmt.setFontWeight(QFont.Weight.Bold)
        self.calendar.setDateTextFormat(selected, fmt)
        self._highlighted_date = selected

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
            self._set_busy(self._busy)
            self.statusBar().showMessage("Discord webhook saved")

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            "About Opens Raid Loot",
            f"Opens Raid Loot {__version__}\n\n"
            "Extracts raid chat and loot from large EverQuest logs,\n"
            "collects same-day attendance rosters, and uploads them to Discord.",
        )

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.scan_btn.setEnabled(not busy)
        self.upload_btn.setEnabled(not busy and self._can_upload())
        self.calendar.setEnabled(not busy)
        self.log_path_edit.setEnabled(not busy)
        self.attendance_edit.setEnabled(not busy)
        self.browse_log_btn.setEnabled(not busy)
        self.browse_att_btn.setEnabled(not busy)

    def _can_upload(self) -> bool:
        if not self.config.webhook_configured:
            return False
        if self.scan_result is None:
            return False
        return bool(self.scan_result.raid_lines or self.rosters)

    # ----- background work -------------------------------------------------

    def _run_worker(
        self,
        worker: _BaseWorker,
        on_finished: Callable[..., None],
        on_failed: Callable[[str], None],
    ) -> None:
        """Run a scan/upload/download worker; the window counts as busy meanwhile."""
        thread = self._start_thread(worker, on_finished, on_failed)
        thread.finished.connect(lambda t=thread: self._forget_worker(t))
        self._worker_thread = thread
        self._worker = worker
        thread.start()

    def _start_thread(
        self,
        worker: _BaseWorker,
        on_finished: Callable[..., None],
        on_failed: Callable[[str], None],
    ) -> QThread:
        """Create (but do not start) a thread for ``worker`` with the slots wired up."""
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(on_finished)
        worker.failed.connect(on_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        return thread

    def _forget_worker(self, thread: QThread) -> None:
        # Only clear if a newer worker has not already replaced this one.
        if self._worker_thread is thread:
            self._worker_thread = None
            self._worker = None

    def _on_progress(self, pct: float, message: str) -> None:
        if self._closing:
            return
        self.progress.setValue(int(max(0.0, min(1.0, pct)) * 100))
        self.statusBar().showMessage(message)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        if self._busy and self._worker_thread is not None:
            answer = QMessageBox.question(
                self,
                "Task still running",
                "A scan or upload is still running.\n"
                "Closing now will stop it (some files may already have been sent).\n\n"
                "Close anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._closing = True
            if self._worker is not None:
                self._worker.cancel()
            thread = self._worker_thread
            if thread is not None:
                thread.quit()
                thread.wait()
        if self._update_thread is not None:
            # The GitHub check has a short network timeout; let it finish.
            self._update_thread.wait()
        self._closing = True
        self._save_layout()
        self._persist_paths()
        event.accept()

    # ----- updates ---------------------------------------------------------

    def start_update_check(self) -> None:
        """Ask GitHub for a newer release in the background (silent if none)."""
        if self._update_thread is not None:
            return
        worker = UpdateCheckWorker()
        thread = self._start_thread(worker, self._on_update_checked, lambda _msg: None)
        thread.finished.connect(self._forget_update_thread)
        self._update_thread = thread
        # Keep a Python reference, or the worker is garbage-collected before it runs.
        self._update_worker = worker
        thread.start()

    def _forget_update_thread(self) -> None:
        self._update_thread = None
        self._update_worker = None

    def _on_update_checked(self, info: UpdateInfo | None) -> None:
        # Skip the prompt mid-scan/upload; it will be offered on the next launch.
        if info is None or self._closing or self._busy:
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("Update available")
        box.setText(
            f"Opens Raid Loot {info.version} is available (you have {__version__}).\n\n"
            "Download and install it now?"
        )
        if info.notes:
            box.setDetailedText(info.notes)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.Yes)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return

        self._set_busy(True)
        self.progress.setValue(0)
        self.statusBar().showMessage(f"Downloading update {info.version}…")
        worker = UpdateDownloadWorker(info)
        self._run_worker(worker, self._on_update_downloaded, self._on_update_failed)

    def _on_update_downloaded(self, installer: Path) -> None:
        if self._closing:
            return
        self.progress.setValue(100)
        try:
            launch_installer(installer)
        except OSError as exc:
            self._set_busy(False)
            QMessageBox.critical(self, "Update failed", f"Could not start the installer:\n{exc}")
            return
        self.statusBar().showMessage("Installing update…")
        self._set_busy(False)
        self.close()

    def _on_update_failed(self, message: str) -> None:
        if self._closing:
            return
        self.progress.setValue(0)
        self.statusBar().showMessage("Update download failed")
        self._set_busy(False)
        QMessageBox.warning(self, "Update failed", f"The update could not be downloaded:\n{message}")

    # ----- scan ------------------------------------------------------------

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

        worker = ScanWorker(log_path, attendance, target)
        self._run_worker(worker, self._on_scan_finished, self._on_scan_failed)

    def _on_scan_finished(self, payload: tuple[ScanResult, list[RosterFile]]) -> None:
        if self._closing:
            return
        result, rosters = payload
        self.scan_result = result
        self.rosters = list(rosters)
        self._populate_previews()
        self.progress.setValue(100)
        self.statusBar().showMessage(result.message or "Scan complete")
        self._set_busy(False)

    def _on_scan_failed(self, message: str) -> None:
        if self._closing:
            return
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

        self.metric_raid.set_value(str(len(result.raid_lines)))
        self.metric_loot.set_value(str(len(result.loot_lines)))
        self.metric_roster.set_value(str(len(self.rosters)))
        if result.raid_start and result.raid_end:
            window = (
                f"{result.raid_start.strftime('%H:%M:%S')}–"
                f"{result.raid_end.strftime('%H:%M:%S')}"
            )
        else:
            window = "—"
        self.metric_window.set_value(window)
        self.summary_label.setText(result.message or "Scan complete.")

    def _show_roster_preview(self, row: int) -> None:
        if row < 0 or row >= len(self.rosters):
            self.roster_preview.clear()
            return
        try:
            self.roster_preview.setPlainText(format_roster_table(self.rosters[row].read_text()))
        except OSError as exc:
            self.roster_preview.setPlainText(f"Could not read file:\n{exc}")

    # ----- upload ----------------------------------------------------------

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

        worker = UploadWorker(self.config.discord_webhook, items)
        self._run_worker(worker, self._on_upload_finished, self._on_upload_failed)

    def _on_upload_finished(self, result) -> None:
        if self._closing:
            return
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
        if self._closing:
            return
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
        self.metric_raid.set_value("0")
        self.metric_loot.set_value("0")
        self.metric_roster.set_value("0")
        self.metric_window.set_value("—")
        self.summary_label.setText("Files have been sent. Memory cleared.")
        self.upload_btn.setEnabled(False)
