# Automated Hospitality Sales, Rota & Waste KPI Dashboard

**Live dashboard:** [https://hospitality-ops-kpi-dashboard.onrender.com](https://hospitality-ops-kpi-dashboard.onrender.com) (hosted free on Render; it may take up to a minute to wake after idle time)

> **All data in this project is synthetic / example data.** It covers three fictional East London sites
> (Stratford High St, Hackney Central and Canary Wharf Kiosk) over 26 weeks, generated with a fixed seed.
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
5. **Decide**: a savings estimator lets an owner test "what if we hit a 30% labour target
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
[results/summary_metrics.json](results/summary_metrics.json). Period: 2026-06-22 to 2026-12-20 (26 weeks).

1. **Midweek overstaffing at Hackney Central is the biggest controllable cost.** On Monday to Wednesday the site works
   22% more hours than its staffing standard (hours needed at the site's typical covers
   per labour hour), and labour runs at 36.9% of sales on those days, against
   28.4% on Thursday to Sunday. Over the 26 weeks that overstaffing costs about
   £637 a week, and 100% of it falls on
   Monday to Wednesday. Hackney's labour % is 31.0% across the period, above the
   30% target, and it was above target in 25 of 26 weeks.
   The alert for the last 4 weeks puts the midweek overstaffing at £646 a week.

2. **A creeping spoilage problem at the Canary Wharf Kiosk.** Spoilage rose from 0.91% of
   sales in the first 12 weeks to 2.28% in the last 4 weeks
   (2.5x), pushing the kiosk's total waste from
   2.4% to 3.8% of sales, above the
   3.5% target. The spoilage alert values the extra spoilage at
   £252 a week. In the latest week the kiosk's waste reached
   4.3% of sales.

3. **Stratford High St looks efficient on labour %, but is short-staffed at the weekend.** Its labour % is the lowest of the
   three sites at 26.0%, yet on Friday and Saturday it works 15% fewer
   hours than its staffing standard (about 21 hours a week short of the 10% tolerance band). A labour % target on
   its own would miss this; comparing hours with covers catches it.

**Savings estimator (default settings):** bringing labour down to 30% where it is above target, plus a
20% cut in waste, is worth about **£5,019 a month** or
**£60,223 a year** across the three sites, using the last 8 weeks as the run-rate.

### Site scorecard, all 26 weeks

| Site | Revenue | Labour % | SPLH | Rota variance | Waste % | Prime cost % | Overstaffing £/week | Excess waste £/week |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Canary Wharf Kiosk | £494,165 | 28.9% | £45.58 | -0.3% | 2.7% | 60.1% | £13 | £12 |
| Hackney Central | £1,024,992 | 31.0% | £44.91 | +0.4% | 3.0% | 60.4% | £637 | £5 |
| Stratford High St | £1,333,802 | 26.0% | £52.37 | +0.0% | 2.6% | 54.5% | £39 | £0 |
| **All sites** | **£2,852,958** | **28.3%** | **£48.24** | **+0.1%** | **2.8%** | **57.6%** | **£689** | **£17** |

### Latest week (2026-12-14 to 2026-12-20)

Revenue £115,902 (-5.1% week on week), labour 28.0%
(-0.4 pp), waste 3.0% (+0.1 pp), prime cost
57.2%.

### Automated alerts, last 4 weeks

| # | Severity | Site | Rule | What it found | Impact |
|---|---|---|---|---|---|
| 1 | High | Hackney Central | Overstaffing vs covers | Mon, Tue, Wed: hours +22% vs staffing standard | £646/week |
| 2 | High | Canary Wharf Kiosk | Creeping spoilage | Spoilage 2.3% of sales vs 0.9% baseline (2.5x) | £252/week |
| 3 | Medium | Hackney Central | Labour % above target | Labour 31.0% vs target 30% | £405/week |
| 4 | Medium | Canary Wharf Kiosk | Food waste above target | Waste 3.8% of sales vs target 3.5% | £72/week |
| 5 | Medium | Stratford High St | Understaffing vs covers | Fri, Sat: hours -16% vs staffing standard (23.8 h/week short) | Service risk (not costed) |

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

```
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
```

### Data

One row per site per day per waste category (1,638 rows, 546 site-days). Columns:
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

```bash
pip install -r requirements.txt

python src/generate_data.py    # synthetic data -> data/
python src/metrics.py          # KPIs, alerts -> results/summary_metrics.json
python src/make_charts.py      # charts/*.png
python src/weekly_digest.py    # reports/latest_weekly_digest.md and .html
python src/make_readme.py      # rebuild this README from results/summary_metrics.json

streamlit run app.py           # interactive dashboard
```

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
