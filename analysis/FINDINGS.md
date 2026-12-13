# Approval history: findings

Data: `approval_history.csv`, 1 March – 30 November 2026. Code: `analysis/analysis.py`
(run `python analysis/analysis.py` to reproduce every number below).

**Cleaning.** Removed 25 exact duplicate rows (1,279 → 1,254). Converted all timestamps
(a mix of +03:00 and UTC) to Riyadh time, so Friday and Saturday are judged locally.
Excluded 5 stage decisions recorded *before* they arrived from stage timings, since their
true times are unknown. 17 reports were still in progress on 30 November: their finished
stages are used, but they are left out of end-to-end totals. Times are business days
(Sunday–Thursday, full 24 hours).

## 1. Which stage is the bottleneck?

| Stage | Decisions | Median | 90th pct. | Over 2 days | Share of all waiting |
|---|---|---|---|---|---|
| Internal review | 476 | 0.96 | 1.84 | 5% | 17% |
| Client review | 410 | 1.96 | 4.29 | 44% | 43% |
| **Client approval** | 363 | **2.97** | **5.98** | **71%** | 39% |

**Client approval is the bottleneck for a typical report:** its median is three times Internal
review's, and 71% of its decisions take over 2 business days. Client review holds the most
*total* waiting, but because of 17 extreme stalls (over 10 business days, mostly arriving in
July–August), not because it is usually slow.

## 2. Did the reminders (from 1 September) make approvals faster?

**No evidence that they did.** Reports first submitted after 1 September did finish faster
(median 7.85 → 5.94 business days), but they were also much smaller (median 7 → 3 sections),
and smaller reports are faster anyway. Comparing reports of similar size, there is no
consistent improvement:

| Report size | Before | After |
|---|---|---|
| 1–3 sections | 5.71 | 5.76 |
| 4–7 sections | 8.75 | 9.88 |
| 8–12 sections | 8.78 | 7.98 |

Stage-by-stage medians within each size group are also essentially unchanged. Caveats: this
is a before/after comparison, not an experiment; the after-period has few medium and large
reports; and unfinished late-November reports are excluded, which slightly flatters the
after-period.

## 3. Recommendation

**Give every client stage a named backup approver, who can act once a stage has waited
3 business days.** Reminders only nudge the same person; the data suggests the delay is that
only one person can act (an absent or overloaded approver), which a backup fixes.

**How to measure it:** pilot with a randomly chosen half of clients for 8–12 weeks, keeping
the other half unchanged over the same period. Compare median and 90th-percentile
client-stage business days **within the same report-size group**, and the number of stage
visits over 5 business days. Guardrail: the client-stage return rate should not rise.