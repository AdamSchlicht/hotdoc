# Notes

## How I approached it


## Judgement calls and assumptions

- **Bookings with no outcome.** Not every booking has a final `cancelled`, `arrived` or `no_show` event yet. These still count in `total_bookings` but in none of the three outcome columns, so `cancelled + attended + no_shows` can be less than `total_bookings`.


## Where the AI got it wrong, and how I caught it


## How I checked the numbers


## What I'd do with another hour

