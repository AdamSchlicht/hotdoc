---
name: profile-source
description: Profile raw source data against its data dictionary before any modelling. Use when starting on a new source, when the data dictionary might be wrong, or when output numbers look off.
context: fork
model: sonnet
---

# Profile a source against its data dictionary

Goal: find every place the data disagrees with its documentation, so I can decide how to handle it. You report; I decide.

## Rules
- Query the raw files directly (DuckDB in Python is fine). Don't go through the dbt models, so the profile reflects the raw data.
- Don't change any models, tests or data.
- Don't decide how to handle anything you find. Report it and wait for me.
- Don't print patient-level rows. Use counts and example IDs (booking or event IDs), never patient identifiers.

## Steps
For each source table:

1. **Shape**: row count, column names, and the type the loader inferred for each column. Flag any column whose inferred type doesn't match what the dictionary implies (for example a timestamp read as text).
2. **Keys**: for every column the dictionary calls unique, count duplicates. If rows are duplicated, check whether they are exact copies or differ in some columns.
3. **Nulls**: null or empty count per column. Compare with when the dictionary says each column should be set, and count rows that break that rule in either direction.
4. **Categorical values**: distinct values with counts for every categorical column. Flag anything not in the documented list, including differences in case or whitespace.
5. **Timestamps**: min and max, the formats present, and any values that fail to parse. Compare related timestamps (for example when something happened versus when it was received) and count rows where their order looks wrong.
6. **Relationships**: keys in one table with no match in the other, in both directions.
7. **Event tables**: group events by the entity they belong to. Check each entity's sequence against the documented lifecycle and count entities by pattern, such as:
   - missing a start event, or more than one
   - more than one end event, or conflicting end events
   - events after the end event
   - values that should be constant for an entity but change between its events
   - events whose order differs depending on which timestamp you sort by
   Give the count for each pattern and two or three example entity IDs.

## Output
Write the report to `docs/profiling.md` as a table:

| Area | Dictionary says | Data shows | Count | Example IDs |
|---|---|---|---|---|

Finish with a short list: "Decisions needed", one line per issue. Then stop and wait for me.
