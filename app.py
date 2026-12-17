from calendar import monthrange
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
import numpy as np
import numpy_financial as npf
import requests
import json
import re
import yfinance as yf

# Page styling configuration
st.set_page_config(
    page_title="Convertible Preferred Modeler",
    layout="wide",
    initial_sidebar_state="collapsed",
)

try:
    import plotly.graph_objects as go
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

st.title("📊 Advanced Convertible Preferred Stock Modeler")
st.markdown("Analyze curated convertible preferred profiles, model returns, and review terminal cash flows.")


def load_profile_catalog():
    catalog_path = Path(__file__).parent / "data" / "convertible_profiles.json"
    with catalog_path.open(encoding="utf-8") as catalog_file:
        catalog = json.load(catalog_file)
    profiles = catalog.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError(f"No curated offering profiles found in {catalog_path}.")
    return catalog


def load_sec_candidate_catalog():
    catalog_path = Path(__file__).parent / "data" / "sec_candidates.json"
    with catalog_path.open(encoding="utf-8") as catalog_file:
        return json.load(catalog_file)


def get_latest_underlying_quote(ticker):
    stock = yf.Ticker(ticker)
    try:
        intraday_history = stock.history(
            period="1d", interval="1m", prepost=True
        )
        prices = intraday_history["Close"].dropna()
        if not prices.empty:
            return (
                float(prices.iloc[-1]),
                prices.index[-1],
                "1-minute quote (extended-hours data included when available)",
            )
    except Exception:
        pass

    daily_history = stock.history(period="5d", interval="1d")
    prices = daily_history["Close"].dropna()
    if not prices.empty:
        return (
            float(prices.iloc[-1]),
            regular_session_close_timestamp(prices.index[-1]),
            "Latest regular-session close (intraday quote unavailable)",
        )
    return None, None, "Underlying quote unavailable"


def regular_session_close_timestamp(timestamp):
    if hasattr(timestamp, "to_pydatetime"):
        timestamp = timestamp.to_pydatetime()
    timezone = timestamp.tzinfo or ZoneInfo("America/New_York")
    return datetime.combine(timestamp.date(), time(16), tzinfo=timezone)


