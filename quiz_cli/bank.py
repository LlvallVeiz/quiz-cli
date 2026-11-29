"""Question bank: load/save a bank of questions as JSON.

Bank file format (JSON)::

    {
      "name": "Sample bank",
      "description": "General knowledge starter set",
      "questions": [
        {
          "id": "py-01",
          "topic": "python",
          "type": "multiple_choice",
          "text": "What does len('abc') return?",
          "options": ["2", "3", "4", "0"],
          "correct_index": 1,
          "explanation": "len() counts the characters: a, b, c."
        },
        {
          "id": "py-02",
          "topic": "python",
          "type": "true_false",
          "text": "Python lists are immutable.",
          "correct_index": 1,
          "explanation": "Lists are mutable; tuples are immutable."
        },
        {
          "id": "sc-01",
          "topic": "science",
          "type": "short_answer",
          "text": "What planet is known as the Red Planet?",
          "accepted_answers": ["Mars"],
          "explanation": "Mars appears red because of iron oxide on its surface."
        }
      ]
    }

``type`` is one of ``multiple_choice``, ``true_false`` or
``short_answer``. Multiple-choice questions need ``options`` (at
least 2) and ``correct_index`` (0-based). True/false questions need
only ``correct_index`` (0 = True, 1 = False); ``options`` is filled
in automatically. Short-answer questions need ``accepted_answers``
(one or more, matched case-insensitively).
"""

from __future__ import annotations

import json
from pathlib import Path

from .models import Question


class QuestionBank:
    """An in-memory collection of questions, backed by a JSON file."""

    def __init__(
        self,
        questions: list[Question] | None = None,
        name: str = "",
        description: str = "",
    ) -> None:
        self.questions: list[Question] = list(questions or [])
        self.name = name
        self.description = description

    # -- construction ---------------------------------------------------
    @classmethod
    def load(cls, path: str | Path) -> "QuestionBank":
        path = Path(path)
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        questions = [Question.from_dict(q) for q in data.get("questions", [])]
        return cls(
            questions=questions,
            name=data.get("name", ""),
            description=data.get("description", ""),
        )

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "name": self.name,
            "description": self.description,
            "questions": [q.to_dict() for q in self.questions],
        }
        with path.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")

    # -- mutation -------------------------------------------------------
    def add_question(self, question: Question) -> None:
        """Append a question; ids must be unique within the bank."""
        if any(q.id == question.id for q in self.questions):
            raise ValueError(f"duplicate question id: {question.id!r}")
        self.questions.append(question)

    # -- queries --------------------------------------------------------
    def list_questions(self, topic: str | None = None) -> list[Question]:
        """All questions, optionally filtered to one topic."""
        if topic is None:
            return list(self.questions)
        return [q for q in self.questions if q.topic == topic]

    def topics(self) -> list[str]:
        """Topics present in the bank, in first-seen order."""
        seen: list[str] = []
        for q in self.questions:
            if q.topic not in seen:
                seen.append(q.topic)
        return seen

    def get(self, question_id: str) -> Question | None:
        for q in self.questions:
            if q.id == question_id:
                return q
        return None

    def __len__(self) -> int:
        return len(self.questions)
