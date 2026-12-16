"""Модульні тести сховища та пошуку TimerPro."""
from timerpro.storage import HistoryRecord, Repository, history_statistics, search_history

RECORDS = [
    HistoryRecord("Помодоро 25/5", "2026-12-08 09:12:03", 6900, 6900, True),
    HistoryRecord("Тренування HIIT", "2026-12-09 18:30:41", 1500, 1500, True),
    HistoryRecord("Помодоро 25/5", "2026-12-11 10:05:17", 6900, 4120, False),
]


def test_search_by_title():
    assert len(search_history(RECORDS, "помодоро")) == 2


def test_search_by_date_range():
    found = search_history(RECORDS, "", "2026-12-09", "2026-12-10")
    assert len(found) == 1
    assert found[0].title == "Тренування HIIT"


def test_statistics():
    stats = history_statistics(RECORDS)
    assert stats["count"] == 3
    assert stats["completed"] == 2
    assert round(stats["rate"]) == 67


def test_repository_roundtrip(tmp_path):
    repo = Repository(tmp_path)
    repo.append_history(RECORDS[0])
    assert len(repo.load_history()) == 1
    repo.clear_history()
    assert repo.load_history() == []