def describe_quote_time(timestamp):
    if hasattr(timestamp, "to_pydatetime"):
        timestamp = timestamp.to_pydatetime()
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=ZoneInfo("America/New_York"))

    now = datetime.now(timestamp.tzinfo)
    minutes_old = max(0, int((now - timestamp).total_seconds() // 60))
    if minutes_old < 1:
        age = "less than a minute ago"
    elif minutes_old < 60:
        age = f"{minutes_old} min ago"
    else:
        hours, remaining_minutes = divmod(minutes_old, 60)
        age = f"{hours} hr {remaining_minutes} min ago"

    return f"{timestamp:%b %d, %Y %I:%M %p %Z} ({age})"


PROFILE_CATALOG = load_profile_catalog()
PRESET_PROFILES = {}
for profile_name, profile in PROFILE_CATALOG["profiles"].items():
    maturity_date = profile.get("maturity_date")
    if not maturity_date or date.fromisoformat(maturity_date) < date.today():
        continue
    PRESET_PROFILES[profile_name] = profile
PRESET_PROFILES["Custom (Manual Input / LLM Overwrite)"] = None

st.sidebar.header("Curated offering catalog")
st.sidebar.caption(
    f"Model profiles last curated: {PROFILE_CATALOG.get('updated_at', 'Unknown')}"
)
CANDIDATE_CATALOG = load_sec_candidate_catalog()
last_sec_check = CANDIDATE_CATALOG.get("last_checked_at")
if last_sec_check:
    st.sidebar.caption(f"Last weekly SEC scan: {last_sec_check}")
else:
    st.sidebar.caption("Weekly SEC scan has not completed yet.")
failed_sec_accessions = CANDIDATE_CATALOG.get("failed_accessions", [])
if failed_sec_accessions:
    st.sidebar.warning(
        f"The last SEC scan could not inspect {len(failed_sec_accessions)} filing(s); "
        "check the GitHub Action log before relying on its candidate list."
    )

pending_candidates = [
    candidate
    for candidate in CANDIDATE_CATALOG.get("candidates", [])
    if candidate.get("review_status", "pending") == "pending"
]
with st.sidebar.expander(
    f"SEC candidates pending review ({len(pending_candidates)})", expanded=False
):
    if not pending_candidates:
        st.caption("No recent candidates are waiting for review.")
    else:
        st.caption(
            "These recent filings are leads, not verified or model-ready profiles. "
            "Review the linked filings and manually add complete terms to "
            "data/convertible_profiles.json."
        )
        for candidate in pending_candidates:
            st.markdown(
                f"- [{candidate.get('company') or candidate['cik']} "
                f"({candidate.get('filed', 'date unknown')})]({candidate['url']})"
            )

# Define active preset selection window 
selected_preset = st.selectbox("📂 Select a Known Preferred Asset Profile:", list(PRESET_PROFILES.keys()), index=0)

# Default profile initialization
defaults = {
    "ticker": "GOOGN", "market_price": 41.25, "common_price": 180.00, "par": 50.0, "coupon": 6.25,
    "lower_collar": 351.87, "upper_collar": 439.75, "max_ratio": 0.14210, "min_ratio": 0.11370,
    "maturity_date": None, "next_ex_dividend_date": None
}

# Execute dynamic background price parsing sequence
underlying_quote_timestamp = None
underlying_quote_source = None
underlying_quote_warning = None
if PRESET_PROFILES[selected_preset]:
    cfg = PRESET_PROFILES[selected_preset]
    defaults["ticker"] = cfg["preferred_ticker"]
    defaults["par"] = cfg["par"]
    defaults["coupon"] = cfg["coupon"]
    defaults["lower_collar"] = cfg["lower_collar"]
    defaults["upper_collar"] = cfg["upper_collar"]
    defaults["max_ratio"] = cfg["max_ratio"]
    defaults["min_ratio"] = cfg["min_ratio"]
    defaults["maturity_date"] = date.fromisoformat(cfg["maturity_date"])
    defaults["next_ex_dividend_date"] = date.fromisoformat(cfg["next_ex_dividend_date"])
    settlement_price_label = cfg.get("settlement_price_label", "Underlying Stock Price at Maturity")
    
    with st.spinner(f"Updating market data for {cfg['preferred_ticker']} / {cfg['common_ticker']}..."):
        try:
            pref_stock = yf.Ticker(cfg["preferred_ticker"])
        except Exception:
            defaults["market_price"] = 41.25 if cfg["preferred_ticker"] == "GOOGN" else 50.0
            st.warning(
                f"Could not retrieve {cfg['preferred_ticker']} preferred-share pricing; "
                f"using the preset fallback of ${defaults['market_price']:.2f}."
            )
        else:
            try:
                preferred_history = pref_stock.history(period="1d")
                preferred_prices = preferred_history["Close"].dropna()
                if preferred_prices.empty:
                    raise ValueError("No recent preferred-share closing price was returned.")
                defaults["market_price"] = round(float(preferred_prices.iloc[-1]), 2)
            except Exception:
                defaults["market_price"] = 41.25 if cfg["preferred_ticker"] == "GOOGN" else 50.0
                st.warning(
                    f"Could not retrieve {cfg['preferred_ticker']} preferred-share pricing; "
                    f"using the preset fallback of ${defaults['market_price']:.2f}."
                )

        try:
            common_price, underlying_quote_timestamp, underlying_quote_source = (
                get_latest_underlying_quote(cfg["common_ticker"])
            )
            if common_price is not None:
                defaults["common_price"] = round(common_price, 2)
            else:
                underlying_quote_warning = (
                    f"Could not retrieve a current {cfg['common_ticker']} quote; "
                    f"the model is using its fallback input of "
                    f"${defaults['common_price']:.2f}."
                )
        except Exception:
            underlying_quote_source = "Underlying quote unavailable"
            underlying_quote_warning = (
                f"Could not retrieve a current {cfg['common_ticker']} quote; "
                f"the model is using its fallback input of ${defaults['common_price']:.2f}."
            )

    if underlying_quote_timestamp:
        st.caption(
            f"{cfg['common_ticker']} quote: ${defaults['common_price']:.2f} · "
            f"{describe_quote_time(underlying_quote_timestamp)} · {underlying_quote_source}."
        )
    elif underlying_quote_warning:
        st.warning(underlying_quote_warning)

# 3. SECURE EXTRACTION BLOCK
st.sidebar.markdown("---")
st.sidebar.header("🤖 AI Parameter Extractor")
use_llm = st.sidebar.checkbox("Enable AI Text Parsing Engine")
prospectus_text = st.sidebar.text_area(
    "Prospectus Text (editable and copyable)",
    key="prospectus_text",
    height=250,
)

if use_llm:
    try: 
        hf_token = st.secrets["HF_TOKEN"]
    except KeyError: 
        hf_token = None
    
    if st.sidebar.button("🤖 Run AI Extractor") and hf_token:
        with st.sidebar.spinner("Processing extracted financial payload..."):
            try:
                API_URL = "https://huggingface.co"
                headers = {"Authorization": f"Bearer {hf_token}"}
                system_instruction = (
                    "You are a precise financial parser. You must output ONLY valid raw JSON data matching this exact template layout. "
                    "When multiple filing documents are provided, prefer final prospectus and closing exhibits over preliminary announcements. "
                    "For mandatory convertibles, map the stated Mandatory Conversion Date to maturity_date; do not infer missing dates. "
                    "Do not wrap it in markdown code blocks. Template: "
                    '{"ticker": "XYZ", "market_price": 50.0, "par": 50.0, "coupon": 6.25, "lower_collar": 100.0, "upper_collar": 150.0, '
                    '"max_ratio": 0.1421, "min_ratio": 0.1137, "maturity_date": "YYYY-MM-DD", '
                    '"next_ex_dividend_date": "YYYY-MM-DD"}'
                )
                payload = {
                    "inputs": f"<s>[INST] {system_instruction}\n\nParse this text:\n{prospectus_text} [/INST]",
                    "parameters": {"return_full_text": False, "max_new_tokens": 500, "temperature": 0.1}
                }
                response = requests.post(API_URL, headers=headers, json=payload)
                raw_text = response.json()['generated_text'] if isinstance(response.json(), list) else response.json().get('generated_text', '')
                json_match = re.search(r'{.*}', raw_text, re.DOTALL)
                if json_match:
                    extracted_values = json.loads(json_match.group(0))
                    for date_field in ("maturity_date", "next_ex_dividend_date"):
                        if date_field in extracted_values:
                            try:
                                extracted_values[date_field] = date.fromisoformat(extracted_values[date_field])
                            except (TypeError, ValueError):
                                st.sidebar.warning(f"Could not parse extracted {date_field.replace('_', ' ')}.")
                                extracted_values.pop(date_field)
                    defaults.update(extracted_values)
                    st.sidebar.success("Structural overrides parsed successfully!")
            except Exception as e:
                st.sidebar.error(f"AI Extraction Failure: {str(e)}")

# 4. AUDITABLE PARAMETER WORKSPACE OVERRIDES
st.header("⚙️ Step 1: Asset Structural Parameters Audit")
col1, col2, col3, col4 = st.columns(4)
with col1:
    ticker = st.text_input("Asset Ticker Symbol", value=defaults["ticker"])
    mkt_prc = st.number_input("Preferred Cost Basis ($/Share)", value=float(defaults["market_price"]), step=0.25)
with col2:
    par = st.number_input("Liquidation Par Value ($)", value=float(defaults["par"]), step=1.0)
    coupon = st.number_input("Annual Coupon Rate (%)", value=float(defaults["coupon"]), step=0.05)
with col3:
    lower_c = st.number_input("Lower Price Collar ($)", value=float(defaults["lower_collar"]), step=1.0)
    upper_c = st.number_input("Upper Price Collar ($)", value=float(defaults["upper_collar"]), step=1.0)
with col4:
    max_r = st.number_input("Maximum Conversion Ratio", value=float(defaults["max_ratio"]), format="%.5f")
    min_r = st.number_input("Minimum Conversion Ratio", value=float(defaults["min_ratio"]), format="%.5f")

if PRESET_PROFILES[selected_preset]:
    maturity_date = defaults["maturity_date"]
    next_ex_dividend_date = defaults["next_ex_dividend_date"]
else:
    settlement_price_label = "Underlying Stock Price at Maturity"
    date_col1, date_col2 = st.columns(2)
    with date_col1:
        maturity_date = st.date_input("Maturity Date", value=defaults["maturity_date"])
    with date_col2:
        next_ex_dividend_date = st.date_input(
            "Next Ex-Dividend Date", value=defaults["next_ex_dividend_date"]
        )

if maturity_date is None or next_ex_dividend_date is None:
    st.warning("Enter both a maturity date and the next ex-dividend date to calculate remaining quarters.")
    st.stop()


def add_months(value, months):
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def get_remaining_distribution_schedule(maturity, next_ex_dividend, as_of=None):
    as_of = as_of or date.today()
    quarter_index = 0
    while add_months(next_ex_dividend, quarter_index * 3) <= as_of:
        quarter_index += 1

    upcoming_ex_dividend = add_months(next_ex_dividend, quarter_index * 3)
    if maturity <= as_of:
        return upcoming_ex_dividend, 0

    quarters = 0
    while add_months(next_ex_dividend, quarter_index * 3) <= maturity:
        quarters += 1
        quarter_index += 1
    return upcoming_ex_dividend, quarters


next_ex_dividend_date, quarters_left = get_remaining_distribution_schedule(
    maturity_date, next_ex_dividend_date
)
st.caption(
    f"**Maturity Date:** {maturity_date:%B %d, %Y}  |  "
    f"**Next Ex-Dividend Date:** {next_ex_dividend_date:%B %d, %Y}  |  "
    f"**Remaining Distribution Quarters:** {quarters_left}"
)

# Advanced Valuation Core Mathematics
quarterly_div = (par * (coupon / 100)) / 4
total_dividends = quarterly_div * quarters_left
net_cost_basis = mkt_prc - total_dividends
net_breakeven_common_price = round(float(net_cost_basis / max_r), 2) if max_r > 0 else 0.0

# 5. MATURITY TARGET CONTROLLER
st.header("📈 Step 2: Set Maturity Projection Target")
slider_label = (
    f"Hypothetical {settlement_price_label} ($) "
    f" | [ LATEST UNDERLYING QUOTE: ${defaults['common_price']:.2f} ] "
    f" | [ NET BREAK-EVEN FLOOR: ${net_breakeven_common_price:.2f} ]"
)
target_stock_price = st.slider(slider_label, min_value=float(lower_c * 0.4), max_value=float(upper_c * 1.6), value=float(defaults["common_price"]), step=1.0)

# Helper engine function to evaluate zones across any specific price input
def get_payout_for_price(p):
    if p <= lower_c:
        ratio = max_r
        zone = "Below Floor (Max Ratio)"
    elif p >= upper_c:
        ratio = min_r
        zone = "Above Upper Threshold (Min Ratio)"
    else:
        ratio = par / p
        zone = "Inside Collar (Variable)"
        
    stock_val = ratio * p
    total_val = stock_val + total_dividends
    
    # Internal Rate of Return Matrix setup
    if quarters_left:
        c_flows = [-mkt_prc] + [quarterly_div] * (quarters_left - 1) + [quarterly_div + stock_val]
        irr_v = npf.irr(c_flows)
        ann_irr = ((1 + irr_v) ** 4) - 1 if irr_v is not None else 0.0
    else:
        ann_irr = 0.0
    return ratio, stock_val, total_val, ann_irr, zone

settlement_ratio, terminal_stock_value, total_val, annualized_irr, scenario_desc = get_payout_for_price(target_stock_price)
cagr = (total_val / mkt_prc) ** (1 / (quarters_left / 4)) - 1 if mkt_prc > 0 and quarters_left else 0.0

# Render Dashboard Metrics Display Cards
res1, res2, res3 = st.columns(3)
res1.metric("Compounded Cash Flow IRR (Annual)", f"{annualized_irr*100:.2f}%") 
res2.metric("Simple Yield CAGR", f"{cagr*100:.2f}%")
res3.metric("Total Absolute Holding Return", f"{((total_val / mkt_prc) - 1)*100:.1f}%" if mkt_prc > 0 else "0.0%")
st.info(
    f"**Current Pricing Zone Status:** {scenario_desc}  \n"
    f"**Maturity Date:** {maturity_date:%B %d, %Y}  \n"
    f"**Next Ex-Dividend Date:** {next_ex_dividend_date:%B %d, %Y}  \n"
    f"**Remaining Distribution Quarters:** {quarters_left}"
)

# 6. CHARTING CANVAS INTERFACES
if HAS_PLOTLY:
    st.subheader("📊 Total Return Curve Profile at Maturity (Stock Value + Income)")
    stock_prices = np.linspace(lower_c * 0.4, upper_c * 1.6, 200)
    total_payouts = []
    for p in stock_prices:
        _, _, t_pay, _, _ = get_payout_for_price(p)
        total_payouts.append(t_pay)
        
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=stock_prices, y=total_payouts, mode='lines', name='Total Value Curve Profile', line=dict(color='#2ca02c', width=3)))
    fig.add_trace(go.Scatter(x=[stock_prices[0], stock_prices[-1]], y=[mkt_prc, mkt_prc], mode='lines', name='Net Preferred Cost Basis Floor', line=dict(color='red', dash='dash')))
    fig.add_vline(x=defaults["common_price"], line_width=1.5, line_dash="dot", line_color="blue", annotation_text=" Live Price Intercept", annotation_position="top")
    fig.add_vline(x=net_breakeven_common_price, line_width=1.5, line_dash="dot", line_color="purple", annotation_text=f" True Break-Even Floor: ${net_breakeven_common_price:.2f}", annotation_position="top", annotation_yshift=24)
    
    fig.add_trace(go.Scatter(x=[target_stock_price], y=[total_val], mode='markers', name='Your Simulated Target Point', marker=dict(size=12, color='orange')))
    chart_x_max = max(
        float(stock_prices[-1]),
        defaults["common_price"],
        net_breakeven_common_price,
        target_stock_price,
    )
    fig.update_layout(
        xaxis=dict(
            title=f"{settlement_price_label} ($)",
            range=[0, chart_x_max],
        ),
        yaxis_title="Total Realized Value (Stock + Dividends) ($)",
        legend=dict(
            orientation="h",
            x=0,
            xanchor="left",
            y=-0.32,
            yanchor="top",
        ),
        margin=dict(b=120),
        template="plotly_white",
    )
    st.plotly_chart(fig, use_container_width=True)

