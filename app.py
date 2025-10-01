import streamlit as st
import pandas as pd
import datetime as dt
import matplotlib.pyplot as plt
from io import StringIO

st.set_page_config(page_title="NTAG Glideslope", page_icon="⚓", layout="wide")

colA, colB = st.columns([1,6])
with colA:
    st.image("assets/logo.png", width=180)
with colB:
    st.markdown("<h1 style='margin-bottom:0'>NTAG Glideslope</h1>", unsafe_allow_html=True)
    st.caption("Objective vs Threshold • Incentive Tiers • Coach's Callout")
st.markdown("<hr style='border:1px solid #0a2740'/>", unsafe_allow_html=True)

def nth_weekday_of_month(year, month, weekday, n):
    first = dt.date(year, month, 1)
    first_weekday = first.weekday()
    days_until_weekday = (weekday - first_weekday + 7) % 7
    day = 1 + days_until_weekday + (n - 1) * 7
    return dt.date(year, month, day)

def last_weekday_of_month(year, month, weekday):
    if month == 12:
        next_month = dt.date(year+1, 1, 1)
    else:
        next_month = dt.date(year, month+1, 1)
    last_day = next_month - dt.timedelta(days=1)
    delta = (last_day.weekday() - weekday) % 7
    return last_day - dt.timedelta(days=delta)

def observed_date(d: dt.date):
    if d.weekday() == 5:
        return d - dt.timedelta(days=1)
    if d.weekday() == 6:
        return d + dt.timedelta(days=1)
    return d

def us_federal_holidays_between(start_date: dt.date, end_date: dt.date):
    holidays = set()
    years = set([start_date.year, end_date.year])
    for y in years:
        holidays.add(observed_date(dt.date(y, 1, 1)))
        holidays.add(nth_weekday_of_month(y, 1, 0, 3))
        holidays.add(nth_weekday_of_month(y, 2, 0, 3))
        holidays.add(last_weekday_of_month(y, 5, 0))
        holidays.add(observed_date(dt.date(y, 6, 19)))
        holidays.add(observed_date(dt.date(y, 7, 4)))
        holidays.add(nth_weekday_of_month(y, 9, 0, 1))
        holidays.add(nth_weekday_of_month(y, 10, 0, 2))
        holidays.add(observed_date(dt.date(y, 11, 11)))
        holidays.add(nth_weekday_of_month(y, 11, 3, 4))
        holidays.add(observed_date(dt.date(y, 12, 25)))
    return sorted([d for d in holidays if start_date <= d <= end_date])

def build_production_days(fy_start, fy_end):
    hols = set(us_federal_holidays_between(fy_start, fy_end))
    records = []
    d = fy_start
    idx = 0
    while d <= fy_end:
        is_weekday = d.weekday() < 5
        is_holiday = d in hols
        is_prod = is_weekday and not is_holiday
        if is_prod: idx += 1
        records.append((d, is_prod, idx))
        d += dt.timedelta(days=1)
    df = pd.DataFrame(records, columns=["date", "is_production_day", "prod_day_index"])
    return df

def prod_day_for_date(df, day):
    s = df.loc[df["date"] <= day, "prod_day_index"]
    return int(s.iloc[-1]) if len(s) else 0

