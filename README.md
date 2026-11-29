# quiz-cli

A small command-line quiz runner. Pick a JSON question bank, answer
questions, review the ones you missed until you get them right twice,
and track your accuracy and streak over time.

Python 3.12, standard library only — no third-party dependencies.

## Quick start

```bash
# List the questions in the sample bank
python -m quiz_cli.cli list

# Start a quiz (10 questions max, shuffled)
python -m quiz_cli.cli run --shuffle --limit 10

# Quiz only the math topic, 30 seconds per question
python -m quiz_cli.cli run --topic math --timed 30

# Re-ask the questions you missed
python -m quiz_cli.cli review

# See your stats
python -m quiz_cli.cli stats
```

Results are stored in `~/.quiz-cli/results.json` by default; pass
`--results <path>` to any subcommand to use a different file
(useful for tests or separate profiles).

## Question types

| Type | How to answer |
| --- | --- |
| `multiple_choice` | Option letter (`b`), 1-based number (`2`), or the option text (`green`) |
| `true_false` | `a`/`1`/`True` for True, `b`/`2`/`False` for False |
| `short_answer` | Free text; matched case-insensitively, whitespace-trimmed |

## Bank JSON format

A bank is a JSON file with a name, an optional description, and a
list of questions. See `banks/sample.json` (12 questions across the
`python`, `math`, and `science` topics) for a complete example.

```json
{
  "name": "Sample bank",
  "description": "Starter set",
  "questions": [
    {
      "id": "py-01",
      "topic": "python",
      "type": "multiple_choice",
      "text": "What does len('hello') return in Python?",
      "options": ["4", "5", "6", "0"],
      "correct_index": 1,
      "explanation": "len() counts characters: h, e, l, l, o is 5."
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
```

Rules enforced when a bank is loaded:

- Every question needs a unique `id`, a `topic`, and `text`.
- `multiple_choice`: at least 2 `options`, and `correct_index`
  (0-based) must point at one of them.
- `true_false`: `correct_index` is `0` (True) or `1` (False);
  `options` is filled in automatically.
- `short_answer`: at least one entry in `accepted_answers`.

## Commands

```
quiz-cli run [--bank FILE] [--topic TOPIC] [--shuffle] [--seed N]
             [--timed SECONDS] [--limit N] [--results FILE]
quiz-cli review [--bank FILE] [--results FILE]
quiz-cli stats [--results FILE]
quiz-cli add [--bank FILE]
quiz-cli list [--bank FILE] [--topic TOPIC]
```

- `run` — start a quiz. `--shuffle` randomises the order;
  `--seed` makes the shuffle deterministic (same seed, same order).
  `--timed` sets a per-question time limit in seconds; a question
  that times out counts as wrong. `--limit` caps the number of
  questions. After the run, the result is appended to the results
  history and missed questions go into the review queue.
- `review` — re-ask every question currently in the review queue.
- `stats` — print totals, overall accuracy, best/worst topics, the
  current streak, and a per-topic accuracy table.
- `add` — interactively add a question to a bank (prompts for type,
  topic, text, options/answers, and the correct one).
- `list` — print every question in a bank, optionally filtered by
  `--topic`, with the correct answer for each.

## Scoring, review, and streak rules

- **Scoring:** 1 point per correct answer. Unanswered and timed-out
  questions score 0. The final score is shown with a per-topic
  breakdown (`topic: correct/total`).
- **Review queue:** every question you miss is saved in the results
  file with a `correct_streak` of 0. Each time you answer it
  correctly in `review`, the streak goes up by 1; a wrong answer
  resets it to 0. The question leaves the queue only after **two
  consecutive correct answers** — one lucky retry is not enough.
- **Streak:** the number of consecutive days with at least one
  completed run. A run today starts the count at today; if your last
  run was yesterday, the streak still counts (you have not missed a
  day yet). A gap of two or more days resets it to 0.
- **Best/worst topic:** ranked by accuracy; ties are broken by most
  questions answered, then alphabetically, so the result is
  deterministic.

## Project layout

```
quiz-cli/
├── quiz_cli/
│   ├── __init__.py     package metadata
│   ├── cli.py          argparse entry point (python -m quiz_cli.cli)
│   ├── models.py       Question dataclasses + validation + answering
│   ├── bank.py         QuestionBank: load/save JSON, topics, filters
│   ├── quiz.py         run_quiz (interactive) + score_answers (pure)
│   ├── review.py       review queue + results history JSON
│   └── stats.py        stats aggregation + table formatting
├── banks/
│   └── sample.json     12 questions: python, math, science
├── tests/
│   └── test_quiz_cli.py
└── README.md
```

## Tests

```bash
python -m unittest discover -s tests -v
```
