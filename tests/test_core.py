"""Модульні тести ядра розрахунків TimerPro."""
import pytest

from timerpro.core import Scenario, Stage, ValidationError, format_hms, progress_percent


def test_stage_duration_and_total():
    stage = Stage("Робота", 25, 0, 4)
    assert stage.duration == 1500
    assert stage.total == 6000


def test_scenario_total_seconds():
    scenario = Scenario("Помодоро", [Stage("Робота", 25, 0, 4), Stage("Пауза", 5, 0, 3)])
    assert scenario.total_seconds == 6000 + 900
    assert scenario.stage_count == 7


def test_share_of():
    scenario = Scenario("Тест", [Stage("A", 1, 0, 1), Stage("B", 3, 0, 1)])
    assert scenario.share_of(0) == pytest.approx(25.0)
    assert scenario.share_of(1) == pytest.approx(75.0)


def test_expand_repeats():
    scenario = Scenario("Тест", [Stage("A", 0, 30, 3)])
    assert len(scenario.expand()) == 3


@pytest.mark.parametrize(
    "stage",
    [
        Stage("", 1, 0, 1),
        Stage("A", 0, 0, 1),
        Stage("A", 1, 75, 1),
        Stage("A", 1, 0, 0),
    ],
)
def test_invalid_stages(stage):
    with pytest.raises(ValidationError):
        stage.validate()


def test_format_hms():
    assert format_hms(0) == "00:00:00"
    assert format_hms(3661) == "01:01:01"


def test_progress_percent():
    assert progress_percent(0, 100) == 0
    assert progress_percent(50, 100) == 50
    assert progress_percent(200, 100) == 100
    assert progress_percent(10, 0) == 0
