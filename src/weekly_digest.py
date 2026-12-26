"""Automated Monday-morning weekly ops brief (SYNTHETIC / EXAMPLE DATA).

Writes:
  reports/latest_weekly_digest.md
  reports/latest_weekly_digest.html

In production this script would run on a schedule (cron / GitHub Actions) every Monday
and the HTML would be emailed or posted to Slack. Here it summarises the latest full
week in the synthetic dataset.

Usage:  python src/weekly_digest.py            # latest week
        python src/weekly_digest.py --week 20  # any week index
"""
from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metrics as m  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
NOTE = "SYNTHETIC / EXAMPLE DATA - three fictional East London sites. Not real restaurant data."


def gbp(x: float) -> str:
    return f"£{x:,.0f}"


def pct(x: float) -> str:
    return f"{x:.1%}"


def signed_pct(x: float) -> str:
    return f"{x:+.1%}"


def signed_pp(x: float) -> str:
    return f"{x:+.1f} pp"


def build(week: int | None = None) -> dict:
    df = m.prepare()
    last = int(df["week_index"].max())
    wk = last if week is None else int(week)
    if wk < 2 or wk > last:
        raise SystemExit(f"--week must be between 2 and {last}")
    upto = df[df["week_index"] <= wk]
    wt = m.weekly_total(upto)
    ws = m.weekly_site(upto)
    cur = wt[wt["week_index"] == wk].iloc[0]
    prev = wt[wt["week_index"] == wk - 1].iloc[0]
    cur_sites = ws[ws["week_index"] == wk].set_index("site")
    prev_sites = ws[ws["week_index"] == wk - 1].set_index("site")
    alerts = m.build_alerts(upto)
    sav = m.savings_estimate(upto)
    start = cur["week_start"]
    return dict(
        week=wk, start=start, end=start + pd.Timedelta(days=6),
        cur=cur, prev=prev, cur_sites=cur_sites, prev_sites=prev_sites,
        alerts=alerts, sav=sav,
    )


def site_rows(d: dict) -> list[dict]:
    rows = []
    for site, r in d["cur_sites"].sort_index().iterrows():
        p = d["prev_sites"].loc[site]
        rows.append(dict(
            site=site,
            revenue=gbp(r["revenue_gbp"]),
            revenue_wow=signed_pct(r["revenue_gbp"] / p["revenue_gbp"] - 1),
            labour=pct(r["labour_pct"]),
            labour_flag="Over target" if r["labour_pct"] > m.LABOUR_TARGET else "On target",
            splh=f"£{r['splh']:.2f}",
            rota=signed_pct(r["rota_variance_pct"]),
            waste=pct(r["waste_pct"]),
            waste_flag="Over target" if r["waste_pct"] > m.WASTE_TARGET else "On target",
            prime=pct(r["prime_cost_pct"]),
        ))
    return rows


def opportunities(d: dict) -> list[str]:
    sav = d["sav"]
    out = []
    for s in sorted(sav["per_site"], key=lambda r: -(r["labour_saving_per_week"] + r["waste_saving_per_week"])):
        parts = []
        if s["labour_saving_per_week"] > 0:
            parts.append(f"bringing labour from {pct(s['labour_pct'])} to {sav['labour_target']:.0%} "
                         f"saves about {gbp(s['labour_saving_per_week'] * m.WEEKS_PER_MONTH)}/month")
        parts.append(f"cutting waste by {sav['waste_reduction']:.0%} saves about "
                     f"{gbp(s['waste_saving_per_week'] * m.WEEKS_PER_MONTH)}/month")
        out.append(f"{s['site']}: " + "; ".join(parts) + ".")
    out.append(f"All sites combined: {gbp(sav['total_saving_per_month'])}/month, "
               f"{gbp(sav['total_saving_per_year'])}/year (run-rate from the last {sav['basis_weeks']} weeks).")
    return out


def impact(a) -> str:
    v = a["impact_gbp_per_week"]
    return "Service risk (not costed)" if v is None or pd.isna(v) else f"{gbp(v)}/week"


