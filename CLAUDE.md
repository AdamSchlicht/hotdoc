# CLAUDE.md

## What this project is
A dbt + DuckDB project that builds `clinic_daily_metrics`: one row per clinic
per appointment date. Column definitions are in README.md.

## Source of truth
- The spec is the column definitions in README.md plus the "Judgement calls"
  section in NOTES.md.
- Tests must match the spec. If the code, tests and spec disagree, stop and ask me.
- Never edit README.md.

## How we work
1. Plan before coding. For anything non-trivial, propose an approach and wait
   for my go-ahead.
2. Profile before modelling (use /profile-source). Don't trust the data
   dictionary until the data confirms it.
3. When the data or the spec leaves a decision open, give me two or three
   options with trade-offs and your recommendation. I decide. Never make a
   judgement call silently.
4. Tests first. Write or update a dbt unit test for each decision before
   changing the model, and show me the expected output before running it.
5. Make the smallest change that makes the tests pass.
6. Never weaken, delete or edit a test to make it pass without asking me.
7. After every change, run `python run.py` and `python check_output.py`
   (use `.venv/bin/python`; the venv isn't activated in Claude's shell).
   Don't say you're done until both pass (a hook enforces this).
8. After any model change, run /verify-metrics.

## Data rules
- Raw timestamps are UTC. Output dates are as the clinic sees them on its
  calendar, using the clinic's timezone.
- Don't hard-code anything specific to this dataset (IDs, dates, offsets,
  counts). It will run against a different dataset.
- Drop patient identifiers as early as possible. They must never appear in
  the mart or in any file you write.
- Don't print raw patient-level rows in your replies. Use counts, aggregates
  and booking IDs.

## dbt conventions
- Layers: staging (clean, one model per source), intermediate (business
  logic), marts (final output).
- Use ref() and source(). No hard-coded paths or table names.
- Keep the mart's name, grain and column names exactly as in README.md.
- Unit tests go in YAML next to the model they test.
- Write clear SQL with CTEs, and comment on why, not what.

## Git
- Small commits after each green step, with messages that explain why.
- Never commit output/, the warehouse file or .venv.

## Corrections log
- When I correct you, add a one-line entry to docs/ai-log.md: what was
  wrong and how it was caught.