def compute_core(today, target_date, annual_goal, actual_to_date, conversion, tier_pct, fy_start, fy_end):
    df_prod = build_production_days(fy_start, fy_end)
    prod_days = int(df_prod["prod_day_index"].max())
    cur_day = prod_day_for_date(df_prod, today)
    tgt_day = prod_day_for_date(df_prod, target_date)
    today_req_baseline = (cur_day / prod_days) * annual_goal if prod_days else 0
    today_req_tier     = today_req_baseline * tier_pct
    delta_vs_baseline  = actual_to_date - today_req_baseline
    delta_vs_tier      = actual_to_date - today_req_tier
    target_req_baseline = (tgt_day / prod_days) * annual_goal if prod_days else 0
    target_req_tier     = target_req_baseline * tier_pct
    remaining_days_to_target = max(tgt_day - cur_day, 0)
    objective_contracts_per_day = ((target_req_tier - actual_to_date) / remaining_days_to_target) if remaining_days_to_target > 0 else 0.0
    objective_contracts_per_week = objective_contracts_per_day * 5
    objective_applicants_per_day = (objective_contracts_per_day / conversion) if conversion > 0 else 0.0
    objective_applicants_per_week = objective_applicants_per_day * 5
    remaining_days_to_eoy = max(prod_days - cur_day, 0)
    threshold_contracts_per_day = ((annual_goal - actual_to_date) / remaining_days_to_eoy) if remaining_days_to_eoy > 0 else 0.0
    threshold_contracts_per_week = threshold_contracts_per_day * 5
    threshold_applicants_per_day = (threshold_contracts_per_day / conversion) if conversion > 0 else 0.0
    threshold_applicants_per_week = threshold_applicants_per_day * 5
    core = dict(prod_days=prod_days, cur_day=cur_day, tgt_day=tgt_day,
        today_req_baseline=today_req_baseline, today_req_tier=today_req_tier,
        delta_vs_baseline=delta_vs_baseline, delta_vs_tier=delta_vs_tier,
        target_req_tier=target_req_tier, remaining_days_to_target=remaining_days_to_target,
        objective_contracts_per_day=objective_contracts_per_day, objective_contracts_per_week=objective_contracts_per_week,
        objective_applicants_per_day=objective_applicants_per_day, objective_applicants_per_week=objective_applicants_per_week,
        remaining_days_to_eoy=remaining_days_to_eoy, threshold_contracts_per_day=threshold_contracts_per_day,
        threshold_contracts_per_week=threshold_contracts_per_week, threshold_applicants_per_day=threshold_applicants_per_day,
        threshold_applicants_per_week=threshold_applicants_per_week)
    return core, df_prod

def plot_cum(prod_days, cur_day, tgt_day, annual_goal, tier_pct, actual_to_date, target_req_tier):
    fig, ax = plt.subplots()
    x = list(range(1, prod_days+1))
    baseline_cum = [i/ prod_days * annual_goal for i in x]
    tier_cum = [v * tier_pct for v in baseline_cum]
    actual_cum = [ (i/cur_day * actual_to_date) if cur_day>0 and i<=cur_day else None for i in x]
    ax.plot(x, baseline_cum, label="Baseline 100%")
    ax.plot(x, tier_cum, label=f"Selected Tier ({int(tier_pct*100)}%)")
    ax.plot([i for i in x if actual_cum[i-1] is not None], [v for v in actual_cum if v is not None], marker="o", linestyle="-", label="Actual")
    ax.scatter([tgt_day],[target_req_tier], marker="x", s=80, label="Target (Tier)")
    ax.set_xlabel("Production Day"); ax.set_ylabel("Cumulative Contracts"); ax.legend(loc="lower right")
    return fig

st.sidebar.header("Settings")
fy_option = st.sidebar.selectbox("Fiscal Year", ["FY25 (Oct 1, 2024 — Sep 30, 2025)", "FY26 (Oct 1, 2025 — Sep 30, 2026)"], index=0)
if "FY26" in fy_option:
    fy_start = dt.date(2025,10,1); fy_end   = dt.date(2026,9,30)
else:
    fy_start = dt.date(2024,10,1); fy_end   = dt.date(2025,9,30)

tab1, tab2, tab3, tab4 = st.tabs(["Dashboard", "Division Splitter", "Station One‑Pager", "Upload Actuals (CSV)"])

