"""Build README.md from results/summary_metrics.json (SYNTHETIC / EXAMPLE DATA).

Every headline number in the README is read from the JSON written by src/metrics.py,
so the README cannot drift from the code.

Usage:  python src/make_readme.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
S = json.loads((ROOT / "results" / "summary_metrics.json").read_text())


def gbp(x, d=0):
    return f"£{x:,.{d}f}"


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def spct(x, d=0):
    return f"{x * 100:+.{d}f}%"


p = S["period"]
o = S["overall"]
lw = S["latest_week"]
bs = S["by_site"]
pt = S["patterns"]
al = {a["rule"] + "|" + a["site"]: a for a in S["alerts_last_4_weeks"]}
sav = S["savings_estimator"]["default_labour_target_30_waste_cut_20"]
hk = bs["Hackney Central"]
cw = bs["Canary Wharf Kiosk"]
st_ = bs["Stratford High St"]
hk_mid = pt["hackney_mon_wed"]
st_wknd = pt["stratford_fri_sat"]
hk_alert = al["Overstaffing vs covers|Hackney Central"]
cw_alert = al["Creeping spoilage|Canary Wharf Kiosk"]

ws = pd.read_csv(ROOT / "results" / "weekly_site_kpis.csv")
hkw = ws[ws["site"] == "Hackney Central"]
hk_weeks_above = int((hkw["labour_pct"] > S["targets"]["labour_pct"]).sum())

alerts_md = "\n".join(
    f"| {a['rank']} | {a['severity']} | {a['site']} | {a['rule']} | {a['metric']} | "
    f"{gbp(a['impact_gbp_per_week']) + '/week' if a['impact_gbp_per_week'] is not None else 'Service risk (not costed)'} |"
    for a in S["alerts_last_4_weeks"]
)

site_md = "\n".join(
    f"| {site} | {gbp(v['revenue_gbp'])} | {pct(v['labour_pct'])} | {gbp(v['splh_gbp'], 2)} | "
    f"{v['rota_variance_pct'] * 100:+.1f}% | {pct(v['waste_pct'])} | {pct(v['prime_cost_pct'])} | "
    f"{gbp(v['overstaff_cost_per_week_gbp'])} | {gbp(v['excess_waste_per_week_gbp'])} |"
    for site, v in bs.items()
)

readme = f"""# Automated Hospitality Sales, Rota & Waste KPI Dashboard

