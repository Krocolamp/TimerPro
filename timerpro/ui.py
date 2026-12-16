"""Графічний інтерфейс TimerPro (PyQt5)."""
from __future__ import annotations

import sys
from typing import List, Optional

from PyQt5 import QtCore, QtGui, QtWidgets

from .core import Scenario, Stage, ValidationError, format_hms, progress_percent
from .storage import (
    HistoryRecord,
    Repository,
    history_statistics,
    now_stamp,
    search_history,
)

STYLE = """
QMainWindow, QWidget { background: #f4f6f8; font-size: 13px; }
QTabWidget::pane { border: 1px solid #c9d2db; background: #ffffff; }
QTabBar::tab { padding: 8px 18px; background: #e4e9ef; border: 1px solid #c9d2db;
               border-bottom: none; }
QTabBar::tab:selected { background: #ffffff; font-weight: bold; }
QGroupBox { border: 1px solid #c9d2db; border-radius: 4px; margin-top: 14px;
            background: #ffffff; font-weight: bold; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QPushButton { padding: 6px 14px; border: 1px solid #8fa3b5; border-radius: 3px;
              background: #e8eef4; }
QPushButton:hover { background: #d6e2ee; }
QPushButton:disabled { color: #9aa7b2; background: #eef1f4; }
QTableWidget { gridline-color: #d4dbe2; }
QHeaderView::section { background: #e4e9ef; padding: 5px; border: 1px solid #c9d2db;
                       font-weight: bold; }
"""


class StageDialog(QtWidgets.QDialog):
    """Діалог додавання або редагування етапу."""

    def __init__(self, parent=None, stage: Optional[Stage] = None):
        super().__init__(parent)
        self.setWindowTitle("Етап сценарію")
        self.setMinimumWidth(320)
        form = QtWidgets.QFormLayout(self)

        self.name_edit = QtWidgets.QLineEdit(stage.name if stage else "")
        self.min_spin = QtWidgets.QSpinBox()
        self.min_spin.setRange(0, 1439)
        self.sec_spin = QtWidgets.QSpinBox()
        self.sec_spin.setRange(0, 59)
        self.rep_spin = QtWidgets.QSpinBox()
        self.rep_spin.setRange(1, 99)
        if stage:
            self.min_spin.setValue(stage.minutes)
            self.sec_spin.setValue(stage.seconds)
            self.rep_spin.setValue(stage.repeats)

        form.addRow("Назва етапу:", self.name_edit)
        form.addRow("Хвилини:", self.min_spin)
        form.addRow("Секунди:", self.sec_spin)
        form.addRow("Повторів:", self.rep_spin)

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Зберегти")
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText("Скасувати")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def stage(self) -> Stage:
        return Stage(
            self.name_edit.text().strip(),
            self.min_spin.value(),
            self.sec_spin.value(),
            self.rep_spin.value(),
        )


