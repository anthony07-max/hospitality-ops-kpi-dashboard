"""Automated Hospitality Sales, Rota & Waste KPI Dashboard (SYNTHETIC / EXAMPLE DATA).

Run:  streamlit run app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
import metrics as m  # noqa: E402

st.set_page_config(page_title="Hospitality Ops KPI Dashboard (synthetic demo)", layout="wide")

SITE_COLORS = {
    "Stratford High St": "#1f4e79",
    "Hackney Central": "#d9822b",
    "Canary Wharf Kiosk": "#2e8b6e",
}
CAT_COLORS = {"Prep": "#7fa8d1", "Spoilage": "#c0504d", "Plate / overproduction": "#e3b341"}
SEV_ICON = {"High": "🔴", "Medium": "🟠", "Low": "🟡"}


@st.cache_data
def load() -> pd.DataFrame:
    return m.daily_site(m.load_raw())


def gbp(x: float) -> str:
    return f"£{x:,.0f}"


base = load()

# ------------------------------------------------------------------ sidebar
st.sidebar.header("Filters")
sites = sorted(base["site"].unique())
chosen = st.sidebar.multiselect("Sites", sites, default=sites)
dmin, dmax = base["date"].min().date(), base["date"].max().date()
date_range = st.sidebar.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax)
st.sidebar.header("Targets")
labour_target = st.sidebar.slider("Target labour % of sales", 20.0, 40.0, 30.0, 0.5) / 100
waste_target = st.sidebar.slider("Target food waste % of sales", 1.0, 6.0, 3.5, 0.1) / 100
st.sidebar.caption("All figures are synthetic / example data for three fictional East London sites.")

if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
else:
    start, end = pd.Timestamp(dmin), pd.Timestamp(dmax)

df = base[base["site"].isin(chosen) & (base["date"] >= start) & (base["date"] <= end)].copy()
df = m.add_costing(df, waste_target) if not df.empty else df

st.title("Hospitality Sales, Rota & Waste KPI Dashboard")
st.warning("**Synthetic / example data.** Three fictional East London sites, 26 weeks, generated with a fixed seed. "
           "Built to show how an automated ops dashboard and Monday-morning brief would work for a multi-site operator.")

if df.empty or df["week_index"].nunique() < 1:
    st.info("Select at least one site and a date range to see the dashboard.")
    st.stop()

# ------------------------------------------------------------------ KPI cards
weeks = sorted(df["week_start"].unique())
latest_ws = weeks[-1]
prev_ws = weeks[-2] if len(weeks) > 1 else None
wt = m.weekly_total(df).set_index("week_start")
cur = wt.loc[latest_ws]
prev = wt.loc[prev_ws] if prev_ws is not None else None

st.subheader(f"Latest week in selection: w/c {pd.Timestamp(latest_ws):%d %b %Y}")


def delta(col, kind="pct", invert=False):
    if prev is None:
        return None
    if kind == "pct":
        return f"{cur[col] / prev[col] - 1:+.1%} WoW"
    return f"{(cur[col] - prev[col]) * 100:+.1f} pp WoW"


c = st.columns(6)
c[0].metric("Revenue", gbp(cur["revenue_gbp"]), delta("revenue_gbp"))
c[1].metric("Labour % of sales", f"{cur['labour_pct']:.1%}", delta("labour_pct", "pp"),
            delta_color="inverse", help=f"Target <= {labour_target:.1%}")
c[2].metric("Sales per labour hour", f"£{cur['splh']:.2f}", delta("splh"))
c[3].metric("Rota variance", f"{cur['rota_variance_pct']:+.1%}",
            help="Actual hours vs scheduled hours")
c[4].metric("Food waste % of sales", f"{cur['waste_pct']:.1%}", delta("waste_pct", "pp"),
            delta_color="inverse", help=f"Target <= {waste_target:.1%}")
c[5].metric("Prime cost %", f"{cur['prime_cost_pct']:.1%}", delta("prime_cost_pct", "pp"),
            delta_color="inverse", help="Food COGS + labour, as % of sales")

flags = []
if cur["labour_pct"] > labour_target:
    flags.append(f"labour {cur['labour_pct']:.1%} is above the {labour_target:.1%} target")
if cur["waste_pct"] > waste_target:
    flags.append(f"waste {cur['waste_pct']:.1%} is above the {waste_target:.1%} target")
if flags:
    st.error("Latest week: " + "; ".join(flags) + ".")
else:
    st.success(f"Latest week: labour and waste are within target across the selected sites.")

# ------------------------------------------------------------------ charts row 1
left, right = st.columns([1.25, 1])

with left:
    st.markdown("#### Revenue and labour % trend")
    ws = m.weekly_site(df)
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    for site, g in ws.groupby("site"):
        fig.add_trace(go.Bar(x=g["week_start"], y=g["revenue_gbp"], name=f"{site} revenue",
                             marker_color=SITE_COLORS.get(site), opacity=0.55), secondary_y=False)
    for site, g in ws.groupby("site"):
        fig.add_trace(go.Scatter(x=g["week_start"], y=g["labour_pct"], name=f"{site} labour %",
                                 mode="lines+markers", line=dict(color=SITE_COLORS.get(site), width=2.5)),
                      secondary_y=True)
    fig.add_hline(y=labour_target, line_dash="dash", line_color="#b00020", secondary_y=True,
                  annotation_text=f"Labour target {labour_target:.0%}")
    fig.update_layout(barmode="stack", height=420, legend=dict(orientation="h", y=-0.2),
                      margin=dict(l=10, r=10, t=20, b=10))
    fig.update_yaxes(title_text="Weekly revenue (£)", tickprefix="£", secondary_y=False)
    fig.update_yaxes(title_text="Labour % of sales", tickformat=".0%", secondary_y=True)
    st.plotly_chart(fig, width='stretch')

with right:
    st.markdown("#### Rota variance: scheduled vs actual vs staffing standard")
    site_for_rota = st.selectbox("Site", sorted(df["site"].unique()), key="rota_site")
    rbd = m.rota_by_day(df[df["site"] == site_for_rota])
    fig2 = go.Figure()
    fig2.add_trace(go.Bar(x=rbd["day_of_week"].astype(str), y=rbd["scheduled_hours"], name="Scheduled hours",
                          marker_color="#c9d3df"))
    fig2.add_trace(go.Bar(x=rbd["day_of_week"].astype(str), y=rbd["actual_hours"], name="Actual hours",
                          marker_color=SITE_COLORS.get(site_for_rota)))
    fig2.add_trace(go.Scatter(x=rbd["day_of_week"].astype(str), y=rbd["standard_hours"],
                              name="Staffing standard (from covers)", mode="lines+markers",
                              line=dict(color="#222", dash="dot")))
    fig2.update_layout(barmode="group", height=380, legend=dict(orientation="h", y=-0.2),
                       margin=dict(l=10, r=10, t=20, b=10), yaxis_title="Average hours per day")
    st.plotly_chart(fig2, width='stretch')
    show = rbd[["day_of_week", "covers", "vs_standard_pct", "rota_variance_pct", "labour_pct"]].copy()
    show.columns = ["Day", "Avg covers", "Hours vs standard", "Actual vs scheduled", "Labour %"]
    st.dataframe(show.style.format({"Avg covers": "{:.0f}", "Hours vs standard": "{:+.0%}",
                                    "Actual vs scheduled": "{:+.1%}", "Labour %": "{:.1%}"}),
                 hide_index=True, width='stretch')

# ------------------------------------------------------------------ charts row 2
left2, right2 = st.columns([1.1, 1])

with left2:
    st.markdown("#### Waste cost by site and category")
    wc = df.groupby("site", as_index=False)[["waste_prep_gbp", "waste_spoilage_gbp", "waste_plate_gbp",
                                             "revenue_gbp", "waste_cost_gbp"]].sum()
    fig3 = go.Figure()
    for col, label in [("waste_prep_gbp", "Prep"), ("waste_spoilage_gbp", "Spoilage"),
                       ("waste_plate_gbp", "Plate / overproduction")]:
        fig3.add_trace(go.Bar(x=wc["site"], y=wc[col], name=label, marker_color=CAT_COLORS[label]))
    fig3.update_layout(barmode="stack", height=400, legend=dict(orientation="h", y=-0.2),
                       margin=dict(l=10, r=10, t=20, b=10), yaxis_title="Waste cost (£)", yaxis_tickprefix="£")
    st.plotly_chart(fig3, width='stretch')
    wc["Waste % of sales"] = wc["waste_cost_gbp"] / wc["revenue_gbp"]
    wc["Spoilage % of sales"] = wc["waste_spoilage_gbp"] / wc["revenue_gbp"]
    st.dataframe(wc[["site", "waste_cost_gbp", "Waste % of sales", "Spoilage % of sales"]]
                 .rename(columns={"site": "Site", "waste_cost_gbp": "Waste cost (£)"})
                 .style.format({"Waste cost (£)": "£{:,.0f}", "Waste % of sales": "{:.1%}",
                                "Spoilage % of sales": "{:.2%}"}),
                 hide_index=True, width='stretch')

    st.markdown("##### Spoilage trend by site (weekly, % of sales)")
    wsp = m.weekly_site(df)
    fig4 = go.Figure()
    for site, g in wsp.groupby("site"):
        fig4.add_trace(go.Scatter(x=g["week_start"], y=g["waste_spoilage_gbp"] / g["revenue_gbp"],
                                  name=site, mode="lines+markers", line=dict(color=SITE_COLORS.get(site))))
    fig4.update_layout(height=300, legend=dict(orientation="h", y=-0.25), margin=dict(l=10, r=10, t=10, b=10),
                       yaxis_tickformat=".1%")
    st.plotly_chart(fig4, width='stretch')

with right2:
    st.markdown("#### Automated actionable alerts")
    st.caption("Rules run on the last 4 weeks of the selection, using the targets in the sidebar.")
    alerts = m.build_alerts(df, labour_target=labour_target, waste_target=waste_target)
    if alerts.empty:
        st.success("No alerts: all selected sites are within target.")
    else:
        for _, a in alerts.iterrows():
            imp = a["impact_gbp_per_week"]
            imp_txt = "service risk, not costed" if imp is None or pd.isna(imp) else f"about {gbp(imp)}/week"
            text = (f"{SEV_ICON.get(a['severity'], '')} **{a['site']}: {a['rule']}**  \n"
                    f"{a['metric']} · Impact: {imp_txt}  \n"
                    f"*Action:* {a['action']}")
            if a["severity"] == "High":
                st.error(text)
            elif a["severity"] == "Medium":
                st.warning(text)
            else:
                st.info(text)

# ------------------------------------------------------------------ savings estimator
st.divider()
st.subheader("Rota & Waste Savings Estimator")
st.caption("For owners: set the labour target and the waste reduction you think is achievable, "
           "and see the projected monthly and annual saving. Based on the last 8 weeks of the selection as a run-rate. "
           "Labour saving counts only sites currently above the labour target.")

e1, e2 = st.columns(2)
est_labour = e1.slider("Target labour % of sales", 20.0, 40.0, float(labour_target * 100), 0.5, key="est_lab") / 100
est_waste = e2.slider("Waste reduction %", 0, 50, 20, 5, key="est_waste") / 100
sav = m.savings_estimate(df, labour_target=est_labour, waste_reduction=est_waste)

s = st.columns(4)
s[0].metric("Labour saving / month", gbp(sav["labour_saving_per_week"] * m.WEEKS_PER_MONTH))
s[1].metric("Waste saving / month", gbp(sav["waste_saving_per_week"] * m.WEEKS_PER_MONTH))
s[2].metric("Total saving / month", gbp(sav["total_saving_per_month"]))
s[3].metric("Total saving / year", gbp(sav["total_saving_per_year"]))

ps = pd.DataFrame(sav["per_site"])
if not ps.empty:
    ps["Labour saving / month"] = ps["labour_saving_per_week"] * m.WEEKS_PER_MONTH
    ps["Waste saving / month"] = ps["waste_saving_per_week"] * m.WEEKS_PER_MONTH
    ps["Total / year"] = (ps["labour_saving_per_week"] + ps["waste_saving_per_week"]) * 52
    st.dataframe(ps[["site", "revenue_per_week", "labour_pct", "waste_pct", "Labour saving / month",
                     "Waste saving / month", "Total / year"]]
                 .rename(columns={"site": "Site", "revenue_per_week": "Revenue / week",
                                  "labour_pct": "Labour %", "waste_pct": "Waste %"})
                 .style.format({"Revenue / week": "£{:,.0f}", "Labour %": "{:.1%}", "Waste %": "{:.1%}",
                                "Labour saving / month": "£{:,.0f}", "Waste saving / month": "£{:,.0f}",
                                "Total / year": "£{:,.0f}"}),
                 hide_index=True, width='stretch')

st.caption("Synthetic / example data. Savings are estimates from the rules described in the README, not guarantees.")
