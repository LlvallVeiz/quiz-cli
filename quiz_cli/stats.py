"""Stats aggregation from the results history JSON.

From the list of recorded runs it computes:

- total runs
- total questions answered / correct, and overall accuracy
- per-topic accuracy (correct / total per topic)
- best and worst topics by accuracy (ties broken by most questions
  answered, then alphabetically, so the result is deterministic)
- current streak: the number of consecutive days, ending today (or
  yesterday, if no run happened today yet), on which at least one
  run was completed
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .review import load_results


@dataclass
class TopicStats:
    topic: str
    correct: int
    total: int

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0


@dataclass
class Stats:
    total_runs: int
    total_questions: int
    total_correct: int
    topics: list[TopicStats]
    best_topic: str | None
    worst_topic: str | None
    streak_days: int

    @property
    def overall_accuracy(self) -> float:
        if not self.total_questions:
            return 0.0
        return self.total_correct / self.total_questions


def _streak_days(run_dates: set[date]) -> int:
    """Consecutive days with a run, ending today or yesterday.

    A run today starts the count at today; if the most recent run was
    yesterday, the streak still counts (the user has not missed a
    day yet); if the most recent run was earlier, the streak is 0.
    """
    if not run_dates:
        return 0
    today = date.today()
    anchor = today if today in run_dates else today - timedelta(days=1)
    if anchor not in run_dates:
        return 0
    streak = 0
    day = anchor
    while day in run_dates:
        streak += 1
        day -= timedelta(days=1)
    return streak


def compute_stats(results_path: str) -> Stats:
    data = load_results(results_path)
    runs = data.get("runs", [])
    per_topic: dict[str, list[int]] = {}  # topic -> [correct, total]
    total_questions = 0
    total_correct = 0
    run_dates: set[date] = set()
    for run in runs:
        run_dates.add(date.fromisoformat(run["date"]))
        total_questions += run.get("total", 0)
        total_correct += run.get("correct", 0)
        for topic, counts in run.get("per_topic", {}).items():
            entry = per_topic.setdefault(topic, [0, 0])
            entry[0] += counts.get("correct", 0)
            entry[1] += counts.get("total", 0)
    topics = [
        TopicStats(topic=t, correct=c, total=tot)
        for t, (c, tot) in sorted(per_topic.items())
    ]
    best = worst = None
    if topics:
        # Highest accuracy, then most questions, then alphabetical.
        ranked = sorted(
            topics, key=lambda ts: (-ts.accuracy, -ts.total, ts.topic)
        )
        best = ranked[0].topic
        worst = ranked[-1].topic
    return Stats(
        total_runs=len(runs),
        total_questions=total_questions,
        total_correct=total_correct,
        topics=topics,
        best_topic=best,
        worst_topic=worst,
        streak_days=_streak_days(run_dates),
    )


def format_stats(stats: Stats) -> str:
    """Render the stats as a neat plain-text table."""
    lines = [
        "Quiz stats",
        "==========",
        f"Total runs:        {stats.total_runs}",
        f"Questions answered: {stats.total_questions}",
        f"Correct:           {stats.total_correct}",
        f"Overall accuracy:  {stats.overall_accuracy * 100:.1f}%",
        f"Current streak:    {stats.streak_days} day(s)",
    ]
    if stats.best_topic is not None:
        lines.append(f"Best topic:        {stats.best_topic}")
        lines.append(f"Worst topic:       {stats.worst_topic}")
    if stats.topics:
        lines.append("")
        lines.append("Per-topic accuracy:")
        lines.append(f"  {'Topic':<12} {'Correct':>7} {'Total':>5} {'Accuracy':>9}")
        lines.append(f"  {'-' * 12} {'-' * 7:>7} {'-' * 5:>5} {'-' * 9:>9}")
        for ts in sorted(stats.topics, key=lambda t: -t.accuracy):
            lines.append(
                f"  {ts.topic:<12} {ts.correct:>7} {ts.total:>5} "
                f"{ts.accuracy * 100:>8.1f}%"
            )
    return "\n".join(lines)
