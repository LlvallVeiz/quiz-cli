"""Question models for quiz-cli.

A question is one of three types:
- ``multiple_choice``: pick one of the listed options by index.
- ``true_false``: answer True or False.
- ``short_answer``: free text; any accepted answer (case-insensitive,
  whitespace-trimmed) counts as correct.

Every question carries a stable ``id`` (used by the review queue),
a ``topic`` tag, the question ``text``, and an optional ``explanation``
shown when the answer is wrong.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

VALID_TYPES = ("multiple_choice", "true_false", "short_answer")


@dataclass
class Question:
    """A single quiz question."""

    id: str
    topic: str
    qtype: str
    text: str
    options: list[str] = field(default_factory=list)
    correct_index: int | None = None
    accepted_answers: list[str] = field(default_factory=list)
    explanation: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("question id must not be empty")
        if not self.topic:
            raise ValueError("question topic must not be empty")
        if not self.text:
            raise ValueError("question text must not be empty")
        if self.qtype not in VALID_TYPES:
            raise ValueError(f"unknown question type: {self.qtype!r} "
                             f"(expected one of {VALID_TYPES})")
        if self.qtype == "multiple_choice":
            if len(self.options) < 2:
                raise ValueError(
                    "multiple-choice questions need at least 2 options")
            if self.correct_index is None:
                raise ValueError(
                    "multiple-choice questions need a correct_index")
            if not 0 <= self.correct_index < len(self.options):
                raise ValueError(
                    f"correct_index {self.correct_index} out of range "
                    f"for {len(self.options)} options")
        elif self.qtype == "true_false":
            # True/False is modelled as a 2-option MCQ with a boolean flag.
            self.options = ["True", "False"]
            if self.correct_index not in (0, 1):
                raise ValueError(
                    "true/false questions need correct_index 0 (True) "
                    "or 1 (False)")
        elif self.qtype == "short_answer":
            if not self.accepted_answers:
                raise ValueError(
                    "short-answer questions need at least one "
                    "accepted answer")

    # -- serialisation -------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "topic": self.topic,
            "type": self.qtype,
            "text": self.text,
        }
        if self.qtype in ("multiple_choice", "true_false"):
            data["options"] = list(self.options)
            data["correct_index"] = self.correct_index
        if self.qtype == "short_answer":
            data["accepted_answers"] = list(self.accepted_answers)
        if self.explanation:
            data["explanation"] = self.explanation
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Question":
        return cls(
            id=data["id"],
            topic=data["topic"],
            qtype=data["type"],
            text=data["text"],
            options=list(data.get("options", [])),
            correct_index=data.get("correct_index"),
            accepted_answers=list(data.get("accepted_answers", [])),
            explanation=data.get("explanation", ""),
        )

    # -- answering ------------------------------------------------------
    def check_answer(self, answer: str) -> bool:
        """Return True if ``answer`` is correct for this question.

        For multiple-choice / true-false, ``answer`` may be the option
        letter (``a``/``b``/``c``/...), the 1-based option number, or the
        option text itself. For short-answer, the answer is compared
        case-insensitively after stripping whitespace.
        """
        if self.qtype in ("multiple_choice", "true_false"):
            return self._check_mcq(answer)
        return self._check_short(answer)

    def _check_mcq(self, answer: str) -> bool:
        if self.correct_index is None:
            return False
        raw = answer.strip()
        if not raw:
            return False
        # Option text first: a numeric answer like "5" must match the
        # option labelled "5" before being read as a 1-based index.
        lowered = raw.lower()
        for i, opt in enumerate(self.options):
            if opt.lower() == lowered:
                return i == self.correct_index
        # 1-based number, e.g. "2"
        if raw.isdigit():
            return int(raw) - 1 == self.correct_index
        # Letter, e.g. "b" -> index 1
        if len(raw) == 1 and raw.isalpha():
            return ord(raw.lower()) - ord("a") == self.correct_index
        return False

    def _check_short(self, answer: str) -> bool:
        normalised = " ".join(answer.strip().lower().split())
        return any(
            " ".join(a.strip().lower().split()) == normalised
            for a in self.accepted_answers
        )

    @property
    def correct_answer_text(self) -> str:
        """Human-readable correct answer, for feedback."""
        if self.qtype in ("multiple_choice", "true_false"):
            if self.correct_index is None:
                return ""
            return self.options[self.correct_index]
        return self.accepted_answers[0] if self.accepted_answers else ""
