---
name: verify-metrics
description: Independently recompute the output metrics from the raw data and compare them with the dbt output. Use after any change to the model, and before calling the work done.
---

# Verify the output independently

Goal: a second, independent calculation that agrees with the dbt model. If the two disagree, one of them is wrong, and I want to know which and why.

## Rules
- Don't read the dbt model SQL. Work only from the spec: the column definitions in README.md and the "Judgement calls" in NOTES.md. This keeps the check independent of any mistake in the model.
- Use plain Python (standard library: `csv`, `datetime`, `zoneinfo`), not SQL or DuckDB, so a different engine checks the result.
- Don't change the model, tests or spec. Report only.
- Don't print patient identifiers.

## Steps
1. Read the spec. List the rules you're applying, one line each, so I can check you've understood them.
2. Write or update `scripts/verify_metrics.py`. It should read the raw CSVs in `data/`, apply the rules, compute every output column for every clinic and appointment date, and write `output/verify_metrics.csv`. It must work on any dataset with the same columns, with nothing hard-coded.
3. Run `python run.py`, then `python scripts/verify_metrics.py`.
4. Compare `output/clinic_daily_metrics.csv` with `output/verify_metrics.csv`:
   - keys present in one file but not the other
   - integer columns that differ
   - rates and averages that differ by more than 0.0001 and 0.01
   - blanks in one file where the other has a value

## Output
Report:
- whether the two match, with counts of matching and mismatched rows
- for each mismatch: clinic, date, column, both values, and two or three example booking IDs that explain it
- which side you think is wrong, and why, with reference to the spec

Then stop and wait for me.
