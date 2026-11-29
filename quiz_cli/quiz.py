"""Quiz session runner.

Two entry points:

- :func:`score_answers` — pure, non-interactive scoring. Given a bank
  and a mapping of question id -> raw answer string, it returns a
  :class:`QuizResult`. Tests drive this without touching stdin.
- :func:`run_quiz` — interactive session over stdin/stdout, with
  optional shuffling (seeded), a per-question time limit, and a
  question count limit. It returns the same :class:`QuizResult`.

Scoring: 1 point per correct answer. A timed-out question counts as
wrong. The result carries a per-topic breakdown (correct / total per
topic) and the list of missed question ids, which the review queue
consumes.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from datetime import date

from .bank import QuestionBank
from .models import Question


@dataclass
class QuestionResult:
    """Outcome of a single question in a run."""

    question_id: str
    topic: str
    correct: bool
    answer: str = ""
    timed_out: bool = False


@dataclass
class QuizResult:
    """Outcome of one quiz run."""

    total: int
    correct: int
    date: str = field(default_factory=lambda: date.today().isoformat())
    per_topic: dict[str, dict[str, int]] = field(default_factory=dict)
    results: list[QuestionResult] = field(default_factory=list)

    @property
    def score(self) -> int:
        return self.correct

    @property
    def missed_ids(self) -> list[str]:
        return [r.question_id for r in self.results if not r.correct]

    def to_dict(self) -> dict:
        return {
            "date": self.date,
            "total": self.total,
            "correct": self.correct,
            "per_topic": self.per_topic,
            "results": [
                {
                    "question_id": r.question_id,
                    "topic": r.topic,
                    "correct": r.correct,
                    "answer": r.answer,
                    "timed_out": r.timed_out,
                }
                for r in self.results
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "QuizResult":
        return cls(
            total=data["total"],
            correct=data["correct"],
            date=data.get("date", date.today().isoformat()),
            per_topic={t: dict(v) for t, v in data.get("per_topic", {}).items()},
            results=[
                QuestionResult(
                    question_id=r["question_id"],
                    topic=r["topic"],
                    correct=r["correct"],
                    answer=r.get("answer", ""),
                    timed_out=r.get("timed_out", False),
                )
                for r in data.get("results", [])
            ],
        )


def score_answers(
    bank: QuestionBank, answers: dict[str, str]
) -> QuizResult:
    """Score a mapping of question id -> raw answer against a bank.

    Questions with no entry in ``answers`` count as wrong. No I/O.
    """
    results: list[QuestionResult] = []
    per_topic: dict[str, dict[str, int]] = {}
    correct = 0
    for q in bank.list_questions():
        raw = answers.get(q.id, "")
        ok = q.check_answer(raw) if raw != "" else False
        correct += 1 if ok else 0
        per_topic.setdefault(q.topic, {"correct": 0, "total": 0})
        per_topic[q.topic]["total"] += 1
        if ok:
            per_topic[q.topic]["correct"] += 1
        results.append(
            QuestionResult(
                question_id=q.id, topic=q.topic, correct=ok, answer=raw
            )
        )
    return QuizResult(
        total=len(results), correct=correct, per_topic=per_topic,
        results=results,
    )


def order_questions(
    questions: list[Question],
    shuffle: bool = False,
    seed: int | None = None,
) -> list[Question]:
    """Return the questions in run order.

    With ``shuffle`` the order is produced by ``random.Random(seed)``,
    so the same seed always gives the same order.
    """
    ordered = list(questions)
    if shuffle:
        random.Random(seed).shuffle(ordered)
    return ordered


def _ask_one(
    q: Question, index: int, total: int, timed: int | None
) -> tuple[str, bool]:
    """Prompt for one answer. Returns (answer, timed_out)."""
    print(f"\n[{index}/{total}] [{q.topic}] {q.text}")
    if q.qtype in ("multiple_choice", "true_false"):
        for i, opt in enumerate(q.options):
            print(f"  {chr(ord('a') + i)}) {opt}")
        prompt = "Your answer (letter or number): "
    else:
        prompt = "Your answer: "
    if timed is not None:
        print(f"(time limit: {timed}s)")
    start = time.monotonic()
    try:
        answer = input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return "", True
    elapsed = time.monotonic() - start
    if timed is not None and elapsed > timed:
        print(f"Time's up! ({elapsed:.1f}s > {timed}s)")
        return answer, True
    return answer, False


def run_quiz(
    bank: QuestionBank,
    topic: str | None = None,
    shuffle: bool = False,
    seed: int | None = None,
    timed: int | None = None,
    limit: int | None = None,
) -> QuizResult:
    """Run an interactive quiz session and return its result."""
    questions = bank.list_questions(topic)
    questions = order_questions(questions, shuffle=shuffle, seed=seed)
    if limit is not None:
        questions = questions[:limit]
    if not questions:
        print("No questions match. Check the bank and --topic.")
        return QuizResult(total=0, correct=0)

    print(f"Starting quiz — {len(questions)} question(s)"
          + (f" on topic '{topic}'" if topic else ""))
    if timed is not None:
        print(f"Timed mode: {timed}s per question.")

    results: list[QuestionResult] = []
    per_topic: dict[str, dict[str, int]] = {}
    correct = 0
    for i, q in enumerate(questions, start=1):
        answer, timed_out = _ask_one(q, i, len(questions), timed)
        ok = (not timed_out) and q.check_answer(answer)
        if timed_out:
            ok = False
        if ok:
            correct += 1
            print("Correct!")
        else:
            print(f"Wrong. Correct answer: {q.correct_answer_text}")
            if q.explanation:
                print(f"  {q.explanation}")
        per_topic.setdefault(q.topic, {"correct": 0, "total": 0})
        per_topic[q.topic]["total"] += 1
        if ok:
            per_topic[q.topic]["correct"] += 1
        results.append(
            QuestionResult(
                question_id=q.id, topic=q.topic, correct=ok,
                answer=answer, timed_out=timed_out,
            )
        )

    print(f"\nDone! Score: {correct}/{len(questions)}")
    for topic_name, counts in sorted(per_topic.items()):
        print(f"  {topic_name}: {counts['correct']}/{counts['total']}")
    return QuizResult(
        total=len(questions), correct=correct, per_topic=per_topic,
        results=results,
    )
