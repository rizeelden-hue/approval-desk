"""Part 2: analysis of approval_history.csv.

Run from the project folder with:   python analysis/analysis.py
"""
from pathlib import Path

import pandas as pd

CSV_PATH = Path(__file__).resolve().parent / "approval_history.csv"

# ---------- Step 1: load and look ----------
raw = pd.read_csv(CSV_PATH)

print("Rows, columns:", raw.shape)
print()
print(raw.head(3).to_string())
print()
print("Empty cells per column:")
print(raw.isna().sum().to_string())
print()
print("Fully duplicated rows:", raw.duplicated().sum())
print("Repeated decision_id values:", raw["decision_id"].duplicated().sum())
print()
print("Decisions:", raw["decision"].value_counts().to_dict())
print("Stages:", raw["stage"].value_counts().sort_index().to_dict())
print("Reports:", raw["report_id"].nunique())



# ---------- Step 2: clean ----------
# 2a. Exact duplicate rows are export glitches: keep one copy.
df = raw.drop_duplicates().copy()

# 2b. Timestamps use two formats (+03:00 and Z). Parse both into real
#     moments in time, then show them in Riyadh time (the firm's working
#     week, Sunday to Thursday, is judged in local time).
for col in ["arrived_at", "decided_at"]:
    df[col] = pd.to_datetime(df[col], utc=True, format="ISO8601").dt.tz_convert("Asia/Riyadh")

# 2c. A decision can't happen before the version arrived: flag those rows.
df["valid_time"] = df["decided_at"] >= df["arrived_at"]

print()
print("After removing duplicates:", len(df), "rows")
print("Decided before it arrived (invalid):", (~df["valid_time"]).sum())
print(df.loc[~df["valid_time"], ["decision_id", "report_id", "stage", "arrived_at", "decided_at"]].to_string())

# 2d. Which reports reached final approval? (last decision = stage 3 approved)
df = df.sort_values(["report_id", "version", "stage"])
last = df.groupby("report_id").tail(1)
finished = last[(last["stage"] == 3) & (last["decision"] == "approved")]["report_id"]
print()
print("Reports finished:", len(finished), "| still in progress on 30 Nov:", df["report_id"].nunique() - len(finished))


# ---------- Step 3: business days ----------
DAY = pd.Timedelta(days=1)
WEEKEND = (4, 5)  # Python counts Monday as 0, so Friday = 4 and Saturday = 5


def business_days(start, end):
    """Time from start to end in business days (Sun-Thu count in full, Fri-Sat don't)."""
    if end < start:
        return float("nan")
    total = pd.Timedelta(0)
    current = start
    while current < end:
        next_midnight = current.normalize() + DAY
        piece_end = min(end, next_midnight)   # never go past midnight in one step
        if current.weekday() not in WEEKEND:
            total += piece_end - current      # count this piece only on a working day
        current = piece_end
    return total / DAY


df["turnaround"] = [business_days(a, d) for a, d in zip(df["arrived_at"], df["decided_at"])]

# ---------- Q1: which stage is the bottleneck? ----------
stages = df[df["valid_time"]]
q1 = stages.groupby(["stage", "stage_name"])["turnaround"].agg(
    decisions="count",
    median="median",
    mean="mean",
    p90=lambda x: x.quantile(0.9),
    over_2_days=lambda x: (x > 2).mean(),
    total_days="sum",
)
q1["share_of_all_waiting"] = q1["total_days"] / q1["total_days"].sum()
print()
print("Q1  Stage turnaround in business days")
print(q1.round(2).to_string())

very_slow = stages[stages["turnaround"] > 10]
print()
print("Stage visits over 10 business days, by stage:", very_slow["stage"].value_counts().to_dict())
print("...and by month they arrived:", very_slow["arrived_at"].dt.strftime("%b").value_counts().to_dict())


# ---------- Q2: did the reminders (from 1 September) help? ----------
REMINDERS_START = pd.Timestamp("2026-09-01", tz="Asia/Riyadh")
SIZE_BINS = [0, 3, 7, 12]
SIZE_LABELS = ["1-3 sections", "4-7 sections", "8-12 sections"]

# Each stage visit is "before" (all of it before 1 Sep), "after" (arrived on or after 1 Sep),
# or "straddle" (arrived before, decided after: only partly exposed to reminders, left out).
stages = stages.assign(
    period=pd.Series("straddle", index=stages.index)
    .mask(stages["decided_at"] < REMINDERS_START, "before")
    .mask(stages["arrived_at"] >= REMINDERS_START, "after"),
    size=pd.cut(stages["report_sections"], SIZE_BINS, labels=SIZE_LABELS),
)
print()
print("Q2  Stage visits per period:", stages["period"].value_counts().to_dict())

compare = stages[stages["period"] != "straddle"]
print()
print("Median business days per stage, before vs after (all reports):")
print(compare.pivot_table(index="stage", columns="period", values="turnaround", aggfunc="median")
      [["before", "after"]].round(2).to_string())

print()
print("Same, but comparing reports of similar size:")
print(compare.pivot_table(index=["stage", "size"], columns="period", values="turnaround",
                          aggfunc="median", observed=True)[["before", "after"]].round(2).to_string())

# End-to-end: first submission (version 1 arrives at stage 1) to final approval.
first_submit = df[(df["version"] == 1) & (df["stage"] == 1)].set_index("report_id")["arrived_at"]
final_rows = last[last["report_id"].isin(finished)].set_index("report_id")
totals = pd.DataFrame({
    "start": first_submit.loc[final_rows.index],
    "end": final_rows["decided_at"],
    "sections": final_rows["report_sections"],
    "final_time_valid": final_rows["valid_time"],
})
totals = totals[totals["final_time_valid"]]  # drops R-0147 (bad final timestamp)
totals["total_days"] = [business_days(s, e) for s, e in zip(totals["start"], totals["end"])]
totals["period"] = totals["start"].ge(REMINDERS_START).map({True: "after", False: "before"})
totals["size"] = pd.cut(totals["sections"], SIZE_BINS, labels=SIZE_LABELS)

print()
print("End-to-end business days, reports first submitted before vs after 1 Sep:")
print(totals.groupby("period")["total_days"].agg(["count", "median"]).loc[["before", "after"]].round(2).to_string())
print()
print("Same, comparing reports of similar size:")
print(totals.pivot_table(index="size", columns="period", values="total_days",
                         aggfunc=["median", "count"], observed=True).round(2).to_string())
print()
print("Median report size (sections), before vs after:",
      totals.groupby("period")["sections"].median()[["before", "after"]].to_dict())