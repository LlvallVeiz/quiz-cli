"""Tests for quiz-cli: models, bank, scoring, shuffle, review queue,
stats, and CLI smoke tests."""

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from quiz_cli.bank import QuestionBank
from quiz_cli.models import Question
from quiz_cli.quiz import order_questions, score_answers
from quiz_cli.review import (
    load_results,
    record_run,
    update_review,
)
from quiz_cli.stats import compute_stats

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_BANK = ROOT / "banks" / "sample.json"


def make_bank() -> QuestionBank:
    return QuestionBank(
        questions=[
            Question(id="m-1", topic="math", qtype="multiple_choice",
                     text="2 + 2?", options=["3", "4", "5"],
                     correct_index=1),
            Question(id="m-2", topic="math", qtype="multiple_choice",
                     text="3 + 3?", options=["5", "6", "7"],
                     correct_index=1),
            Question(id="p-1", topic="python", qtype="true_false",
                     text="Python is a programming language.",
                     correct_index=0),
            Question(id="p-2", topic="python", qtype="short_answer",
                     text="Capital of France?",
                     accepted_answers=["Paris"]),
        ]
    )


class TestModels(unittest.TestCase):
    def test_mcq_validation(self):
        with self.assertRaises(ValueError):
            Question(id="x", topic="t", qtype="multiple_choice",
                     text="?", options=["only one"], correct_index=0)
        with self.assertRaises(ValueError):
            Question(id="x", topic="t", qtype="multiple_choice",
                     text="?", options=["a", "b"], correct_index=2)

    def test_short_answer_validation(self):
        with self.assertRaises(ValueError):
            Question(id="x", topic="t", qtype="short_answer",
                     text="?", accepted_answers=[])

    def test_short_answer_matching(self):
        q = Question(id="x", topic="t", qtype="short_answer",
                     text="?", accepted_answers=["Paris"])
        self.assertTrue(q.check_answer("paris"))
        self.assertTrue(q.check_answer("  Paris  "))
        self.assertFalse(q.check_answer("London"))

    def test_mcq_answer_forms(self):
        q = Question(id="x", topic="t", qtype="multiple_choice",
                     text="?", options=["red", "green", "blue"],
                     correct_index=1)
        self.assertTrue(q.check_answer("b"))
        self.assertTrue(q.check_answer("2"))
        self.assertTrue(q.check_answer("green"))
        self.assertFalse(q.check_answer("a"))
        self.assertFalse(q.check_answer("red"))


class TestBank(unittest.TestCase):
    def test_round_trip(self):
        bank = make_bank()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bank.json"
            bank.save(path)
            loaded = QuestionBank.load(path)
        self.assertEqual(len(loaded), len(bank))
        for orig, back in zip(bank.questions, loaded.questions):
            self.assertEqual(orig.to_dict(), back.to_dict())

    def test_topics_and_filter(self):
        bank = make_bank()
        self.assertEqual(bank.topics(), ["math", "python"])
        self.assertEqual(len(bank.list_questions("math")), 2)
        self.assertEqual(len(bank.list_questions("nope")), 0)

    def test_duplicate_id_rejected(self):
        bank = make_bank()
        with self.assertRaises(ValueError):
            bank.add_question(Question(
                id="m-1", topic="math", qtype="true_false",
                text="dup?", correct_index=0))

    def test_sample_bank_loads_and_answers_are_correct(self):
        bank = QuestionBank.load(SAMPLE_BANK)
        self.assertEqual(len(bank), 12)
        self.assertEqual(bank.topics(), ["python", "math", "science"])
        for q in bank.questions:
            # Every sample question must have a reachable correct answer.
            if q.qtype == "short_answer":
                self.assertTrue(q.check_answer(q.accepted_answers[0]))
            else:
                self.assertTrue(
                    q.check_answer(str(q.correct_index + 1)))


class TestScoring(unittest.TestCase):
    def test_all_correct(self):
        bank = make_bank()
        result = score_answers(bank, {
            "m-1": "b", "m-2": "2", "p-1": "a", "p-2": "Paris"})
        self.assertEqual(result.score, 4)
        self.assertEqual(result.total, 4)
        self.assertEqual(result.missed_ids, [])

    def test_half_correct(self):
        bank = make_bank()
        result = score_answers(bank, {
            "m-1": "b", "m-2": "a", "p-1": "a", "p-2": "Berlin"})
        self.assertEqual(result.score, 2)
        self.assertEqual(sorted(result.missed_ids), ["m-2", "p-2"])

    def test_wrong_answers_score_zero(self):
        bank = make_bank()
        result = score_answers(bank, {
            "m-1": "a", "m-2": "a", "p-1": "b", "p-2": "Rome"})
        self.assertEqual(result.score, 0)
        self.assertEqual(len(result.missed_ids), 4)

    def test_missing_answers_count_wrong(self):
        bank = make_bank()
        result = score_answers(bank, {"m-1": "b"})
        self.assertEqual(result.score, 1)
        self.assertEqual(len(result.missed_ids), 3)

    def test_per_topic_breakdown(self):
        bank = make_bank()
        result = score_answers(bank, {
            "m-1": "b", "m-2": "a", "p-1": "a", "p-2": "Paris"})
        self.assertEqual(result.per_topic["math"], {"correct": 1, "total": 2})
        self.assertEqual(result.per_topic["python"],
                         {"correct": 2, "total": 2})


