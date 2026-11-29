# Take-home: clinic no-show metrics

This should take about an hour. Everything in it is made up: the company, the clinics, the patients and the data. None of it is based on HotDoc's systems.

## The scenario

You've joined the data team at a company that runs an online booking app for GP clinics around Australia. Clinics want a daily view of their appointments: how many were booked, cancelled, attended and missed. The product team wants the same numbers to track no-show rates across the network.

Your job is to build the model that feeds both.

## Use AI

Please use AI tools, whichever ones you normally work with. We care about how you direct them as much as what comes out: what you ask for, what you check, and what you catch when the agent gets something wrong. Your NOTES.md and agent configuration are part of the submission.

## What to build

A model called `clinic_daily_metrics`, with one row per clinic per appointment date (only dates with at least one booking). Running `python run.py` must write it to `output/clinic_daily_metrics.csv`.

| Column | Definition |
| --- | --- |
| `clinic_id` | The clinic. |
| `appointment_date` | The date of the appointment as the clinic sees it on their calendar, as YYYY-MM-DD. |
| `total_bookings` | Bookings whose appointment ended up on this date. Count each booking once. |
| `cancelled` | How many of those were cancelled. |
| `attended` | How many of those the patient turned up to. |
| `no_shows` | How many of those the patient missed. |
| `no_show_rate` | `no_shows / (attended + no_shows)`. Leave it blank when that's 0 / 0. |
| `avg_lead_time_days` | Average number of days between when each booking was first made and when its appointment starts. |

Rounding doesn't matter much. Four decimal places for the rate and two for lead time is plenty.

## The data

There are two CSV files in `data/`. All timestamps are UTC, in ISO 8601 format with a `Z` suffix.

The tables below are the team's data dictionary. Like most data documentation, it's a good guide to what should be in the data, but it isn't guaranteed to be complete or up to date. If you find the data doesn't match it, decide how to handle that and tell us in NOTES.md.

`clinics.csv` has one row per clinic.

| Column | Meaning |
| --- | --- |
| `clinic_id` | Unique clinic ID. |
| `clinic_name` | Display name. |
| `city`, `state` | Where the clinic is. |
| `timezone` | IANA timezone name, for example `Australia/Perth`. |

`booking_events.csv` has one row per event in a booking's life.

| Column | Meaning |
| --- | --- |
| `event_id` | Unique event ID. |
| `booking_id` | The booking the event belongs to. |
| `clinic_id` | The clinic the booking is with. |
| `patient_id` | Pseudonymous patient ID. Only set on `booked` events. |
| `event_type` | `booked`, `rescheduled`, `cancelled`, `arrived` or `no_show`. |
| `occurred_at` | When the event happened. |
| `ingested_at` | When our ingestion service received it. |
| `appointment_start` | The appointment's scheduled start. Set on `booked` and `rescheduled` events only. On a `rescheduled` event it's the new time. |

The booking lifecycle is meant to work like this: a booking starts with one `booked` event, can be rescheduled any number of times, and finishes with one of `cancelled`, `arrived` or `no_show`. Expect the kinds of quirks you'd find in a real event feed.

## Getting started

You'll need Python 3.11 to 3.13 (we tested on 3.12).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py                      # builds the project, writes output/clinic_daily_metrics.csv
python check_output.py             # checks the output's shape, not whether the numbers are right
```

Do this before you start the clock. The first run builds an empty stub, so `check_output.py` will tell you there are no rows. That's expected.

The project uses dbt with DuckDB, so there's no database to install. The sources are set up in `dbt_project/models/sources.yml`, and there are pass-through staging models to start from. If you'd rather not use dbt, plain SQL or Python is fine, as long as `python run.py` still writes the output file.

If dbt fails with an error about DuckDB's `icu` extension, run this once with internet access and try again:

```bash
python -c "import duckdb; duckdb.sql('INSTALL icu')"
```

## Ground rules

- Spend about an hour - no need to over engineer this. 
- We'll run `python run.py` from a clean copy of your repo, on a machine set to UTC, against a different dataset with the same columns. Don't hard-code anything to this data.
- Keep patient identifiers out of the output.
- Where the data leaves a decision to you, make it, and note what you chose and why in NOTES.md.
- There's no need for orchestration, deployment or a dashboard.

## What to send us

- Your repo, including the git history. Commit as you go, we may read the history.
- NOTES.md, filled in.
- Any agent instructions or configuration you used: CLAUDE.md, AGENTS.md, Cursor rules, skills, saved prompts. If your tool can export the session transcript, include that too.

SUBMISSION: send us a link to your github/gitlab/etc repo or just send as a zip to: kate.mcgreavy@hotdoc.com.au

## What happens next

If your submission works, the next step is a 90-minute session with two of our engineers. You'll extend this solution live on your own laptop, with your own AI tools, talking us through what you're doing as you go. The requirements will change partway through, on purpose.

Questions? Contact Kate via kate.mcgreavy@hotdoc.com.au. 