# 7. ADDED SCENARIO MATRIX BLOCK
st.header("📋 Step 3: Multi-Price Scenario Matrix Analysis")
st.markdown("Review mathematical step returns automatically running parallel market prices concurrently.")

matrix_prices = [
    round(defaults["common_price"] * 0.7, 2),  # Down 30%
    round(defaults["common_price"] * 0.85, 2), # Down 15%
    round(defaults["common_price"], 2),        # Flat / Live Price
    round(lower_c, 2),                         # Exact Floor Collar Wall
    round(upper_c, 2),                         # Exact Cap Collar Wall
    round(defaults["common_price"] * 1.15, 2), # Up 15%
    round(defaults["common_price"] * 1.3, 2)   # Up 30%
]

# De-duplicate, sort, and clean the matrix array
matrix_prices = sorted(list(set(matrix_prices)))

matrix_rows = []
for mp in matrix_prices:
    rat, s_val, t_val, a_irr, z_desc = get_payout_for_price(mp)
    abs_ret = ((t_val / mkt_prc) - 1) * 100 if mkt_prc > 0 else 0.0
    matrix_rows.append({
        "Hypothetical Stock Price ($)": f"${mp:,.2f}",
        "Pricing Zone Description": z_desc,
        "Resulting Conversion Ratio": f"{rat:.5f}",
        "Final Settled Stock Value ($)": f"${s_val:,.2f}",
        "Total Return Value (Stock + Divs) ($)": f"${t_val:,.2f}",
        "Absolute Return (%)": f"{abs_ret:+.2f}%",
        "Annualized Cash Flow IRR (%)": f"{a_irr * 100:+.2f}%"
    })

st.table(matrix_rows)