with tab1:
    col1, col2, col3 = st.columns(3)
    with col1:
        today = st.date_input("Today's Date", dt.date.today(), min_value=fy_start, max_value=fy_end)
        annual_goal = st.number_input("Annual Goal (ALNAV)", min_value=1, value=3200, step=10)
    with col2:
        actual_to_date = st.number_input("Actual Contracts to Date", min_value=0, value=0, step=1)
        conversion = st.number_input("Conversion Rate (Applicants → Contracts)", min_value=0.01, max_value=1.0, value=0.75, step=0.01, format="%.2f")
    with col3:
        tier = st.selectbox("Tier Target", ["Triton (100%)","Poseidon (110%)","Zeus (125%)"], index=0)
        target_date = st.date_input("Target Calendar Date (earn liberty by)", dt.date.today(), min_value=today, max_value=fy_end)
    tier_map = {"Triton (100%)": 1.00, "Poseidon (110%)": 1.10, "Zeus (125%)": 1.25}; tier_pct = tier_map[tier]
    core, df_prod = compute_core(today, target_date, annual_goal, actual_to_date, conversion, tier_pct, fy_start, fy_end)
    obj_col, thr_col = st.columns(2)
    with obj_col:
        st.subheader("Objective: Tier by Target Date")
        st.metric("Today's Requirement at 100% (cumulative)", f"{core['today_req_baseline']:,.0f}")
        st.metric("Today's Requirement at Selected Tier (cumulative)", f"{core['today_req_tier']:,.0f}")
        st.metric("Current Delta vs 100% (Actual − Baseline)", f"{core['delta_vs_baseline']:,.0f}")
        st.metric("Current Delta vs Tier (Actual − Tier)", f"{core['delta_vs_tier']:,.0f}")
        st.metric("Target-Day Requirement at Selected Tier (cumulative)", f"{core['target_req_tier']:,.0f}")
        st.metric("Remaining Production Days (today → target)", f"{core['remaining_days_to_target']}")
        st.metric("Objective: Contracts per Day", f"{core['objective_contracts_per_day']:,.2f}")
        st.metric("Objective: Contracts per Week (x5)", f"{core['objective_contracts_per_week']:,.2f}")
        st.metric("Objective: Applicants per Day", f"{core['objective_applicants_per_day']:,.2f}")
        st.metric("Objective: Applicants per Week (x5)", f"{core['objective_applicants_per_week']:,.2f}")
    with thr_col:
        st.subheader("Threshold: Minimum Pace to EOY Baseline (100%)")
        st.metric("Remaining Production Days (today → EOY)", f"{core['remaining_days_to_eoy']}")
        st.metric("Threshold: Contracts per Day", f"{core['threshold_contracts_per_day']:,.2f}")
        st.metric("Threshold: Contracts per Week (x5)", f"{core['threshold_contracts_per_week']:,.2f}")
        st.metric("Threshold: Applicants per Day", f"{core['threshold_applicants_per_day']:,.2f}")
        st.metric("Threshold: Applicants per Week (x5)", f"{core['threshold_applicants_per_week']:,.2f}")
    st.markdown('---'); st.subheader("Coach's Callout")
    if core['delta_vs_tier'] >= 0:
        callout = f"Maintain **Tier pace** through **{target_date.strftime('%b %d')}**."
    else:
        if core['objective_contracts_per_day'] > core['threshold_contracts_per_day']:
            callout = f"Run **OBJECTIVE pace** to earn **{tier.split()[0]}** by **{target_date.strftime('%b %d')}** — threshold only maintains baseline."
        else:
            callout = f"Run **OBJECTIVE pace** to earn **{tier.split()[0]}** by **{target_date.strftime('%b %d')}** — threshold pace is insufficient for incentives."
    st.info(callout)
    st.markdown("### Baseline vs Selected Tier vs Actual (cumulative)")
    fig = plot_cum(core['prod_days'], core['cur_day'], core['tgt_day'], annual_goal, tier_pct, actual_to_date, core['target_req_tier'])
    st.pyplot(fig)
    st.caption("Per-week assumes 5 working days. Production days exclude weekends and observed federal holidays.")

