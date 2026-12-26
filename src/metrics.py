"""KPI and anomaly engine for the hospitality dashboard (SYNTHETIC / EXAMPLE DATA).

Turns the daily synthetic operations file into:
  - daily site-level records
  - weekly and site-level KPIs
  - automated alerts with the GBP/week cost of overstaffing and excess waste
  - results/summary_metrics.json, the single source for every headline number
    quoted in the README and the weekly digest.

KPI definitions
  Labour % of sales      = labour cost / revenue                 (target <= 30%)
  Sales per labour hour  = revenue / actual hours worked
  Rota variance          = (actual hours - scheduled hours) / scheduled hours
  Food waste % of sales  = waste cost / revenue                  (target <= 3.5%)
  Prime cost %           = (food COGS + labour cost) / revenue

Costing rules (transparent, so an owner can challenge them)
  Staffing standard      = the hours a site would need at its own typical
                           covers-per-labour-hour (site median across all days).
  Overstaffing cost      = hours worked above 105% of the standard x site average hourly rate.
  Understaffing gap      = hours worked below 90% of the standard (flagged as a service risk,
                           not costed, because lost sales cannot be observed in this data).
  Excess waste cost      = waste cost above the waste target % of that day's revenue.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "hospitality_ops_synthetic.csv"
SUMMARY = ROOT / "results" / "summary_metrics.json"

LABOUR_TARGET = 0.30
WASTE_TARGET = 0.035
OVERSTAFF_TOLERANCE = 1.05
UNDERSTAFF_TOLERANCE = 0.90
ROTA_VARIANCE_ALERT = 0.08  # +/-8% actual vs scheduled
WEEKS_PER_MONTH = 52 / 12

DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
OPS_COLS = ["covers", "revenue_gbp", "scheduled_hours", "actual_hours", "labour_cost_gbp", "food_cogs_gbp"]


def load_raw(path: Path = DATA) -> pd.DataFrame:
    df = pd.read_csv(path, comment="#")
    df["date"] = pd.to_datetime(df["date"])
    return df


def daily_site(raw: pd.DataFrame) -> pd.DataFrame:
    """Collapse the category rows to one row per site per day, keeping waste by category."""
    ops = raw.groupby(["date", "site"], as_index=False)[OPS_COLS].sum()
    waste = raw.pivot_table(index=["date", "site"], columns="waste_category",
                            values="waste_cost_gbp", aggfunc="sum", fill_value=0).reset_index()
    waste.columns.name = None
    waste = waste.rename(columns={"prep": "waste_prep_gbp", "spoilage": "waste_spoilage_gbp",
                                  "plate/overproduction": "waste_plate_gbp"})
    kg = raw.groupby(["date", "site"], as_index=False)["waste_kg"].sum()
    df = ops.merge(waste, on=["date", "site"]).merge(kg, on=["date", "site"])
    df["waste_cost_gbp"] = df[["waste_prep_gbp", "waste_spoilage_gbp", "waste_plate_gbp"]].sum(axis=1)
    df["day_of_week"] = df["date"].dt.day_name()
    df["week_start"] = df["date"] - pd.to_timedelta(df["date"].dt.dayofweek, unit="D")
    df["week_index"] = ((df["week_start"] - df["week_start"].min()).dt.days // 7) + 1
    df["covers_per_hour"] = df["covers"] / df["actual_hours"]
    return df.sort_values(["site", "date"]).reset_index(drop=True)


def add_costing(df: pd.DataFrame, waste_target: float = WASTE_TARGET) -> pd.DataFrame:
    """Add staffing standard, overstaffing cost, understaffing gap and excess waste cost."""
    df = df.copy()
    standard = df.groupby("site")["covers_per_hour"].median().rename("std_covers_per_hour")
    df = df.merge(standard, on="site")
    rate = (df.groupby("site")["labour_cost_gbp"].sum() / df.groupby("site")["actual_hours"].sum())
    df = df.merge(rate.rename("avg_hourly_rate"), on="site")
    df["standard_hours"] = df["covers"] / df["std_covers_per_hour"]
    df["overstaff_hours"] = (df["actual_hours"] - OVERSTAFF_TOLERANCE * df["standard_hours"]).clip(lower=0)
    df["overstaff_cost_gbp"] = df["overstaff_hours"] * df["avg_hourly_rate"]
    df["understaff_hours"] = (UNDERSTAFF_TOLERANCE * df["standard_hours"] - df["actual_hours"]).clip(lower=0)
    df["excess_waste_gbp"] = (df["waste_cost_gbp"] - waste_target * df["revenue_gbp"]).clip(lower=0)
    return df


def kpi_frame(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    g = df.groupby(by, as_index=False).agg(
        days=("date", "nunique"),
        covers=("covers", "sum"),
        revenue_gbp=("revenue_gbp", "sum"),
        scheduled_hours=("scheduled_hours", "sum"),
        actual_hours=("actual_hours", "sum"),
        labour_cost_gbp=("labour_cost_gbp", "sum"),
        food_cogs_gbp=("food_cogs_gbp", "sum"),
        waste_cost_gbp=("waste_cost_gbp", "sum"),
        waste_kg=("waste_kg", "sum"),
        waste_prep_gbp=("waste_prep_gbp", "sum"),
        waste_spoilage_gbp=("waste_spoilage_gbp", "sum"),
        waste_plate_gbp=("waste_plate_gbp", "sum"),
        overstaff_cost_gbp=("overstaff_cost_gbp", "sum"),
        understaff_hours=("understaff_hours", "sum"),
        excess_waste_gbp=("excess_waste_gbp", "sum"),
    )
    g["labour_pct"] = g["labour_cost_gbp"] / g["revenue_gbp"]
    g["splh"] = g["revenue_gbp"] / g["actual_hours"]
    g["rota_variance_pct"] = (g["actual_hours"] - g["scheduled_hours"]) / g["scheduled_hours"]
    g["waste_pct"] = g["waste_cost_gbp"] / g["revenue_gbp"]
    g["prime_cost_pct"] = (g["food_cogs_gbp"] + g["labour_cost_gbp"]) / g["revenue_gbp"]
    g["avg_spend_gbp"] = g["revenue_gbp"] / g["covers"]
    return g


def weekly_site(df: pd.DataFrame) -> pd.DataFrame:
    return kpi_frame(df, ["week_start", "week_index", "site"])


def weekly_total(df: pd.DataFrame) -> pd.DataFrame:
    return kpi_frame(df, ["week_start", "week_index"])


def site_summary(df: pd.DataFrame) -> pd.DataFrame:
    return kpi_frame(df, ["site"])


def rota_by_day(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["site", "day_of_week"], as_index=False).agg(
        scheduled_hours=("scheduled_hours", "mean"),
        actual_hours=("actual_hours", "mean"),
        standard_hours=("standard_hours", "mean"),
        covers=("covers", "mean"),
        revenue_gbp=("revenue_gbp", "sum"),
        labour_cost_gbp=("labour_cost_gbp", "sum"),
        overstaff_cost_gbp=("overstaff_cost_gbp", "sum"),
        understaff_hours=("understaff_hours", "sum"),
    )
    g["rota_variance_pct"] = (g["actual_hours"] - g["scheduled_hours"]) / g["scheduled_hours"]
    g["vs_standard_pct"] = (g["actual_hours"] - g["standard_hours"]) / g["standard_hours"]
    g["labour_pct"] = g["labour_cost_gbp"] / g["revenue_gbp"]
    g["day_of_week"] = pd.Categorical(g["day_of_week"], DAY_ORDER, ordered=True)
    return g.sort_values(["site", "day_of_week"]).reset_index(drop=True)


# --------------------------------------------------------------------------- alerts
def build_alerts(df: pd.DataFrame, labour_target: float = LABOUR_TARGET,
                 waste_target: float = WASTE_TARGET, weeks: int = 4) -> pd.DataFrame:
    """Rule-based alerts over the most recent weeks (default: last 4).

    Each alert carries a severity, the metric, and an estimated GBP per week impact
    where one can be costed from the data.
    """
    last_week = df["week_index"].max()
    recent = df[df["week_index"] > last_week - weeks].copy()
    if waste_target != WASTE_TARGET:
        recent["excess_waste_gbp"] = (recent["waste_cost_gbp"] - waste_target * recent["revenue_gbp"]).clip(lower=0)
    n_weeks = recent["week_index"].nunique()
    alerts: list[dict] = []

    # 1. Site labour % above target
    for site, g in recent.groupby("site"):
        lp = g["labour_cost_gbp"].sum() / g["revenue_gbp"].sum()
        if lp > labour_target:
            cost_wk = (g["labour_cost_gbp"].sum() - labour_target * g["revenue_gbp"].sum()) / n_weeks
            alerts.append(dict(
                site=site, rule="Labour % above target",
                severity="High" if lp > labour_target + 0.03 else "Medium",
                metric=f"Labour {lp:.1%} vs target {labour_target:.0%}",
                impact_gbp_per_week=round(cost_wk, 2),
                action="Review the rota against forecast covers; trim hours on the quietest shifts first."))

    # 2 & 3. Over/understaffing by day of week vs staffing standard
    rbd = rota_by_day(recent)
    for site, g in rbd.groupby("site"):
        over = g[g["vs_standard_pct"] > OVERSTAFF_TOLERANCE - 1]
        if len(over):
            day_list = list(over["day_of_week"].astype(str))
            days = ", ".join(d[:3] for d in day_list)
            cost_wk = recent.loc[(recent["site"] == site) & (recent["day_of_week"].isin(day_list)),
                                 "overstaff_cost_gbp"].sum() / n_weeks
            avg_over = (over["actual_hours"].sum() - over["standard_hours"].sum()) / over["standard_hours"].sum()
            alerts.append(dict(
                site=site, rule="Overstaffing vs covers", severity="High" if avg_over > 0.15 else "Medium",
                metric=f"{days}: hours {avg_over:+.0%} vs staffing standard",
                impact_gbp_per_week=round(cost_wk, 2),
                action=f"Cut or move hours on {days}; align the rota to forecast covers."))
        under = g[g["vs_standard_pct"] < UNDERSTAFF_TOLERANCE - 1]
        if len(under):
            day_list = list(under["day_of_week"].astype(str))
            days = ", ".join(d[:3] for d in day_list)
            gap_wk = recent.loc[(recent["site"] == site) & (recent["day_of_week"].isin(day_list)),
                                "understaff_hours"].sum() / n_weeks
            avg_under = (under["actual_hours"].sum() - under["standard_hours"].sum()) / under["standard_hours"].sum()
            alerts.append(dict(
                site=site, rule="Understaffing vs covers", severity="Medium",
                metric=f"{days}: hours {avg_under:+.0%} vs staffing standard ({gap_wk:.1f} h/week short)",
                impact_gbp_per_week=None,
                action=f"Add cover on {days} peak periods; check ticket times and guest complaints."))

    # 4. Rota variance: actual vs scheduled
    for site, g in recent.groupby("site"):
        rv = (g["actual_hours"].sum() - g["scheduled_hours"].sum()) / g["scheduled_hours"].sum()
        if abs(rv) > ROTA_VARIANCE_ALERT:
            alerts.append(dict(
                site=site, rule="Rota variance", severity="Low",
                metric=f"Actual hours {rv:+.1%} vs scheduled",
                impact_gbp_per_week=None,
                action="Check clock-in/out records and unplanned overtime or early finishes."))

    # 5. Waste % above target
    for site, g in recent.groupby("site"):
        wp = g["waste_cost_gbp"].sum() / g["revenue_gbp"].sum()
        if wp > waste_target:
            alerts.append(dict(
                site=site, rule="Food waste above target",
                severity="High" if wp > waste_target + 0.01 else "Medium",
                metric=f"Waste {wp:.1%} of sales vs target {waste_target:.1%}",
                impact_gbp_per_week=round(g["excess_waste_gbp"].sum() / n_weeks, 2),
                action="Audit prep sheets, stock rotation and portion sizes; log waste by category daily."))

    # 6. Creeping spoilage: recent weeks vs the site's own first 12 weeks
    base = df[df["week_index"] <= 12]
    for site in sorted(df["site"].unique()):
        b = base[base["site"] == site]
        r = recent[recent["site"] == site]
        b_share = b["waste_spoilage_gbp"].sum() / b["revenue_gbp"].sum()
        r_share = r["waste_spoilage_gbp"].sum() / r["revenue_gbp"].sum()
        if r_share > 1.5 * b_share:
            extra_wk = (r["waste_spoilage_gbp"].sum() / n_weeks) - b_share * (r["revenue_gbp"].sum() / n_weeks)
            alerts.append(dict(
                site=site, rule="Creeping spoilage", severity="High",
                metric=f"Spoilage {r_share:.1%} of sales vs {b_share:.1%} baseline ({r_share / b_share:.1f}x)",
                impact_gbp_per_week=round(max(extra_wk, 0), 2),
                action="Check fridge temperatures, delivery volumes vs shelf life and date labelling."))

    cols = ["rank", "site", "rule", "severity", "metric", "impact_gbp_per_week", "action"]
    if not alerts:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(alerts)
    out["_s"] = out["severity"].map({"High": 0, "Medium": 1, "Low": 2})
    out["_i"] = out["impact_gbp_per_week"].fillna(-1)
    out = out.sort_values(["_s", "_i"], ascending=[True, False]).drop(columns=["_s", "_i"]).reset_index(drop=True)
    out.insert(0, "rank", out.index + 1)
    return out[cols]


# --------------------------------------------------------------------------- savings estimator
def savings_estimate(df: pd.DataFrame, labour_target: float = LABOUR_TARGET,
                     waste_reduction: float = 0.20, weeks: int = 8) -> dict:
    """SME pitch tool. Uses the most recent weeks (default 8) as the run-rate.

    Labour saving = labour cost above the chosen labour target, per site (never negative).
    Waste saving  = chosen % reduction applied to current waste cost.
    """
    last_week = df["week_index"].max()
    recent = df[df["week_index"] > last_week - weeks]
    n_weeks = recent["week_index"].nunique()
    per_site = []
    for site, g in recent.groupby("site"):
        rev_wk = g["revenue_gbp"].sum() / n_weeks
        lab_wk = g["labour_cost_gbp"].sum() / n_weeks
        waste_wk = g["waste_cost_gbp"].sum() / n_weeks
        per_site.append(dict(site=site, revenue_per_week=rev_wk, labour_pct=lab_wk / rev_wk,
                             waste_pct=waste_wk / rev_wk,
                             labour_saving_per_week=max(0.0, lab_wk - labour_target * rev_wk),
                             waste_saving_per_week=waste_reduction * waste_wk))
    ps = pd.DataFrame(per_site)
    wk = float(ps["labour_saving_per_week"].sum() + ps["waste_saving_per_week"].sum())
    return dict(
        labour_target=labour_target,
        waste_reduction=waste_reduction,
        basis_weeks=int(n_weeks),
        labour_saving_per_week=float(ps["labour_saving_per_week"].sum()),
        waste_saving_per_week=float(ps["waste_saving_per_week"].sum()),
        total_saving_per_week=wk,
        total_saving_per_month=wk * WEEKS_PER_MONTH,
        total_saving_per_year=wk * 52,
        per_site=ps.to_dict(orient="records"),
    )


# --------------------------------------------------------------------------- summary
def prepare(waste_target: float = WASTE_TARGET) -> pd.DataFrame:
    return add_costing(daily_site(load_raw()), waste_target)


def _r(x, n=2):
    if x is None:
        return None
    x = float(x)
    if np.isnan(x):
        return None
    return round(x, n)


def build_summary(df: pd.DataFrame) -> dict:
    raw = load_raw()
    wt = weekly_total(df)
    ws = weekly_site(df)
    ss = site_summary(df)
    last_idx = int(df["week_index"].max())
    latest = wt[wt["week_index"] == last_idx].iloc[0]
    prev = wt[wt["week_index"] == last_idx - 1].iloc[0]
    latest_site = ws[ws["week_index"] == last_idx]
    alerts = build_alerts(df)
    rbd = rota_by_day(df)
    n_weeks = int(df["week_index"].nunique())

    def site_block(site: str) -> dict:
        s = ss[ss["site"] == site].iloc[0]
        g = df[df["site"] == site]
        first12 = g[g["week_index"] <= 12]
        last4 = g[g["week_index"] > last_idx - 4]
        return dict(
            revenue_gbp=_r(s["revenue_gbp"]),
            avg_weekly_revenue_gbp=_r(s["revenue_gbp"] / n_weeks),
            labour_pct=_r(s["labour_pct"], 4),
            splh_gbp=_r(s["splh"]),
            rota_variance_pct=_r(s["rota_variance_pct"], 4),
            waste_pct=_r(s["waste_pct"], 4),
            prime_cost_pct=_r(s["prime_cost_pct"], 4),
            overstaff_cost_gbp=_r(s["overstaff_cost_gbp"]),
            overstaff_cost_per_week_gbp=_r(s["overstaff_cost_gbp"] / n_weeks),
            excess_waste_gbp=_r(s["excess_waste_gbp"]),
            excess_waste_per_week_gbp=_r(s["excess_waste_gbp"] / n_weeks),
            understaff_hours=_r(s["understaff_hours"], 1),
            spoilage_pct_first_12_weeks=_r(first12["waste_spoilage_gbp"].sum() / first12["revenue_gbp"].sum(), 4),
            spoilage_pct_last_4_weeks=_r(last4["waste_spoilage_gbp"].sum() / last4["revenue_gbp"].sum(), 4),
            waste_pct_first_12_weeks=_r(first12["waste_cost_gbp"].sum() / first12["revenue_gbp"].sum(), 4),
            waste_pct_last_4_weeks=_r(last4["waste_cost_gbp"].sum() / last4["revenue_gbp"].sum(), 4),
        )

    def dow_block(site: str, days: list[str]) -> dict:
        g = rbd[(rbd["site"] == site) & (rbd["day_of_week"].isin(days))]
        d = df[(df["site"] == site) & (df["day_of_week"].isin(days))]
        return dict(
            days=days,
            avg_scheduled_hours=_r(g["scheduled_hours"].mean(), 1),
            avg_actual_hours=_r(g["actual_hours"].mean(), 1),
            avg_standard_hours=_r(g["standard_hours"].mean(), 1),
            hours_vs_standard_pct=_r((d["actual_hours"].sum() - d["standard_hours"].sum()) / d["standard_hours"].sum(), 4),
            labour_pct=_r(d["labour_cost_gbp"].sum() / d["revenue_gbp"].sum(), 4),
            splh_gbp=_r(d["revenue_gbp"].sum() / d["actual_hours"].sum()),
            overstaff_cost_per_week_gbp=_r(d["overstaff_cost_gbp"].sum() / n_weeks),
            understaff_hours_per_week=_r(d["understaff_hours"].sum() / n_weeks, 1),
        )

    hk = df[df["site"] == "Hackney Central"]
    mid = hk[hk["day_of_week"].isin(["Monday", "Tuesday", "Wednesday"])]["overstaff_cost_gbp"].sum()
    hackney_midweek_share = mid / hk["overstaff_cost_gbp"].sum() if hk["overstaff_cost_gbp"].sum() else None

    total_rev = df["revenue_gbp"].sum()
    sav_default = savings_estimate(df, LABOUR_TARGET, 0.20)
    sav_25 = savings_estimate(df, LABOUR_TARGET, 0.25)

    def sav_clean(s: dict) -> dict:
        return {k: (_r(v, 4) if isinstance(v, float) else v) for k, v in s.items() if k != "per_site"}

    alert_records = []
    for rec in alerts.to_dict(orient="records"):
        v = rec["impact_gbp_per_week"]
        rec["impact_gbp_per_week"] = None if v is None or pd.isna(v) else float(v)
        rec["rank"] = int(rec["rank"])
        alert_records.append(rec)

    return dict(
        data_note="SYNTHETIC / EXAMPLE DATA generated by src/generate_data.py. Not real restaurant data.",
        seed=2027,
        period=dict(start=df["date"].min().date().isoformat(), end=df["date"].max().date().isoformat(),
                    weeks=n_weeks, sites=sorted(df["site"].unique().tolist()),
                    raw_rows=int(len(raw)), site_days=int(len(df))),
        targets=dict(labour_pct=LABOUR_TARGET, waste_pct=WASTE_TARGET),
        overall=dict(
            revenue_gbp=_r(total_rev),
            covers=int(df["covers"].sum()),
            labour_pct=_r(df["labour_cost_gbp"].sum() / total_rev, 4),
            splh_gbp=_r(total_rev / df["actual_hours"].sum()),
            rota_variance_pct=_r((df["actual_hours"].sum() - df["scheduled_hours"].sum()) / df["scheduled_hours"].sum(), 4),
            waste_pct=_r(df["waste_cost_gbp"].sum() / total_rev, 4),
            waste_cost_gbp=_r(df["waste_cost_gbp"].sum()),
            prime_cost_pct=_r((df["food_cogs_gbp"].sum() + df["labour_cost_gbp"].sum()) / total_rev, 4),
            overstaff_cost_gbp=_r(df["overstaff_cost_gbp"].sum()),
            overstaff_cost_per_week_gbp=_r(df["overstaff_cost_gbp"].sum() / n_weeks),
            excess_waste_gbp=_r(df["excess_waste_gbp"].sum()),
            excess_waste_per_week_gbp=_r(df["excess_waste_gbp"].sum() / n_weeks),
        ),
        latest_week=dict(
            week_index=last_idx,
            week_start=latest["week_start"].date().isoformat(),
            week_end=(latest["week_start"] + pd.Timedelta(days=6)).date().isoformat(),
            revenue_gbp=_r(latest["revenue_gbp"]),
            revenue_wow_pct=_r(latest["revenue_gbp"] / prev["revenue_gbp"] - 1, 4),
            labour_pct=_r(latest["labour_pct"], 4),
            labour_pct_prev=_r(prev["labour_pct"], 4),
            labour_pct_wow_pp=_r((latest["labour_pct"] - prev["labour_pct"]) * 100),
            splh_gbp=_r(latest["splh"]),
            splh_prev_gbp=_r(prev["splh"]),
            waste_pct=_r(latest["waste_pct"], 4),
            waste_pct_prev=_r(prev["waste_pct"], 4),
            waste_pct_wow_pp=_r((latest["waste_pct"] - prev["waste_pct"]) * 100),
            prime_cost_pct=_r(latest["prime_cost_pct"], 4),
            prime_cost_pct_prev=_r(prev["prime_cost_pct"], 4),
            rota_variance_pct=_r(latest["rota_variance_pct"], 4),
            overstaff_cost_gbp=_r(latest["overstaff_cost_gbp"]),
            excess_waste_gbp=_r(latest["excess_waste_gbp"]),
            by_site={r["site"]: dict(revenue_gbp=_r(r["revenue_gbp"]), labour_pct=_r(r["labour_pct"], 4),
                                     splh_gbp=_r(r["splh"]), waste_pct=_r(r["waste_pct"], 4),
                                     prime_cost_pct=_r(r["prime_cost_pct"], 4),
                                     rota_variance_pct=_r(r["rota_variance_pct"], 4))
                     for _, r in latest_site.iterrows()},
        ),
        by_site={site: site_block(site) for site in sorted(df["site"].unique())},
        patterns=dict(
            stratford_fri_sat=dow_block("Stratford High St", ["Friday", "Saturday"]),
            stratford_other_days=dow_block("Stratford High St", ["Monday", "Tuesday", "Wednesday", "Thursday", "Sunday"]),
            hackney_mon_wed=dow_block("Hackney Central", ["Monday", "Tuesday", "Wednesday"]),
            hackney_other_days=dow_block("Hackney Central", ["Thursday", "Friday", "Saturday", "Sunday"]),
            hackney_midweek_share_of_overstaff_cost=_r(hackney_midweek_share, 4),
        ),
        alerts_last_4_weeks=alert_records,
        savings_estimator=dict(
            default_labour_target_30_waste_cut_20=sav_clean(sav_default),
            labour_target_30_waste_cut_25=sav_clean(sav_25),
            per_site_default=[{k: (v if isinstance(v, str) else _r(v, 4)) for k, v in r.items()} for r in sav_default["per_site"]],
        ),
    )


def main() -> None:
    df = prepare()
    summary = build_summary(df)
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2, default=str))
    weekly_site(df).to_csv(ROOT / "results" / "weekly_site_kpis.csv", index=False)
    build_alerts(df).to_csv(ROOT / "results" / "alerts_last_4_weeks.csv", index=False)
    print("Wrote results/summary_metrics.json, results/weekly_site_kpis.csv, results/alerts_last_4_weeks.csv")
    o = summary["overall"]
    print(f"Overall labour {o['labour_pct']:.1%}, waste {o['waste_pct']:.1%}, prime cost {o['prime_cost_pct']:.1%}")
    print(build_alerts(df).to_string(index=False))


if __name__ == "__main__":
    main()
