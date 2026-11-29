"""quiz-cli: a small command-line quiz runner.

Subcommands:
  run     start a quiz (options: --bank, --topic, --shuffle, --seed,
          --timed, --limit, --results)
  review  re-ask missed questions from the review queue
  stats   show aggregated stats from the results history
  add     interactively add a question to a bank
  list    list banks / questions in a bank

Run as:  python -m quiz_cli.cli <subcommand> [options]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .bank import QuestionBank
from .models import Question
from .quiz import run_quiz
from .review import (
    default_results_path,
    record_run,
    run_review,
)
from .stats import compute_stats, format_stats

DEFAULT_BANK = Path(__file__).resolve().parent.parent / "banks" / "sample.json"


def _bank_path(args: argparse.Namespace) -> Path:
    return Path(args.bank) if args.bank else DEFAULT_BANK


def _results_path(args: argparse.Namespace) -> Path:
    return Path(args.results) if args.results else default_results_path()


def cmd_run(args: argparse.Namespace) -> int:
    bank = QuestionBank.load(_bank_path(args))
    timed = args.timed if args.timed and args.timed > 0 else None
    result = run_quiz(
        bank,
        topic=args.topic,
        shuffle=args.shuffle,
        seed=args.seed,
        timed=timed,
        limit=args.limit,
    )
    if result.total == 0:
        return 1
    record_run(_results_path(args), result)
    print(f"Results saved to {_results_path(args)}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    bank = QuestionBank.load(_bank_path(args))
    run_review(bank, _results_path(args))
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    stats = compute_stats(str(_results_path(args)))
    print(format_stats(stats))
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    bank_path = _bank_path(args)
    bank = QuestionBank.load(bank_path) if bank_path.exists() else QuestionBank()
    print("Add a question (Ctrl-C / Ctrl-D to cancel).")
    qtype = input("Type [multiple_choice/true_false/short_answer]: ").strip()
    if qtype not in ("multiple_choice", "true_false", "short_answer"):
        print(f"Unknown type: {qtype!r}")
        return 1
    topic = input("Topic: ").strip()
    text = input("Question text: ").strip()
    qid = input("ID (unique, e.g. py-13): ").strip()
    explanation = input("Explanation (optional): ").strip()
    kwargs: dict = {}
    if qtype in ("multiple_choice", "true_false"):
        if qtype == "multiple_choice":
            raw = input("Options, comma-separated: ")
            kwargs["options"] = [o.strip() for o in raw.split(",") if o.strip()]
        correct = input("Correct option (letter or 1-based number): ").strip()
        if correct.isdigit():
            kwargs["correct_index"] = int(correct) - 1
        elif len(correct) == 1 and correct.isalpha():
            kwargs["correct_index"] = ord(correct.lower()) - ord("a")
        else:
            print("Could not parse the correct option.")
            return 1
    else:
        raw = input("Accepted answers, comma-separated: ")
        kwargs["accepted_answers"] = [
            a.strip() for a in raw.split(",") if a.strip()
        ]
    try:
        question = Question(
            id=qid, topic=topic, qtype=qtype, text=text,
            explanation=explanation, **kwargs,
        )
    except ValueError as exc:
        print(f"Invalid question: {exc}")
        return 1
    try:
        bank.add_question(question)
    except ValueError as exc:
        print(f"Could not add question: {exc}")
        return 1
    bank.save(bank_path)
    print(f"Added {qid} to {bank_path}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    bank = QuestionBank.load(_bank_path(args))
    name = bank.name or str(_bank_path(args))
    print(f"Bank: {name} — {len(bank)} question(s)")
    if bank.description:
        print(f"  {bank.description}")
    for q in bank.list_questions(topic=args.topic):
        if q.qtype in ("multiple_choice", "true_false"):
            detail = "; ".join(
                f"{chr(ord('a') + i)}) {opt}"
                for i, opt in enumerate(q.options)
            )
        else:
            detail = "accepted: " + ", ".join(q.accepted_answers)
        print(f"  [{q.id}] ({q.topic}, {q.qtype}) {q.text}")
        print(f"      {detail}")
        print(f"      correct: {q.correct_answer_text}")
    if args.topic is None and bank.topics():
        print("Topics: " + ", ".join(bank.topics()))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="quiz-cli",
        description="Run quizzes from a JSON question bank, review "
                    "missed questions, and track your stats.",
    )
    # --results lives on each subcommand (after the subcommand name),
    # e.g. `quiz-cli run --results /tmp/r.json`.
    sub = parser.add_subparsers(dest="command", required=True)

    def _add_results_opt(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--results",
            default=None,
            help="results history JSON file "
                 "(default: ~/.quiz-cli/results.json)",
        )

    p_run = sub.add_parser("run", help="Start a quiz.")
    _add_results_opt(p_run)
    p_run.add_argument("--bank", default=None,
                       help="bank JSON file (default: banks/sample.json)")
    p_run.add_argument("--topic", default=None, help="only this topic")
    p_run.add_argument("--shuffle", action="store_true",
                       help="shuffle question order")
    p_run.add_argument("--seed", type=int, default=None,
                       help="shuffle seed (same seed = same order)")
    p_run.add_argument("--timed", type=int, default=None,
                       help="seconds allowed per question")
    p_run.add_argument("--limit", type=int, default=None,
                       help="max number of questions")
    p_run.set_defaults(func=cmd_run)

    p_review = sub.add_parser("review", help="Re-ask missed questions.")
    _add_results_opt(p_review)
    p_review.add_argument("--bank", default=None,
                          help="bank JSON file (default: banks/sample.json)")
    p_review.set_defaults(func=cmd_review)

    p_stats = sub.add_parser("stats", help="Show aggregated stats.")
    _add_results_opt(p_stats)
    p_stats.set_defaults(func=cmd_stats)

    p_add = sub.add_parser("add", help="Interactively add a question.")
    _add_results_opt(p_add)
    p_add.add_argument("--bank", default=None,
                       help="bank JSON file (default: banks/sample.json)")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="List questions in a bank.")
    _add_results_opt(p_list)
    p_list.add_argument("--bank", default=None,
                        help="bank JSON file (default: banks/sample.json)")
    p_list.add_argument("--topic", default=None, help="only this topic")
    p_list.set_defaults(func=cmd_list)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