with tab2:
    st.subheader("Division Splitter")
    st.caption("Allocate Objective & Threshold numbers across Divisions. Export to CSV and brief each DL.")
    n_div = st.number_input("Number of Divisions", min_value=1, max_value=20, value=7, step=1)
    mode = st.radio("Allocation method", ["Equal share", "Weighted %"], horizontal=True)
    labels = [f"Div {i+1}" for i in range(n_div)]
    if mode == "Equal share":
        weights = [1/n_div]*n_div
        df_weights = pd.DataFrame({"Division": labels, "Weight %": [round(100*w,2) for w in weights]})
    else:
        cols = st.columns(min(n_div,5)); weights = []
        for i, name in enumerate(labels):
            col = cols[i % len(cols)]
            with col:
                w = col.number_input(f"{name} %", min_value=0.0, max_value=100.0, value=float(round(100/n_div,2)), step=0.1)
                weights.append(w/100.0)
        total = sum(weights)
        if total == 0:
            st.error("Weights sum to 0. Please enter positive percentages."); st.stop()
        weights = [w/total for w in weights]
        df_weights = pd.DataFrame({"Division": labels, "Weight %": [round(100*w,2) for w in weights]})
    with st.expander("Pacing Inputs (quick)"):
        today2 = st.date_input("Today's Date", dt.date.today())
        annual2 = st.number_input("Annual Goal (ALNAV)", min_value=1, value=3200, step=10, key="annual2")
        actual2 = st.number_input("Actual Contracts to Date", min_value=0, value=0, step=1, key="actual2")
        conv2 = st.number_input("Conversion Rate", min_value=0.01, max_value=1.0, value=0.75, step=0.01, format="%.2f", key="conv2")
        target2 = st.date_input("Target Calendar Date", dt.date.today(), key="target2")
        tier2 = st.selectbox("Tier Target", ["Triton (100%)","Poseidon (110%)","Zeus (125%)"], index=0, key="tier2")
        tier_map = {"Triton (100%)": 1.00, "Poseidon (110%)": 1.10, "Zeus (125%)": 1.25}; tpct2 = tier_map[tier2]
    core2, _ = compute_core(today2, target2, annual2, actual2, conv2, tpct2, fy_start, fy_end)
    def alloc(x): return [x*w for w in weights]
    df_alloc = pd.DataFrame({
        "Division": labels,
        "Objective Contracts/Day": [round(v,2) for v in alloc(core2["objective_contracts_per_day"])],
        "Objective Contracts/Week (x5)": [round(v,2) for v in alloc(core2["objective_contracts_per_week"])],
        "Objective Applicants/Day": [round(v,2) for v in alloc(core2["objective_applicants_per_day"])],
        "Objective Applicants/Week (x5)": [round(v,2) for v in alloc(core2["objective_applicants_per_week"])],
        "Threshold Contracts/Day": [round(v,2) for v in alloc(core2["threshold_contracts_per_day"])],
        "Threshold Contracts/Week (x5)": [round(v,2) for v in alloc(core2["threshold_contracts_per_week"])],
        "Threshold Applicants/Day": [round(v,2) for v in alloc(core2["threshold_applicants_per_day"])],
        "Threshold Applicants/Week (x5)": [round(v,2) for v in alloc(core2["threshold_applicants_per_week"])],
    })
    st.dataframe(df_alloc, use_container_width=True)
    csv = df_alloc.to_csv(index=False).encode()
    st.download_button("Download Division Plan (CSV)", data=csv, file_name="division_plan.csv", mime="text/csv")