**Live dashboard:** [https://hospitality-ops-kpi-dashboard.onrender.com](https://hospitality-ops-kpi-dashboard.onrender.com) (hosted free on Render; it may take up to a minute to wake after idle time)

> **All data in this project is synthetic / example data.** It covers three fictional East London sites
> (Stratford High St, Hackney Central and Canary Wharf Kiosk) over {p['weeks']} weeks, generated with a fixed seed.
> No real restaurant's data is used.

A small multi-site restaurant group lives or dies on two controllable costs: **labour** and **food waste**.
Most independent operators only see them weeks later, in an accountant's report or a spreadsheet built by hand
on a Monday morning. This project automates that loop end to end:

1. **Collect** daily sales, rota, hours worked and waste-log data (here: a reproducible synthetic generator).
2. **Measure** the KPIs operators actually manage: labour % of sales, sales per labour hour (SPLH), rota variance,
   food waste % of sales and prime cost.
3. **Alert** automatically when a site breaches a target, when the rota is out of line with covers, or when one
   waste category starts creeping up, and put a **£ per week** figure on each problem.
4. **Report** with an interactive dashboard and a ready-to-send Monday-morning weekly brief (Markdown + HTML).
5. **Decide**: a savings estimator lets an owner test "what if we hit a {pct(S['targets']['labour_pct'], 0)} labour target
   and cut waste by 20%?" and see the monthly and annual £ impact.

It is built as a portfolio piece for operations, workforce, retail and BI analyst roles, and as a working demo
of the kind of dashboard and reporting automation an independent restaurant or takeaway could run.

## Business decisions this supports

- **Controlling labour %**: is the rota matched to demand, or are quiet shifts carrying hours from busier days?
- **Protecting service at peak times**: where is the rota short of the hours the covers need?
- **Cutting kitchen waste**: which site and which waste category (prep, spoilage, plate/overproduction) is driving cost?
- **Automating Monday-morning reporting**: one command produces the weekly brief a multi-site operator would otherwise build by hand.

## Headline findings (synthetic demo)

All figures below are computed by [src/metrics.py](src/metrics.py) and stored in
[results/summary_metrics.json](results/summary_metrics.json). Period: {p['start']} to {p['end']} ({p['weeks']} weeks).

1. **Midweek overstaffing at Hackney Central is the biggest controllable cost.** On Monday to Wednesday the site works
   {pct(hk_mid['hours_vs_standard_pct'], 0)} more hours than its staffing standard (hours needed at the site's typical covers
   per labour hour), and labour runs at {pct(hk_mid['labour_pct'])} of sales on those days, against
   {pct(pt['hackney_other_days']['labour_pct'])} on Thursday to Sunday. Over the {p['weeks']} weeks that overstaffing costs about
   {gbp(hk['overstaff_cost_per_week_gbp'])} a week, and {pct(pt['hackney_midweek_share_of_overstaff_cost'], 0)} of it falls on
   Monday to Wednesday. Hackney's labour % is {pct(hk['labour_pct'])} across the period, above the
   {pct(S['targets']['labour_pct'], 0)} target, and it was above target in {hk_weeks_above} of {p['weeks']} weeks.
   The alert for the last 4 weeks puts the midweek overstaffing at {gbp(hk_alert['impact_gbp_per_week'])} a week.

2. **A creeping spoilage problem at the Canary Wharf Kiosk.** Spoilage rose from {pct(cw['spoilage_pct_first_12_weeks'], 2)} of
   sales in the first 12 weeks to {pct(cw['spoilage_pct_last_4_weeks'], 2)} in the last 4 weeks
   ({cw['spoilage_pct_last_4_weeks'] / cw['spoilage_pct_first_12_weeks']:.1f}x), pushing the kiosk's total waste from
   {pct(cw['waste_pct_first_12_weeks'])} to {pct(cw['waste_pct_last_4_weeks'])} of sales, above the
   {pct(S['targets']['waste_pct'])} target. The spoilage alert values the extra spoilage at
   {gbp(cw_alert['impact_gbp_per_week'])} a week. In the latest week the kiosk's waste reached
   {pct(lw['by_site']['Canary Wharf Kiosk']['waste_pct'])} of sales.

3. **Stratford High St looks efficient on labour %, but is short-staffed at the weekend.** Its labour % is the lowest of the
   three sites at {pct(st_['labour_pct'])}, yet on Friday and Saturday it works {pct(-st_wknd['hours_vs_standard_pct'], 0)} fewer
   hours than its staffing standard (about {st_wknd['understaff_hours_per_week']:.0f} hours a week short of the 10% tolerance band). A labour % target on
   its own would miss this; comparing hours with covers catches it.

**Savings estimator (default settings):** bringing labour down to {pct(sav['labour_target'], 0)} where it is above target, plus a
{pct(sav['waste_reduction'], 0)} cut in waste, is worth about **{gbp(sav['total_saving_per_month'])} a month** or
**{gbp(sav['total_saving_per_year'])} a year** across the three sites, using the last {sav['basis_weeks']} weeks as the run-rate.

### Site scorecard, all {p['weeks']} weeks

| Site | Revenue | Labour % | SPLH | Rota variance | Waste % | Prime cost % | Overstaffing £/week | Excess waste £/week |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{site_md}
| **All sites** | **{gbp(o['revenue_gbp'])}** | **{pct(o['labour_pct'])}** | **{gbp(o['splh_gbp'], 2)}** | **{o['rota_variance_pct'] * 100:+.1f}%** | **{pct(o['waste_pct'])}** | **{pct(o['prime_cost_pct'])}** | **{gbp(o['overstaff_cost_per_week_gbp'])}** | **{gbp(o['excess_waste_per_week_gbp'])}** |

### Latest week ({lw['week_start']} to {lw['week_end']})

Revenue {gbp(lw['revenue_gbp'])} ({lw['revenue_wow_pct'] * 100:+.1f}% week on week), labour {pct(lw['labour_pct'])}
({lw['labour_pct_wow_pp']:+.1f} pp), waste {pct(lw['waste_pct'])} ({lw['waste_pct_wow_pp']:+.1f} pp), prime cost
{pct(lw['prime_cost_pct'])}.

### Automated alerts, last 4 weeks

| # | Severity | Site | Rule | What it found | Impact |
|---|---|---|---|---|---|
{alerts_md}

## Charts

**Weekly revenue and labour % by site**
![Revenue and labour trend](charts/01_revenue_labour_trend.png)

**Rota vs demand by day of week**
![Rota variance by day](charts/02_rota_variance_by_day.png)

**Kitchen waste by site and category**
![Waste by site and category](charts/03_waste_by_site_category.png)

**Savings opportunity**
![Savings opportunity](charts/04_savings_opportunity.png)

## How it works

~~~
src/generate_data.py ──> data/hospitality_ops_synthetic.csv   (synthetic daily ops + waste log)
                               │
                               v
src/metrics.py ────────> KPIs, staffing standard, alert rules, savings estimator
                               ├──> results/summary_metrics.json
                               ├──> results/weekly_site_kpis.csv
                               └──> results/alerts_last_4_weeks.csv
                               │
          ┌────────────────────┼──────────────────────┬─────────────────────┐
          v                    v                      v                     v
       app.py           src/make_charts.py     src/weekly_digest.py    src/make_readme.py
  Streamlit dashboard    charts/*.png        reports/latest_weekly_    README.md
                                             digest.md / .html
~~~

### Data

One row per site per day per waste category ({p['raw_rows']:,} rows, {p['site_days']} site-days). Columns:
date, day_of_week, site, covers, revenue_gbp, scheduled_hours, actual_hours, labour_cost_gbp, food_cogs_gbp,
waste_kg, waste_cost_gbp, waste_category. The day's covers, revenue, hours, labour cost and food COGS are stored on the
prep row and are 0 on the other two category rows, so summing any column never double counts. The first line of the CSV
marks it as synthetic.

Patterns built into the generator so the alerts have something real to find: weekend peaks at the two restaurants and a
weekday office-lunch peak at the kiosk; Friday/Saturday understaffing at Stratford High St; Monday to Wednesday
overstaffing at Hackney Central; a spoilage spike at the Canary Wharf Kiosk over the last eight weeks; and a December
trading uplift.

### KPI definitions

| KPI | Definition | Target |
|---|---|---|
| Labour % of sales | labour cost / revenue | <= 30% |
| Sales per labour hour (SPLH) | revenue / actual hours worked | higher is better |
| Rota variance | (actual hours - scheduled hours) / scheduled hours | within +/-8% |
| Food waste % of sales | waste cost / revenue | <= 3.5% |
| Prime cost % | (food COGS + labour cost) / revenue | lower is better |

### Costing and alert rules

- **Staffing standard**: the hours a site would need at its own typical covers per labour hour (site median).
- **Overstaffing cost**: hours worked more than 5% above the standard x the site's average hourly rate.
- **Understaffing**: hours worked more than 10% below the standard. Flagged as a service risk and not costed, because lost
  sales can't be seen in this data.
- **Excess waste**: waste cost above the waste target share of that day's revenue.
- **Alerts** (last 4 weeks): labour % above target, overstaffing or understaffing by day of week, rota variance beyond +/-8%,
  waste % above target, and spoilage above 1.5x the site's own first-12-week baseline.
- **Savings estimator**: labour cost above the chosen labour target (per site, never negative) plus the chosen % reduction
  applied to current waste cost, using the last 8 weeks as the run-rate. Monthly = weekly x 52 / 12.

## Dashboard

The Streamlit app has:

- sidebar filters for site, date range, target labour % and target waste %
- KPI cards for the latest week with week-over-week deltas
- revenue and labour % trend, rota variance by day of week (scheduled vs actual vs staffing standard)
- waste cost by site and category, plus the weekly spoilage trend
- an automated actionable alerts panel
- the **Rota & Waste Savings Estimator**, where an owner adjusts the labour target and waste reduction to see projected
  monthly and annual £ savings

## Weekly digest

[reports/latest_weekly_digest.md](reports/latest_weekly_digest.md) and
[reports/latest_weekly_digest.html](reports/latest_weekly_digest.html) hold the latest Monday-morning brief: headline KPIs
with week-on-week change, a site table, the top 3 alerts and the £ savings opportunities. In production the script would be
scheduled for Monday morning and the HTML emailed or posted to Slack.

## How to run

~~~bash
pip install -r requirements.txt

python src/generate_data.py    # synthetic data -> data/
python src/metrics.py          # KPIs, alerts -> results/summary_metrics.json
python src/make_charts.py      # charts/*.png
python src/weekly_digest.py    # reports/latest_weekly_digest.md and .html
python src/make_readme.py      # rebuild this README from results/summary_metrics.json

streamlit run app.py           # interactive dashboard
~~~

## Limitations

- The data is synthetic. The patterns are deliberately built in, so the findings show what the system detects, not what any
  real restaurant is doing.
- The staffing standard is each site's own median productivity, so it measures consistency against the site's normal
  level, not against an external benchmark.
- Understaffing is flagged but not costed, and the savings estimator assumes the targets are achievable without hurting
  service or sales.

## Author

Anthony Adusei-Poku, MSc Data Science (University of East London), with a background in hospitality supervision.
Contact: anthony00.aduseipoku@gmail.com
"""

readme = readme.replace("~~~", "```")
(ROOT / "README.md").write_text(readme)
print("Wrote README.md")
