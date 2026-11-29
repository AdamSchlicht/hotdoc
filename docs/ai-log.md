# AI corrections log

One line per correction: what was wrong, and how it was caught.

- 2026-11-29: I listed "bookings with no outcome" as an open question instead of accepting that outcomes can add up to less than total_bookings (README's grain and check_output.py's `<=` already allow it). Caught by the user reviewing my plan.