with tab3:
    st.subheader("Station One‑Pager (Print View)")
    st.caption("Minimal layout: Objective, Threshold, Coach's Callout. Use your browser's Print → Save as PDF.")
    today3 = st.date_input("Today's Date", dt.date.today(), key="today3")
    annual3 = st.number_input("Annual Goal (ALNAV)", min_value=1, value=3200, step=10, key="annual3")
    actual3 = st.number_input("Actual Contracts to Date", min_value=0, value=0, step=1, key="actual3")
    conv3 = st.number_input("Conversion Rate", min_value=0.01, max_value=1.0, value=0.75, step=0.01, format="%.2f", key="conv3")
    target3 = st.date_input("Target Calendar Date", dt.date.today(), key="target3")
    tier3 = st.selectbox("Tier Target", ["Triton (100%)","Poseidon (110%)","Zeus (125%)"], index=0, key="tier3")
    tpct3 = {"Triton (100%)":1.00, "Poseidon (110%)":1.10, "Zeus (125%)":1.25}[tier3]
    core3, _ = compute_core(today3, target3, annual3, actual3, conv3, tpct3, fy_start, fy_end)
    st.markdown(f"### Objective Pace to **{target3.strftime('%b %d')}** ({tier3.split()[0]})")
    st.markdown(f"- Contracts/Day: **{core3['objective_contracts_per_day']:.2f}**  •  Contracts/Week (x5): **{core3['objective_contracts_per_week']:.2f}**")
    st.markdown(f"- Applicants/Day: **{core3['objective_applicants_per_day']:.2f}**  •  Applicants/Week (x5): **{core3['objective_applicants_per_week']:.2f}**")
    st.markdown("### Threshold Pace to 100% by EOY")
    st.markdown(f"- Contracts/Day: **{core3['threshold_contracts_per_day']:.2f}**  •  Contracts/Week (x5): **{core3['threshold_contracts_per_week']:.2f}**")
    st.markdown(f"- Applicants/Day: **{core3['threshold_applicants_per_day']:.2f}**  •  Applicants/Week (x5): **{core3['threshold_applicants_per_week']:.2f}**")
    st.markdown("### Coach’s Callout")
    if core3['delta_vs_tier'] >= 0:
        callout = f"Maintain **Tier pace** through **{target3.strftime('%b %d')}**."
    else:
        if core3['objective_contracts_per_day'] > core3['threshold_contracts_per_day']:
            callout = f"Run **OBJECTIVE pace** to earn **{tier3.split()[0]}** by **{target3.strftime('%b %d')}** — threshold only maintains baseline."
        else:
            callout = f"Run **OBJECTIVE pace** to earn **{tier3.split()[0]}** by **{target3.strftime('%b %d')}** — threshold pace is insufficient for incentives."
    st.info(callout)

with tab4:
    st.subheader("Upload Actuals (CSV)")
    st.caption("Upload daily **contracts**. Accepts either columns: `date,contracts_daily` or `date,contracts_cum`.")
    sample = "date,contracts_daily\n2025-07-01,2\n2025-07-02,1\n2025-07-03,0\n"
    st.download_button("Download CSV template", sample, "actuals_template.csv", "text/csv")
    uploaded = st.file_uploader("Choose CSV file", type=["csv"])
    if uploaded is not None:
        import pandas as pd
        import matplotlib.pyplot as plt
        try:
            df = pd.read_csv(uploaded, parse_dates=["date"])
            if "contracts_cum" in df.columns:
                df = df.sort_values("date")
                df["contracts_cum"] = df["contracts_cum"].astype(float)
            elif "contracts_daily" in df.columns:
                df = df.sort_values("date")
                df["contracts_daily"] = df["contracts_daily"].astype(float)
                df["contracts_cum"] = df["contracts_daily"].cumsum()
            else:
                st.error("CSV must have either 'contracts_daily' or 'contracts_cum' column.")
                st.stop()
            st.success("Uploaded and parsed actuals.")
            st.dataframe(df, use_container_width=True, hide_index=True)
            fig, ax = plt.subplots()
            ax.plot(df["date"], df["contracts_cum"], marker="o", label="Actuals (cumulative)")
            ax.set_xlabel("Date"); ax.set_ylabel("Cumulative Contracts"); ax.legend(loc="best")
            st.pyplot(fig)
        except Exception as e:
            st.error(f"Failed to parse CSV: {e}")
