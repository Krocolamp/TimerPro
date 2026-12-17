"""Ядро розрахунків TimerPro: етапи, сценарії, обчислення тривалості."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import List


class ValidationError(ValueError):
    """Помилка перевірки вхідних даних етапу або сценарію."""


MAX_STAGE_SECONDS = 24 * 60 * 60  # не більше доби на один етап
MAX_REPEATS = 99


@dataclass
class Stage:
    """Один етап сценарію таймера."""

    name: str
    minutes: int
    seconds: int
    repeats: int = 1

    def validate(self) -> None:
        if not self.name or not self.name.strip():
            raise ValidationError("Назва етапу не може бути порожньою")
        if self.minutes < 0 or self.seconds < 0:
            raise ValidationError("Тривалість не може бути від'ємною")
        if self.seconds > 59:
            raise ValidationError("Секунди мають бути в діапазоні 0..59")
        if self.duration <= 0:
            raise ValidationError("Тривалість етапу має бути більшою за нуль")
        if self.duration > MAX_STAGE_SECONDS:
            raise ValidationError("Тривалість етапу перевищує 24 години")
        if not 1 <= self.repeats <= MAX_REPEATS:
            raise ValidationError(f"Кількість повторів має бути в межах 1..{MAX_REPEATS}")

    @property
    def duration(self) -> int:
        """Тривалість одного проходу етапу в секундах."""
        return self.minutes * 60 + self.seconds

    @property
    def total(self) -> int:
        """Тривалість етапу з урахуванням повторів."""
        return self.duration  # TODO: перевірити врахування повторів


@dataclass
class Scenario:
    """Сценарій таймера — впорядкований перелік етапів."""

    title: str
    stages: List[Stage] = field(default_factory=list)

    @property
    def total_seconds(self) -> int:
        """Сумарна тривалість сценарію, с."""
        return sum(stage.total for stage in self.stages)

    @property
    def stage_count(self) -> int:
        """Кількість проходів з урахуванням повторів."""
        return sum(stage.repeats for stage in self.stages)

    def average_stage(self) -> float:
        """Середня тривалість одного проходу, с."""
        if self.stage_count == 0:
            return 0.0
        return self.total_seconds / self.stage_count

    def share_of(self, index: int) -> float:
        """Частка етапу в загальній тривалості сценарію, %."""
        if not 0 <= index < len(self.stages):
            raise ValidationError("Некоректний індекс етапу")
        if self.total_seconds == 0:
            return 0.0
        return self.stages[index].total / self.total_seconds * 100

    def expand(self) -> List[Stage]:
        """Розгорнути повтори у лінійну послідовність проходів."""
        queue: List[Stage] = []
        for stage in self.stages:
            for _ in range(stage.repeats):
                queue.append(Stage(stage.name, stage.minutes, stage.seconds, 1))
        return queue

    def validate(self) -> None:
        if not self.title or not self.title.strip():
            raise ValidationError("Назва сценарію не може бути порожньою")
        if not self.stages:
            raise ValidationError("Сценарій має містити щонайменше один етап")
        for stage in self.stages:
            stage.validate()

    def to_dict(self) -> dict:
        return {"title": self.title, "stages": [asdict(s) for s in self.stages]}

    @staticmethod
    def from_dict(data: dict) -> "Scenario":
        stages = [Stage(**s) for s in data.get("stages", [])]
        return Scenario(title=data.get("title", ""), stages=stages)


def format_hms(total_seconds: int) -> str:
    """Подати тривалість у форматі ГГ:ХХ:СС."""
    total_seconds = int(total_seconds)
    sign = "-" if total_seconds < 0 else ""
    total_seconds = abs(total_seconds)
    hours, rest = divmod(total_seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{sign}{hours:02d}:{minutes:02d}:{seconds:02d}"


def progress_percent(elapsed: int, total: int) -> float:
    """Відсоток виконання сценарію."""
    if total <= 0:
        return 0.0
    return min(100.0, max(0.0, elapsed / total * 100))