def to_markdown(d: dict) -> str:
    cur, prev = d["cur"], d["prev"]
    L = []
    L.append(f"# Weekly Ops Brief: week {d['week']} ({d['start']:%a %d %b} to {d['end']:%a %d %b %Y})")
    L.append("")
    L.append(f"> **{NOTE}**")
    L.append("")
    L.append("## Headline KPIs (all sites)")
    L.append("")
    L.append("| KPI | This week | Last week | Change | Target |")
    L.append("|---|---:|---:|---:|---|")
    L.append(f"| Revenue | {gbp(cur['revenue_gbp'])} | {gbp(prev['revenue_gbp'])} | "
             f"{signed_pct(cur['revenue_gbp'] / prev['revenue_gbp'] - 1)} | |")
    L.append(f"| Labour % of sales | {pct(cur['labour_pct'])} | {pct(prev['labour_pct'])} | "
             f"{signed_pp((cur['labour_pct'] - prev['labour_pct']) * 100)} | <= 30% |")
    L.append(f"| Sales per labour hour | £{cur['splh']:.2f} | £{prev['splh']:.2f} | "
             f"{signed_pct(cur['splh'] / prev['splh'] - 1)} | |")
    L.append(f"| Rota variance (actual vs scheduled) | {signed_pct(cur['rota_variance_pct'])} | "
             f"{signed_pct(prev['rota_variance_pct'])} | | within +/-8% |")
    L.append(f"| Food waste % of sales | {pct(cur['waste_pct'])} | {pct(prev['waste_pct'])} | "
             f"{signed_pp((cur['waste_pct'] - prev['waste_pct']) * 100)} | <= 3.5% |")
    L.append(f"| Prime cost % (food + labour) | {pct(cur['prime_cost_pct'])} | {pct(prev['prime_cost_pct'])} | "
             f"{signed_pp((cur['prime_cost_pct'] - prev['prime_cost_pct']) * 100)} | |")
    L.append("")
    L.append("## By site")
    L.append("")
    L.append("| Site | Revenue | WoW | Labour % | SPLH | Rota variance | Waste % | Prime cost % |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in site_rows(d):
        L.append(f"| {r['site']} | {r['revenue']} | {r['revenue_wow']} | {r['labour']} ({r['labour_flag'].lower()}) | "
                 f"{r['splh']} | {r['rota']} | {r['waste']} ({r['waste_flag'].lower()}) | {r['prime']} |")
    L.append("")
    L.append("## Top 3 alerts (rules run on the last 4 weeks)")
    L.append("")
    top = d["alerts"].head(3)
    if top.empty:
        L.append("No alerts triggered.")
    for _, a in top.iterrows():
        L.append(f"{int(a['rank'])}. **[{a['severity']}] {a['site']}: {a['rule']}.** {a['metric']}. "
                 f"Impact: {impact(a)}. Action: {a['action']}")
    L.append("")
    L.append("## Savings opportunities")
    L.append("")
    for o in opportunities(d):
        L.append(f"- {o}")
    L.append("")
    L.append("---")
    L.append("Generated automatically by src/weekly_digest.py. Targets: labour <= 30% of sales, food waste <= 3.5% of sales.")
    L.append("")
    return "\n".join(L)


def change_text(label: str, change: float) -> str:
    if label in ("Labour % of sales", "Food waste % of sales", "Prime cost %"):
        return f"{change:+.1f} pp vs last week"
    return f"{change:+.1%} vs last week"


def to_html(d: dict) -> str:
    cur, prev = d["cur"], d["prev"]
    e = html.escape

    def card(label, value, change, good_when_down=False, target=""):
        cls = "flat"
        if change is not None:
            worse = change > 0 if good_when_down else change < 0
            cls = "flat" if abs(change) < 1e-9 else ("bad" if worse else "good")
        ch = "" if change is None else f'<div class="chg {cls}">{e(change_text(label, change))}</div>'
        tg = f'<div class="tgt">{e(target)}</div>' if target else ""
        return f'<div class="card"><div class="lbl">{e(label)}</div><div class="val">{e(value)}</div>{ch}{tg}</div>'

    cards = "".join([
        card("Revenue", gbp(cur["revenue_gbp"]), cur["revenue_gbp"] / prev["revenue_gbp"] - 1),
        card("Labour % of sales", pct(cur["labour_pct"]), (cur["labour_pct"] - prev["labour_pct"]) * 100,
             good_when_down=True, target="Target <= 30%"),
        card("Sales per labour hour", f"£{cur['splh']:.2f}", cur["splh"] / prev["splh"] - 1),
        card("Food waste % of sales", pct(cur["waste_pct"]), (cur["waste_pct"] - prev["waste_pct"]) * 100,
             good_when_down=True, target="Target <= 3.5%"),
        card("Prime cost %", pct(cur["prime_cost_pct"]), (cur["prime_cost_pct"] - prev["prime_cost_pct"]) * 100,
             good_when_down=True, target="Food + labour"),
    ])

    rows = "".join(
        f"<tr><td>{e(r['site'])}</td><td>{r['revenue']}</td><td>{r['revenue_wow']}</td>"
        f"<td class=\"{'bad' if r['labour_flag'] == 'Over target' else 'good'}\">{r['labour']}</td>"
        f"<td>{r['splh']}</td><td>{r['rota']}</td>"
        f"<td class=\"{'bad' if r['waste_flag'] == 'Over target' else 'good'}\">{r['waste']}</td>"
        f"<td>{r['prime']}</td></tr>"
        for r in site_rows(d))

    sev_color = {"High": "#b00020", "Medium": "#b26a00", "Low": "#555"}
    alerts = "".join(
        f'<li><span class="sev" style="background:{sev_color.get(a["severity"], "#555")}">{e(a["severity"])}</span> '
        f'<strong>{e(a["site"])}: {e(a["rule"])}.</strong> {e(a["metric"])}. '
        f'<em>Impact: {e(impact(a))}.</em><br><span class="act">Action: {e(a["action"])}</span></li>'
        for _, a in d["alerts"].head(3).iterrows()) or "<li>No alerts triggered.</li>"

    opps = "".join(f"<li>{e(o)}</li>" for o in opportunities(d))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Weekly Ops Brief - week {d['week']}</title>
<style>
 body {{ font-family: -apple-system, Segoe UI, Helvetica, Arial, sans-serif; background:#f4f6f8; margin:0; color:#1d2433; }}
 .wrap {{ max-width: 860px; margin: 24px auto; background:#fff; border-radius:10px; overflow:hidden; box-shadow:0 1px 4px rgba(0,0,0,.08); }}
 header {{ background:#1f4e79; color:#fff; padding:22px 28px; }}
 header h1 {{ margin:0 0 4px; font-size:22px; }}
 header p {{ margin:0; opacity:.85; }}
 .note {{ background:#fff4d6; color:#6b4e00; padding:10px 28px; font-size:13px; font-weight:600; }}
 section {{ padding: 8px 28px 16px; }}
 h2 {{ font-size:16px; margin:18px 0 10px; }}
 .cards {{ display:flex; flex-wrap:wrap; gap:10px; }}
 .card {{ flex:1 1 140px; border:1px solid #e3e7ec; border-radius:8px; padding:10px 12px; }}
 .lbl {{ font-size:12px; color:#5b6575; }}
 .val {{ font-size:22px; font-weight:700; margin:2px 0; }}
 .chg {{ font-size:12px; }} .tgt {{ font-size:11px; color:#5b6575; margin-top:2px; }}
 .good {{ color:#1d7a46; }} .bad {{ color:#b00020; }} .flat {{ color:#5b6575; }}
 table {{ width:100%; border-collapse:collapse; font-size:13px; }}
 th, td {{ padding:7px 8px; border-bottom:1px solid #e9edf1; text-align:right; }}
 th:first-child, td:first-child {{ text-align:left; }}
 th {{ background:#f4f6f8; font-weight:600; }}
 ul.alerts {{ list-style:none; padding:0; }}
 ul.alerts li {{ padding:10px 0; border-bottom:1px solid #eef1f4; font-size:14px; }}
 .sev {{ color:#fff; font-size:11px; padding:2px 7px; border-radius:10px; margin-right:6px; }}
 .act {{ color:#3b4556; }}
 footer {{ padding:14px 28px 22px; font-size:12px; color:#6b7280; }}
</style>
</head>
<body>
<div class="wrap">
 <header>
  <h1>Weekly Ops Brief: week {d['week']}</h1>
  <p>{d['start']:%A %d %B} to {d['end']:%A %d %B %Y} &middot; Stratford High St, Hackney Central, Canary Wharf Kiosk</p>
 </header>
 <div class="note">{e(NOTE)}</div>
 <section>
  <h2>Headline KPIs (all sites)</h2>
  <div class="cards">{cards}</div>
 </section>
 <section>
  <h2>By site</h2>
  <table>
   <tr><th>Site</th><th>Revenue</th><th>WoW</th><th>Labour %</th><th>SPLH</th><th>Rota variance</th><th>Waste %</th><th>Prime cost %</th></tr>
   {rows}
  </table>
 </section>
 <section>
  <h2>Top 3 alerts (rules run on the last 4 weeks)</h2>
  <ul class="alerts">{alerts}</ul>
 </section>
 <section>
  <h2>Savings opportunities</h2>
  <ul>{opps}</ul>
 </section>
 <footer>Generated automatically by src/weekly_digest.py. In production this brief is scheduled for Monday morning and emailed or posted to Slack.</footer>
</div>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate the weekly ops brief (synthetic example data).")
    ap.add_argument("--week", type=int, default=None, help="week index (default: latest)")
    args = ap.parse_args()
    d = build(args.week)
    REPORTS.mkdir(exist_ok=True)
    md = REPORTS / "latest_weekly_digest.md"
    ht = REPORTS / "latest_weekly_digest.html"
    md.write_text(to_markdown(d))
    ht.write_text(to_html(d))
    print(f"Wrote {md.relative_to(ROOT)} and {ht.relative_to(ROOT)} for week {d['week']} "
          f"({d['start']:%d %b} to {d['end']:%d %b %Y})")


if __name__ == "__main__":
    main()
