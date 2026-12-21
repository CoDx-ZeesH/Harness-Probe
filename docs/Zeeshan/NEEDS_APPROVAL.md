# Decisions That Need Approval

**Last updated:** 2026-12-21

Work continues while these are open, but each one must be agreed before its deadline. When one is settled, write the decision and the date in the Status column.

| # | What | Who | Before | Status |
|---|---|---|---|---|
| 1 | Review of PR #1, which was merged without a teammate's review | Sachin | Week-3 freeze | Open |
| 2 | Hashing details: the `provisional` entries in [golden_vectors.json](../../contracts/fixtures/ct1/golden_vectors.json), especially those marked PROPOSAL | Sachin | The Java hashing is written | Open |
| 3 | `BUSY` and the busy-slot count come from Python's own count | Sachin | Week-3 freeze | Open |
| 4 | Token counts are empty when `finish_reason` is `error` | Sachin | Week-3 freeze | Open |
| 5 | Settings the server does not report are accepted as Java declared them | Sachin | Week-3 freeze | Open |
| 6 | An empty grammar is rejected with `BAD_REQUEST` | Sachin | Week-3 freeze | Open |
| 7 | Pin `llama.cpp` build `b13368` | Whole team | Any data collection | Open |
| 8 | Start the server with `--no-cache-prompt` and `--min-p 0` | Sachin | Any data collection | Open |
| 9 | Accept that parallel requests can change replies slightly | Whole team | Any data collection | Open |
| 10 | How to score a reply cut off by the context limit | Nikhil | Week-3 freeze | Open |

The measurements behind items 5 to 10 are in [week2_smoke.md](../week2_smoke.md).