class TestShuffle(unittest.TestCase):
    def test_same_seed_same_order(self):
        bank = make_bank()
        qs = bank.list_questions()
        first = [q.id for q in order_questions(qs, shuffle=True, seed=42)]
        second = [q.id for q in order_questions(qs, shuffle=True, seed=42)]
        self.assertEqual(first, second)

    def test_different_seed_different_order(self):
        # 12 questions make a coincidental identical order unlikely.
        bank = QuestionBank.load(SAMPLE_BANK)
        qs = bank.list_questions()
        a = [q.id for q in order_questions(qs, shuffle=True, seed=1)]
        b = [q.id for q in order_questions(qs, shuffle=True, seed=2)]
        self.assertNotEqual(a, b)

    def test_no_shuffle_keeps_order(self):
        bank = make_bank()
        qs = bank.list_questions()
        self.assertEqual(
            [q.id for q in order_questions(qs)],
            [q.id for q in qs])


class TestReviewQueue(unittest.TestCase):
    def test_wrong_answers_land_in_queue(self):
        bank = make_bank()
        result = score_answers(bank, {
            "m-1": "a", "m-2": "b", "p-1": "a", "p-2": "Paris"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            record_run(path, result)
            data = load_results(path)
        self.assertEqual(set(data["review"]), {"m-1"})
        self.assertEqual(data["review"]["m-1"]["correct_streak"], 0)

    def test_two_correct_answers_clear_item(self):
        bank = make_bank()
        result = score_answers(bank, {"m-1": "a"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            record_run(path, result)
            streak = update_review(path, "m-1", True)
            self.assertEqual(streak, 1)
            self.assertIn("m-1", load_results(path)["review"])
            streak = update_review(path, "m-1", True)
            self.assertEqual(streak, 0)
            self.assertNotIn("m-1", load_results(path)["review"])

    def test_wrong_answer_resets_streak(self):
        bank = make_bank()
        result = score_answers(bank, {"m-1": "a"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            record_run(path, result)
            update_review(path, "m-1", True)
            streak = update_review(path, "m-1", False)
            self.assertEqual(streak, 0)
            self.assertIn("m-1", load_results(path)["review"])


class TestStats(unittest.TestCase):
    def _history(self, runs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            path.write_text(json.dumps({"runs": runs, "review": {}}),
                            encoding="utf-8")
            return compute_stats(str(path))

    def test_best_worst_topic(self):
        stats = self._history([{
            "date": date.today().isoformat(), "total": 4, "correct": 3,
            "per_topic": {
                "math": {"correct": 1, "total": 2},
                "python": {"correct": 2, "total": 2},
            },
            "results": [],
        }])
        self.assertEqual(stats.best_topic, "python")
        self.assertEqual(stats.worst_topic, "math")
        self.assertEqual(stats.total_runs, 1)
        self.assertAlmostEqual(stats.overall_accuracy, 0.75)

    def test_streak_consecutive_days(self):
        today = date.today()
        runs = [{
            "date": (today - timedelta(days=i)).isoformat(),
            "total": 1, "correct": 1,
            "per_topic": {"math": {"correct": 1, "total": 1}},
            "results": [],
        } for i in range(3)]
        stats = self._history(runs)
        self.assertEqual(stats.streak_days, 3)

    def test_streak_broken_by_gap(self):
        today = date.today()
        runs = [
            {"date": today.isoformat(), "total": 1, "correct": 1,
             "per_topic": {}, "results": []},
            {"date": (today - timedelta(days=3)).isoformat(),
             "total": 1, "correct": 1, "per_topic": {}, "results": []},
        ]
        stats = self._history(runs)
        self.assertEqual(stats.streak_days, 1)

    def test_streak_counts_from_yesterday(self):
        today = date.today()
        runs = [{
            "date": (today - timedelta(days=i)).isoformat(),
            "total": 1, "correct": 1,
            "per_topic": {}, "results": [],
        } for i in (1, 2)]
        stats = self._history(runs)
        self.assertEqual(stats.streak_days, 2)

    def test_empty_history(self):
        stats = self._history([])
        self.assertEqual(stats.total_runs, 0)
        self.assertIsNone(stats.best_topic)
        self.assertEqual(stats.streak_days, 0)


class TestCliSmoke(unittest.TestCase):
    def _run_cli(self, *args, **kwargs):
        return subprocess.run(
            [sys.executable, "-m", "quiz_cli.cli", *args],
            cwd=ROOT, capture_output=True, text=True, **kwargs)

    def test_list_exits_zero(self):
        proc = self._run_cli("list")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("py-01", proc.stdout)

    def test_stats_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run_cli(
                "stats", "--results", str(Path(tmp) / "results.json"))
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Total runs:", proc.stdout)

    def test_run_with_piped_answers(self):
        # 2 questions, both answered correctly via stdin.
        with tempfile.TemporaryDirectory() as tmp:
            results = str(Path(tmp) / "results.json")
            proc = subprocess.run(
                [sys.executable, "-m", "quiz_cli.cli", "run",
                 "--limit", "2", "--results", results],
                cwd=ROOT, input="5\ndef\n", capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0)
            self.assertIn("Score: 2/2", proc.stdout)
            data = json.loads(Path(results).read_text(encoding="utf-8"))
            self.assertEqual(len(data["runs"]), 1)
            self.assertEqual(data["review"], {})


if __name__ == "__main__":
    unittest.main()
