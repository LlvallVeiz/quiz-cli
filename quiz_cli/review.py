"""Missed-question review queue.

After a quiz run, every missed question goes into the review queue,
persisted inside the results history JSON file under the ``review``
key. Each queue entry tracks a ``correct_streak``: the number of
times in a row the question has been answered correctly in review.
An item leaves the queue once its streak reaches 2, so a question
only counts as learned after two consecutive correct re-answers —
spaced re-asking, not a single lucky retry.

Results file format (JSON)::

    {
      "runs": [ <QuizResult.to_dict()>, ... ],
      "review": {
        "<question id>": {"correct_streak": 0, "topic": "math", "added": "2026-11-29"}
      }
    }
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .bank import QuestionBank
from .quiz import QuestionResult, QuizResult

REQUIRED_STREAK = 2


def default_results_path() -> Path:
    """Default history location: ``~/.quiz-cli/results.json``."""
    return Path.home() / ".quiz-cli" / "results.json"


def load_results(path: str | Path) -> dict:
    """Load the results history file; missing file -> empty history."""
    path = Path(path)
    if not path.exists():
        return {"runs": [], "review": {}}
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    data.setdefault("runs", [])
    data.setdefault("review", {})
    return data


def save_results(path: str | Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def record_run(path: str | Path, result: QuizResult) -> dict:
    """Append a run to the history and queue its missed questions.

    Returns the updated history dict. Missed questions already in the
    queue keep their existing streak (a fresh miss resets it to 0
    only if the question was not already queued).
    """
    data = load_results(path)
    data["runs"].append(result.to_dict())
    today = date.today().isoformat()
    for question_id in result.missed_ids:
        if question_id not in data["review"]:
            topic = next(
                (r.topic for r in result.results if r.question_id == question_id),
                "",
            )
            data["review"][question_id] = {
                "correct_streak": 0,
                "topic": topic,
                "added": today,
            }
    save_results(path, data)
    return data


def update_review(
    path: str | Path, question_id: str, correct: bool
) -> int:
    """Update one queue entry after a review answer.

    A correct answer increments the streak; a wrong answer resets it
    to 0. When the streak reaches :data:`REQUIRED_STREAK` the item is
    removed from the queue. Returns the new streak (0 if removed).
    """
    data = load_results(path)
    entry = data["review"].get(question_id)
    if entry is None:
        return 0
    if correct:
        entry["correct_streak"] += 1
    else:
        entry["correct_streak"] = 0
    if entry["correct_streak"] >= REQUIRED_STREAK:
        del data["review"][question_id]
        save_results(path, data)
        return 0
    save_results(path, data)
    return entry["correct_streak"]


def pending_review(path: str | Path) -> dict[str, dict]:
    """The current review queue: question id -> entry dict."""
    return load_results(path).get("review", {})


def run_review(bank: QuestionBank, results_path: str | Path) -> int:
    """Re-ask every queued question once, interactively.

    Returns the number of questions still in the queue afterwards.
    """
    queue = pending_review(results_path)
    if not queue:
        print("Review queue is empty — nothing to re-ask. Nice work!")
        return 0
    print(f"Reviewing {len(queue)} missed question(s). "
          f"Answer correctly {REQUIRED_STREAK}x "
          "in a row to clear each one.")
    for question_id in list(queue):
        q = bank.get(question_id)
        if q is None:
            print(f"  [{question_id}] no longer in this bank — skipping.")
            continue
        print(f"\n[{q.topic}] {q.text}")
        if q.qtype in ("multiple_choice", "true_false"):
            for i, opt in enumerate(q.options):
                print(f"  {chr(ord('a') + i)}) {opt}")
        try:
            answer = input("Your answer: ")
        except (EOFError, KeyboardInterrupt):
            print("\nReview interrupted.")
            break
        ok = q.check_answer(answer)
        if ok:
            streak = update_review(results_path, question_id, True)
            if streak == 0:
                print("Correct! Cleared from the review queue.")
            else:
                print(f"Correct! Streak {streak}/{REQUIRED_STREAK} — "
                      "once more to clear it.")
        else:
            update_review(results_path, question_id, False)
            print(f"Wrong. Correct answer: {q.correct_answer_text}")
            if q.explanation:
                print(f"  {q.explanation}")
    remaining = len(pending_review(results_path))
    print(f"\nReview done. {remaining} question(s) left in the queue.")
    return remaining