class MainWindow(QtWidgets.QMainWindow):
    """Головне вікно застосунку."""

    def __init__(self, repository: Optional[Repository] = None):
        super().__init__()
        self.repo = repository or Repository()
        self.scenario = Scenario("Новий сценарій", [])
        self.queue: List[Stage] = []
        self.queue_index = 0
        self.remaining = 0
        self.elapsed = 0
        self.planned = 0
        self.started_at = ""

        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)

        self.setWindowTitle("TimerPro — таймер із розрахунком сценаріїв")
        self.resize(960, 640)
        self.setStyleSheet(STYLE)
        self._build_ui()
        self._load_saved()
        self.statusBar().showMessage("Готово до роботи")

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.tabs = QtWidgets.QTabWidget()
        self.setCentralWidget(self.tabs)
        self.tabs.addTab(self._build_scenario_tab(), "Сценарій")
        self.tabs.addTab(self._build_timer_tab(), "Таймер")
        self.tabs.addTab(self._build_history_tab(), "Історія")

    def _build_scenario_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("Назва сценарію:"))
        self.title_edit = QtWidgets.QLineEdit("Помодоро 25/5")
        top.addWidget(self.title_edit, 1)
        layout.addLayout(top)

        box = QtWidgets.QGroupBox("Етапи сценарію")
        box_layout = QtWidgets.QVBoxLayout(box)
        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["№", "Назва етапу", "Тривалість", "Повторів", "Разом / частка"]
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1, QtWidgets.QHeaderView.Stretch
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setColumnWidth(0, 40)
        self.table.setColumnWidth(2, 110)
        self.table.setColumnWidth(3, 90)
        self.table.setColumnWidth(4, 190)
        self.table.setSelectionBehavior(QtWidgets.QTableWidget.SelectRows)
        self.table.setEditTriggers(QtWidgets.QTableWidget.NoEditTriggers)
        box_layout.addWidget(self.table)

        buttons = QtWidgets.QHBoxLayout()
        for text, slot in (
            ("Додати етап", self.add_stage),
            ("Редагувати", self.edit_stage),
            ("Видалити", self.remove_stage),
            ("Вгору", lambda: self.move_stage(-1)),
            ("Вниз", lambda: self.move_stage(1)),
        ):
            btn = QtWidgets.QPushButton(text)
            btn.clicked.connect(slot)
            buttons.addWidget(btn)
        buttons.addStretch(1)
        box_layout.addLayout(buttons)
        layout.addWidget(box, 1)

        calc = QtWidgets.QGroupBox("Результати розрахунку")
        grid = QtWidgets.QGridLayout(calc)
        self.lbl_total = QtWidgets.QLabel("00:00:00")
        self.lbl_count = QtWidgets.QLabel("0")
        self.lbl_avg = QtWidgets.QLabel("00:00:00")
        self.lbl_max = QtWidgets.QLabel("—")
        grid.addWidget(QtWidgets.QLabel("Загальна тривалість:"), 0, 0)
        grid.addWidget(self.lbl_total, 0, 1)
        grid.addWidget(QtWidgets.QLabel("Кількість проходів:"), 0, 2)
        grid.addWidget(self.lbl_count, 0, 3)
        grid.addWidget(QtWidgets.QLabel("Середній прохід:"), 1, 0)
        grid.addWidget(self.lbl_avg, 1, 1)
        grid.addWidget(QtWidgets.QLabel("Найдовший етап:"), 1, 2)
        grid.addWidget(self.lbl_max, 1, 3)
        layout.addWidget(calc)

        actions = QtWidgets.QHBoxLayout()
        save_btn = QtWidgets.QPushButton("Зберегти сценарій")
        save_btn.clicked.connect(self.save_scenario)
        load_btn = QtWidgets.QPushButton("Завантажити сценарій")
        load_btn.clicked.connect(self.load_scenario)
        start_btn = QtWidgets.QPushButton("Перейти до таймера →")
        start_btn.clicked.connect(self.prepare_timer)
        actions.addWidget(save_btn)
        actions.addWidget(load_btn)
        actions.addStretch(1)
        actions.addWidget(start_btn)
        layout.addLayout(actions)
        return page

    def _build_timer_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)

        self.lbl_scenario = QtWidgets.QLabel("Сценарій не завантажено")
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        self.lbl_scenario.setStyleSheet("font-size: 17px; font-weight: bold; padding-top: 8px;")
        self.lbl_scenario.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(self.lbl_scenario)

        self.lbl_stage = QtWidgets.QLabel("—")
        self.lbl_stage.setAlignment(QtCore.Qt.AlignCenter)
        self.lbl_stage.setStyleSheet("font-size: 15px; color: #34495e;")
        layout.addWidget(self.lbl_stage)

        self.lbl_clock = QtWidgets.QLabel("00:00:00")
        clock_font = QtGui.QFont("DejaVu Sans Mono")
        clock_font.setPointSize(56)
        clock_font.setBold(True)
        self.lbl_clock.setFont(clock_font)
        self.lbl_clock.setAlignment(QtCore.Qt.AlignCenter)
        self.lbl_clock.setStyleSheet(
            "color: #1b4f72; padding: 10px; font-size: 64px; font-weight: bold;"
            " font-family: 'DejaVu Sans Mono';"
        )
        layout.addWidget(self.lbl_clock)

        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setFormat("Виконано %p%")
        self.progress.setMinimumHeight(26)
        layout.addWidget(self.progress)

        info = QtWidgets.QGridLayout()
        self.lbl_elapsed = QtWidgets.QLabel("00:00:00")
        self.lbl_left = QtWidgets.QLabel("00:00:00")
        self.lbl_queue = QtWidgets.QLabel("0 / 0")
        info.addWidget(QtWidgets.QLabel("Минуло:"), 0, 0)
        info.addWidget(self.lbl_elapsed, 0, 1)
        info.addWidget(QtWidgets.QLabel("Залишилось:"), 0, 2)
        info.addWidget(self.lbl_left, 0, 3)
        info.addWidget(QtWidgets.QLabel("Прохід:"), 0, 4)
        info.addWidget(self.lbl_queue, 0, 5)
        layout.addLayout(info)

        controls = QtWidgets.QHBoxLayout()
        self.btn_start = QtWidgets.QPushButton("Старт")
        self.btn_pause = QtWidgets.QPushButton("Пауза")
        self.btn_skip = QtWidgets.QPushButton("Пропустити етап")
        self.btn_reset = QtWidgets.QPushButton("Скинути")
        self.btn_start.clicked.connect(self.start_timer)
        self.btn_pause.clicked.connect(self.pause_timer)
        self.btn_skip.clicked.connect(self.skip_stage)
        self.btn_reset.clicked.connect(self.reset_timer)
        for btn in (self.btn_start, self.btn_pause, self.btn_skip, self.btn_reset):
            controls.addWidget(btn)
        layout.addSpacing(10)
        layout.addLayout(controls)
        layout.addStretch(1)
        self._update_controls(running=False)
        return page

    def _build_history_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)

        search_box = QtWidgets.QGroupBox("Пошук в історії")
        search_layout = QtWidgets.QHBoxLayout(search_box)
        self.search_edit = QtWidgets.QLineEdit()
        self.search_edit.setPlaceholderText("Фрагмент назви сценарію")
        self.date_from = QtWidgets.QDateEdit(QtCore.QDate.currentDate().addMonths(-1))
        self.date_to = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        for widget in (self.date_from, self.date_to):
            widget.setCalendarPopup(True)
            widget.setDisplayFormat("yyyy-MM-dd")
        find_btn = QtWidgets.QPushButton("Знайти")
        find_btn.clicked.connect(self.refresh_history)
        search_layout.addWidget(QtWidgets.QLabel("Назва:"))
        search_layout.addWidget(self.search_edit, 1)
        search_layout.addWidget(QtWidgets.QLabel("з:"))
        search_layout.addWidget(self.date_from)
        search_layout.addWidget(QtWidgets.QLabel("по:"))
        search_layout.addWidget(self.date_to)
        search_layout.addWidget(find_btn)
        layout.addWidget(search_box)

        self.history_table = QtWidgets.QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(
            ["Дата і час", "Сценарій", "План", "Фактично", "Виконано, %"]
        )
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setColumnWidth(0, 170)
        self.history_table.setColumnWidth(2, 110)
        self.history_table.setColumnWidth(3, 110)
        self.history_table.setColumnWidth(4, 110)
        self.history_table.horizontalHeader().setSectionResizeMode(
            1, QtWidgets.QHeaderView.Stretch
        )
        self.history_table.setEditTriggers(QtWidgets.QTableWidget.NoEditTriggers)
        layout.addWidget(self.history_table, 1)

        self.lbl_stats = QtWidgets.QLabel("Записів: 0")
        self.lbl_stats.setStyleSheet("padding: 6px; font-weight: bold;")
        layout.addWidget(self.lbl_stats)
        return page

    # --- сценарій ------------------------------------------------------
    def add_stage(self) -> None:
        dialog = StageDialog(self)
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            return
        stage = dialog.stage()
        try:
            stage.validate()
        except ValidationError as exc:
            QtWidgets.QMessageBox.warning(self, "Некоректні дані", str(exc))
            return
        self.scenario.stages.append(stage)
        self.refresh_table()

    def edit_stage(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        dialog = StageDialog(self, self.scenario.stages[row])
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            return
        stage = dialog.stage()
        try:
            stage.validate()
        except ValidationError as exc:
            QtWidgets.QMessageBox.warning(self, "Некоректні дані", str(exc))
            return
        self.scenario.stages[row] = stage
        self.refresh_table()

    def remove_stage(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            del self.scenario.stages[row]
            self.refresh_table()

    def move_stage(self, delta: int) -> None:
        row = self.table.currentRow()
        new_row = row + delta
        if row < 0 or not 0 <= new_row < len(self.scenario.stages):
            return
        stages = self.scenario.stages
        stages[row], stages[new_row] = stages[new_row], stages[row]
        self.refresh_table()
        self.table.selectRow(new_row)

    def refresh_table(self) -> None:
        self.table.setRowCount(len(self.scenario.stages))
        for i, stage in enumerate(self.scenario.stages):
            share = self.scenario.share_of(i)
            values = [
                str(i + 1),
                stage.name,
                format_hms(stage.duration),
                str(stage.repeats),
                f"{format_hms(stage.total)}  ({share:.1f} %)",
            ]
            for col, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(value)
                if col in (0, 2, 3):
                    item.setTextAlignment(QtCore.Qt.AlignCenter)
                self.table.setItem(i, col, item)
        self.lbl_total.setText(format_hms(self.scenario.total_seconds))
        self.lbl_count.setText(str(self.scenario.stage_count))
        self.lbl_avg.setText(format_hms(round(self.scenario.average_stage())))
        if self.scenario.stages:
            longest = max(self.scenario.stages, key=lambda s: s.total)
            self.lbl_max.setText(f"{longest.name} ({format_hms(longest.total)})")
        else:
            self.lbl_max.setText("—")

    def save_scenario(self) -> None:
        self.scenario.title = self.title_edit.text().strip()
        try:
            self.scenario.validate()
        except ValidationError as exc:
            QtWidgets.QMessageBox.warning(self, "Сценарій не збережено", str(exc))
            return
        scenarios = [s for s in self.repo.load_scenarios() if s.title != self.scenario.title]
        scenarios.append(self.scenario)
        self.repo.save_scenarios(scenarios)
        self.statusBar().showMessage(f"Сценарій «{self.scenario.title}» збережено")

    def load_scenario(self) -> None:
        scenarios = self.repo.load_scenarios()
        if not scenarios:
            QtWidgets.QMessageBox.information(
                self, "Сховище порожнє", "Збережених сценаріїв немає"
            )
            return
        titles = [s.title for s in scenarios]
        title, ok = QtWidgets.QInputDialog.getItem(
            self, "Завантаження", "Оберіть сценарій:", titles, 0, False
        )
        if not ok:
            return
        self.scenario = next(s for s in scenarios if s.title == title)
        self.title_edit.setText(self.scenario.title)
        self.refresh_table()
        self.statusBar().showMessage(f"Завантажено сценарій «{title}»")

    def _load_saved(self) -> None:
        self.scenario = Scenario(
            "Помодоро 25/5",
            [
                Stage("Робота", 25, 0, 4),
                Stage("Коротка перерва", 5, 0, 3),
                Stage("Довга перерва", 15, 0, 1),
            ],
        )
        self.refresh_table()
        self.refresh_history()

    # --- таймер ---------------------------------------------------------
    def prepare_timer(self) -> None:
        self.scenario.title = self.title_edit.text().strip()
        try:
            self.scenario.validate()
        except ValidationError as exc:
            QtWidgets.QMessageBox.warning(self, "Запуск неможливий", str(exc))
            return
        self.queue = self.scenario.expand()
        self.queue_index = 0
        self.planned = self.scenario.total_seconds
        self.elapsed = 0
        self.remaining = self.queue[0].duration
        self.started_at = ""
        self.lbl_scenario.setText(
            f"{self.scenario.title} — загалом {format_hms(self.planned)}"
        )
        self._refresh_timer_labels()
        self.tabs.setCurrentIndex(1)
        self._update_controls(running=False)

    def start_timer(self) -> None:
        if not self.queue:
            self.prepare_timer()
            if not self.queue:
                return
        if not self.started_at:
            self.started_at = now_stamp()
        self.timer.start()
        self._update_controls(running=True)
        self.statusBar().showMessage("Таймер працює")

    def pause_timer(self) -> None:
        self.timer.stop()
        self._update_controls(running=False)
        self.statusBar().showMessage("Пауза")

    def skip_stage(self) -> None:
        if not self.queue:
            return
        self.elapsed += self.remaining
        self._next_stage()

    def reset_timer(self) -> None:
        self.timer.stop()
        if self.started_at and self.elapsed > 0:
            self._write_history(completed=False)
        self.prepare_timer()
        self.statusBar().showMessage("Таймер скинуто")

    def _tick(self) -> None:
        self.remaining -= 1
        self.elapsed += 1
        if self.remaining <= 0:
            self._next_stage()
        else:
            self._refresh_timer_labels()

    def _next_stage(self) -> None:
        self.queue_index += 1
        if self.queue_index >= len(self.queue):
            self.timer.stop()
            self.remaining = 0
            self._refresh_timer_labels()
            self._write_history(completed=True)
            self._update_controls(running=False)
            QtWidgets.QMessageBox.information(
                self,
                "Сценарій завершено",
                f"Сценарій «{self.scenario.title}» виконано за "
                f"{format_hms(self.elapsed)}",
            )
            return
        self.remaining = self.queue[self.queue_index].duration
        self._refresh_timer_labels()

    def _refresh_timer_labels(self) -> None:
        if self.queue and self.queue_index < len(self.queue):
            stage = self.queue[self.queue_index]
            self.lbl_stage.setText(
                f"Поточний етап: {stage.name} ({format_hms(stage.duration)})"
            )
        else:
            self.lbl_stage.setText("Сценарій завершено")
        self.lbl_clock.setText(format_hms(self.remaining))
        self.lbl_elapsed.setText(format_hms(self.elapsed))
        self.lbl_left.setText(format_hms(max(0, self.planned - self.elapsed)))
        self.lbl_queue.setText(
            f"{min(self.queue_index + 1, len(self.queue))} / {len(self.queue)}"
        )
        self.progress.setValue(int(progress_percent(self.elapsed, self.planned)))

    def _update_controls(self, running: bool) -> None:
        self.btn_start.setEnabled(not running)
        self.btn_pause.setEnabled(running)
        self.btn_skip.setEnabled(bool(self.queue))

    def _write_history(self, completed: bool) -> None:
        self.repo.append_history(
            HistoryRecord(
                title=self.scenario.title,
                started_at=self.started_at or now_stamp(),
                planned=self.planned,
                elapsed=self.elapsed,
                completed=completed,
            )
        )
        self.refresh_history()

    # --- історія ---------------------------------------------------------
    def refresh_history(self) -> None:
        records = search_history(
            self.repo.load_history(),
            self.search_edit.text(),
            self.date_from.date().toString("yyyy-MM-dd"),
            self.date_to.date().toString("yyyy-MM-dd"),
        )
        self.history_table.setRowCount(len(records))
        for row, rec in enumerate(records):
            values = [
                rec.started_at,
                rec.title,
                format_hms(rec.planned),
                format_hms(rec.elapsed),
                f"{rec.completion:.1f}",
            ]
            for col, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(value)
                if col != 1:
                    item.setTextAlignment(QtCore.Qt.AlignCenter)
                self.history_table.setItem(row, col, item)
        stats = history_statistics(records)
        self.lbl_stats.setText(
            f"Записів: {stats['count']}   |   сумарний час: {format_hms(stats['total'])}"
            f"   |   середній запуск: {format_hms(round(stats['average']))}"
            f"   |   завершено повністю: {stats['completed']} ({stats['rate']:.0f} %)"
        )


def run() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setFont(QtGui.QFont("DejaVu Sans", 10))
    window = MainWindow()
    window.show()
    return app.exec_()
