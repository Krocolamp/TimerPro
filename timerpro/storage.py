"""Збереження сценаріїв та історії запусків TimerPro у форматі JSON."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .core import Scenario

DATA_DIR = Path.home() / ".timerpro"
SCENARIO_FILE = DATA_DIR / "scenarios.json"
HISTORY_FILE = DATA_DIR / "history.json"


@dataclass
class HistoryRecord:
    """Запис історії виконання сценарію."""

    title: str
    started_at: str
    planned: int
    elapsed: int
    completed: bool

    @property
    def completion(self) -> float:
        if self.planned <= 0:
            return 0.0
        return min(100.0, self.elapsed / self.planned * 100)


class Repository:
    """Файлове сховище сценаріїв та історії."""

    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self.data_dir = Path(data_dir)
        self.scenario_file = self.data_dir / "scenarios.json"
        self.history_file = self.data_dir / "history.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    # --- сценарії ---------------------------------------------------
    def load_scenarios(self) -> List[Scenario]:
        if not self.scenario_file.exists():
            return []
        try:
            raw = json.loads(self.scenario_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        return [Scenario.from_dict(item) for item in raw]

    def save_scenarios(self, scenarios: List[Scenario]) -> None:
        payload = [s.to_dict() for s in scenarios]
        self.scenario_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    # --- історія ----------------------------------------------------
    def load_history(self) -> List[HistoryRecord]:
        if not self.history_file.exists():
            return []
        try:
            raw = json.loads(self.history_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        return [HistoryRecord(**item) for item in raw]

    def append_history(self, record: HistoryRecord) -> None:
        history = self.load_history()
        history.append(record)
        self.history_file.write_text(
            json.dumps([asdict(r) for r in history], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def clear_history(self) -> None:
        self.history_file.write_text("[]", encoding="utf-8")


def search_history(
    records: List[HistoryRecord],
    query: str = "",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> List[HistoryRecord]:
    """Пошук в історії за фрагментом назви та діапазоном дат (YYYY-MM-DD)."""
    needle = (query or "").strip().casefold()
    result = []
    for rec in records:
        if needle and needle not in rec.title.casefold():
            continue
        day = rec.started_at[:10]
        if date_from and day < date_from:
            continue
        if date_to and day > date_to:
            continue
        result.append(rec)
    return result


def history_statistics(records: List[HistoryRecord]) -> dict:
    """Узагальнена статистика за вибіркою історії."""
    if not records:
        return {"count": 0, "total": 0, "average": 0.0, "completed": 0, "rate": 0.0}
    total = sum(r.elapsed for r in records)
    completed = sum(1 for r in records if r.completed)
    return {
        "count": len(records),
        "total": total,
        "average": total / len(records),
        "completed": completed,
        "rate": completed / len(records) * 100,
    }


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
