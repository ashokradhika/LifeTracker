"""Wealth tracker - a personal net worth, cash flow, portfolio and retirement dashboard.

Everything you enter is saved to CSV files in the data/ folder next to this script (bills go to
data/bills.csv). The first run starts with empty accounts: set your balances with "Edit balances" in the
sidebar, add transactions, stock buys and retirement contributions, or import transactions from a CSV.
"Load sample data" fills the files with realistic demo numbers if you just want to look around.
Net worth history is built from a snapshot of your balances saved each day you open the app.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------------------------------------
st.set_page_config(page_title="Wealth tracker", page_icon=":material/account_balance_wallet:", layout="wide")

SLATE_BG = "#0F172A"
CARD_BG = "#1E293B"
BORDER = "#334155"
TEXT = "#E2E8F0"
MUTED = "#94A3B8"
EMERALD = "#10B981"  # growth / income
ROSE = "#F43F5E"  # expenses
INDIGO = "#6366F1"  # investments
SKY = "#38BDF8"
AMBER = "#F59E0B"

ALLOCATION_COLORS = {"Cash": EMERALD, "Stocks/ETFs": INDIGO, "401(k) & IRA": SKY, "Other assets": AMBER}

TIMEFRAMES = ["1M", "3M", "6M", "YTD", "1Y", "ALL"]
INCOME_CATEGORIES = ["Salary", "Side income", "Dividends", "Interest", "Other income"]
EXPENSE_CATEGORIES = [
    "Bills", "Taxes", "Housing", "Groceries", "Dining", "Transportation", "Utilities", "Shopping",
    "Subscriptions", "Insurance", "Health", "Entertainment", "Travel", "Other",
]
ACCOUNT_TYPES = ["Cash", "Other asset", "Liability"]
# Balance groups tracked in the net worth history (one column each in data/history.csv).
GROUPS = ["Cash", "Stocks/ETFs", "401(k) & IRA", "Other assets", "Liabilities"]
# Annual employee contribution limits used for the progress bars (2026, under age 50). Edit if yours differ.
CONTRIBUTION_LIMITS = {"401(k)": 24_500.0, "Roth IRA": 7_500.0}

TXN_COLUMNS = ["Date", "Merchant", "Category", "Account", "Amount", "Type"]

DATA_DIR = Path(__file__).parent / "data"  # every CSV the app saves lives here
BILLS_FILE = DATA_DIR / "bills.csv"
BILL_COLUMNS = ["Item", "Category", "Company", "Login_URL", "Amount", "Due_Date", "Frequency", "Status", "Notes"]
BILL_CATEGORIES = ["Bills", "Utilities", "Insurance", "Taxes", "Subscriptions", "Other"]
BILL_FREQUENCIES = ["Monthly", "Quarterly", "Semi-Annual", "Annual", "One-time"]
FREQ_STEP = {"Monthly": 1, "Quarterly": 3, "Semi-Annual": 6, "Annual": 12, "One-time": 0}
BILL_COLORS = {"Bills": "#6366F1", "Utilities": "#38BDF8", "Insurance": "#F59E0B", "Taxes": "#F43F5E",
               "Subscriptions": "#A78BFA", "Other": "#94A3B8"}
DUE_SOON_DAYS = 7


def ts(value) -> pd.Timestamp:
    """pd.Timestamp for a value that is always a valid date here (pandas' stubs also allow NaT)."""
    return cast(pd.Timestamp, pd.Timestamp(value))


# ---------------------------------------------------------------------------------------------------------
# Styling (custom CSS, as requested). Theme colors and fonts live in .streamlit/config.toml; the CSS below
# styles the custom HTML cards and the keyed "panel_*" containers, and hides leftover Streamlit chrome.
# ---------------------------------------------------------------------------------------------------------
CSS = f"""
<style>
/* Hide Streamlit branding bits; keep the header (it holds the sidebar toggle) but make it transparent. */
footer {{visibility: hidden;}}
[data-testid="stDecoration"] {{display: none;}}
[data-testid="stHeader"] {{background: transparent;}}

/* Panels: st.container(border=True, key="panel_...") */
[class*="st-key-panel_"] {{
    background: {CARD_BG};
    border: 1px solid {BORDER} !important;
    border-radius: 12px;
    box-shadow: 0 1px 2px rgba(0,0,0,.25), 0 8px 24px -12px rgba(0,0,0,.45);
}}

/* KPI cards */
.kpi-card {{
    position: relative; overflow: hidden;
    background: linear-gradient(180deg, rgba(255,255,255,0.03), rgba(255,255,255,0)) , {CARD_BG};
    border: 1px solid {BORDER}; border-radius: 12px;
    padding: 18px 20px 16px; min-height: 158px;
    box-shadow: 0 1px 2px rgba(0,0,0,.25), 0 8px 24px -12px rgba(0,0,0,.45);
}}
.kpi-card::before {{
    content: ""; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--accent);
}}
.kpi-card::after {{
    content: ""; position: absolute; right: -40px; top: -40px; width: 140px; height: 140px; border-radius: 50%;
    background: radial-gradient(circle, var(--accent) 0%, transparent 70%); opacity: .12;
}}
.kpi-title {{color: {MUTED}; font-size: .78rem; font-weight: 600; letter-spacing: .06em; text-transform: uppercase;}}
.kpi-value {{color: #F8FAFC; font-size: 1.9rem; font-weight: 700; letter-spacing: -.02em; margin: 6px 0 8px;}}
.kpi-row {{display: flex; align-items: center; gap: 8px; flex-wrap: wrap;}}
.kpi-sub {{color: {MUTED}; font-size: .82rem;}}
.badge {{display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px;
         font-size: .78rem; font-weight: 600;}}
.badge-up {{background: rgba(16,185,129,.14); color: #34D399; border: 1px solid rgba(16,185,129,.35);}}
.badge-down {{background: rgba(244,63,94,.14); color: #FB7185; border: 1px solid rgba(244,63,94,.35);}}
.badge-flat {{background: rgba(148,163,184,.14); color: {MUTED}; border: 1px solid rgba(148,163,184,.3);}}
.progress {{height: 7px; background: rgba(148,163,184,.18); border-radius: 999px; overflow: hidden; margin: 10px 0 6px;}}
.progress > span {{display: block; height: 100%; border-radius: 999px;
                   background: linear-gradient(90deg, {INDIGO}, {SKY});}}

/* Small stat cards in the bills panel */
.stat {{background: {SLATE_BG}; border: 1px solid {BORDER}; border-left: 3px solid var(--accent);
         border-radius: 10px; padding: 10px 14px;}}
.stat-label {{color: {MUTED}; font-size: .72rem; font-weight: 600; letter-spacing: .05em; text-transform: uppercase;}}
.stat-value {{color: #F8FAFC; font-size: 1.25rem; font-weight: 700; margin-top: 2px;}}
.stat-sub {{color: {MUTED}; font-size: .78rem;}}

/* Sidebar brand */
.brand {{display: flex; align-items: center; gap: 12px; margin: 2px 0 6px;}}
.brand-mark {{width: 40px; height: 40px; border-radius: 11px; display: grid; place-items: center;
              background: linear-gradient(135deg, {INDIGO}, {EMERALD}); color: white; font-weight: 800;
              font-size: 1.15rem; box-shadow: 0 6px 18px -6px rgba(99,102,241,.7);}}
.brand-name {{font-weight: 700; font-size: 1.1rem; color: #F8FAFC; line-height: 1.2;}}
.brand-sub {{color: {MUTED}; font-size: .78rem;}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------------------------------------
# Mock data
# ---------------------------------------------------------------------------------------------------------
HOLDINGS_SEED = [
    # Ticker, Name, Shares, Avg cost, Price (sample prices for the demo)
    ("AAPL", "Apple", 120, 148.20, 238.40),
    ("MSFT", "Microsoft", 55, 310.75, 468.10),
    ("NVDA", "NVIDIA", 140, 62.30, 172.25),
    ("GOOGL", "Alphabet", 90, 128.40, 196.30),
    ("AMZN", "Amazon", 80, 132.10, 221.45),
    ("VOO", "Vanguard S&P 500 ETF", 45, 385.20, 590.80),
    ("QQQ", "Invesco QQQ Trust", 18, 360.50, 525.10),
]
RETIREMENT_SEED = [
    ("401(k)", "Target Retirement 2055 Fund", 98_400.0),
    ("401(k)", "S&P 500 Index Fund", 51_900.0),
    ("401(k)", "International Index Fund", 15_200.0),
    ("Roth IRA", "Total Stock Market Index (VTI)", 30_600.0),
    ("Roth IRA", "Total Bond Market (BND)", 7_400.0),
]
ACCOUNTS_SEED = [
    ("Checking", "Cash", 12_450.0),
    ("High-yield savings", "Cash", 32_800.0),
    ("Vehicle", "Other asset", 24_000.0),
    ("Crypto wallet", "Other asset", 8_200.0),
    ("Credit card", "Liability", -2_780.0),
]


def _mock_transactions(rng: np.random.Generator, start: pd.Timestamp, today: pd.Timestamp) -> pd.DataFrame:
    rows: list[tuple] = []

    for month in pd.period_range(start, today, freq="M"):
        first = month.start_time
        days = month.days_in_month
        years_in = max(0, (first - start).days // 365)

        def add(day: int, merchant: str, category: str, account: str, amount: float) -> None:
            d = first + pd.Timedelta(days=min(max(day, 1), days) - 1)
            if start <= d <= today:
                rows.append((d, merchant, category, account, round(amount, 2)))

        def rand_day() -> int:
            return int(rng.integers(1, days + 1))

        # Income
        salary = 4_150 * 1.035**years_in
        add(1, "Acme Corp payroll", "Salary", "Checking", salary)
        add(15, "Acme Corp payroll", "Salary", "Checking", salary)
        add(28, "High-yield savings interest", "Interest", "High-yield savings", rng.uniform(95, 125))
        if month.month in (3, 6, 9, 12):
            add(24, "Vanguard dividend", "Dividends", "Checking", rng.uniform(260, 430))
        if rng.random() < 0.35:
            add(rand_day(), "Upwork freelance", "Side income", "Checking", rng.uniform(450, 1_600))

        # Fixed bills
        add(1, "Rocket Mortgage", "Housing", "Checking", -2_350)
        add(5, "GEICO auto insurance", "Insurance", "Checking", -142.60)
        add(8, "Comcast Xfinity", "Utilities", "Checking", -79.99)
        add(12, "PG&E", "Utilities", "Checking", -rng.uniform(90, 210))
        add(18, "Verizon Wireless", "Utilities", "Checking", -85.00)
        add(2, "Planet Fitness", "Health", "Credit card", -24.99)
        add(3, "Apple iCloud+", "Subscriptions", "Credit card", -2.99)
        add(10, "Netflix", "Subscriptions", "Credit card", -15.49)
        add(14, "Spotify", "Subscriptions", "Credit card", -11.99)

        # Variable spending
        for _ in range(rng.integers(4, 7)):
            store = rng.choice(["Whole Foods Market", "Trader Joe's", "Costco", "Safeway"])
            add(rand_day(), str(store), "Groceries", "Credit card", -rng.uniform(45, 210))
        for _ in range(rng.integers(4, 10)):
            place = rng.choice(["Chipotle", "Starbucks", "DoorDash", "Sweetgreen", "Blue Plate Bistro"])
            add(rand_day(), str(place), "Dining", "Credit card", -rng.uniform(7, 85))
        for _ in range(rng.integers(2, 4)):
            add(rand_day(), "Shell", "Transportation", "Credit card", -rng.uniform(42, 72))
        for _ in range(rng.integers(0, 4)):
            add(rand_day(), "Uber", "Transportation", "Credit card", -rng.uniform(12, 38))
        for _ in range(rng.integers(2, 5)):
            shop = rng.choice(["Amazon", "Target", "Best Buy", "IKEA"])
            add(rand_day(), str(shop), "Shopping", "Credit card", -rng.uniform(18, 220))
        if rng.random() < 0.1:
            add(rand_day(), "Apple Store", "Shopping", "Credit card", -rng.uniform(600, 1_300))
        for _ in range(rng.integers(0, 3)):
            fun = rng.choice(["AMC Theatres", "Steam", "Ticketmaster"])
            add(rand_day(), str(fun), "Entertainment", "Credit card", -rng.uniform(15, 140))
        if rng.random() < 0.3:
            add(rand_day(), "CVS Pharmacy", "Health", "Credit card", -rng.uniform(12, 65))
        if month.month in (3, 7, 11) and rng.random() < 0.7:
            add(rand_day(), "Delta Air Lines", "Travel", "Credit card", -rng.uniform(380, 900))
            add(rand_day(), "Airbnb", "Travel", "Credit card", -rng.uniform(550, 1_400))

    txns = pd.DataFrame(rows, columns=["Date", "Merchant", "Category", "Account", "Amount"])
    txns["Type"] = np.where(txns["Amount"] >= 0, "Income", "Expense")
    return txns.sort_values("Date", ascending=False, ignore_index=True)


def _mock_history(
    rng: np.random.Generator, start: pd.Timestamp, today: pd.Timestamp, current: dict[str, float]
) -> pd.DataFrame:
    """Daily balances for each asset group, ending exactly at today's balances."""
    dates = pd.date_range(start, today, freq="D")
    n = len(dates)
    t = np.linspace(0, 1, n)
    days = np.arange(n)

    def walk(mu: float, sigma: float) -> np.ndarray:
        steps = rng.normal(mu, sigma, n)
        steps[0] = 0
        path = np.exp(np.cumsum(steps))
        return path / path[-1]

    stocks = current["Stocks/ETFs"] * walk(0.00045, 0.011)
    retire = (0.58 + 0.42 * t) * walk(0.00015, 0.006)
    retire = current["401(k) & IRA"] * retire / retire[-1]
    cash = (0.62 + 0.38 * t) + 0.03 * np.sin(days * 2 * np.pi / 15)
    cash = current["Cash"] * cash / cash[-1]
    crypto = current["Other assets"] * 0.25 * walk(0.0006, 0.035)
    vehicle = current["Other assets"] * 0.75 * (1.29 - 0.29 * t)
    liab = current["Liabilities"] * (1 + 0.35 * np.sin(days * 2 * np.pi / 30))
    liab[-1] = current["Liabilities"]
    return pd.DataFrame(
        {
            "Cash": cash,
            "Stocks/ETFs": stocks,
            "401(k) & IRA": retire,
            "Other assets": vehicle + crypto,
            "Liabilities": liab,
        },
        index=pd.DatetimeIndex(dates, name="Date"),
    )


def current_balances(data: dict) -> dict[str, float]:
    acc = data["accounts"]
    holdings = data["holdings"]
    return {
        "Cash": float(acc.loc[acc["Type"] == "Cash", "Balance"].sum()),
        "Stocks/ETFs": float((holdings["Shares"] * holdings["Price"]).sum()),
        "401(k) & IRA": float(data["retirement"]["Balance"].sum()),
        "Other assets": float(acc.loc[acc["Type"] == "Other asset", "Balance"].sum()),
        "Liabilities": float(acc.loc[acc["Type"] == "Liability", "Balance"].sum()),
    }


def make_mock_data(seed: int = 7) -> dict:
    """Realistic demo data: ~$428k net worth, tech stocks/ETFs, a 401(k) and Roth IRA, salary and expenses."""
    rng = np.random.default_rng(seed)
    today = ts(date.today())
    start = ts(today - pd.DateOffset(years=3)).normalize()
    jan = ts(date(today.year, 1, 15))
    data = {
        "transactions": _mock_transactions(rng, start, today),
        "holdings": pd.DataFrame(HOLDINGS_SEED, columns=TABLES["holdings"]),
        "retirement": pd.DataFrame(RETIREMENT_SEED, columns=TABLES["retirement"]),
        "accounts": pd.DataFrame(ACCOUNTS_SEED, columns=TABLES["accounts"]),
        "contributions": pd.DataFrame([(jan, "401(k)", 22_000.0), (jan, "Roth IRA", 6_000.0)],
                                      columns=TABLES["contributions"]),
    }
    data["history"] = _mock_history(rng, start, today, current_balances(data))
    return data


# ---------------------------------------------------------------------------------------------------------
# Storage: one CSV per table in data/. Read fresh on every rerun, written right after each change.
# ---------------------------------------------------------------------------------------------------------
TABLES = {
    "accounts": ["Account", "Type", "Balance"],
    "holdings": ["Ticker", "Name", "Shares", "Avg cost", "Price"],
    "retirement": ["Account", "Fund", "Balance"],
    "contributions": ["Date", "Account", "Amount"],
    "transactions": TXN_COLUMNS,
    "history": ["Date", *GROUPS],
}
NUMERIC = {
    "accounts": ["Balance"], "holdings": ["Shares", "Avg cost", "Price"], "retirement": ["Balance"],
    "contributions": ["Amount"], "transactions": ["Amount"], "history": GROUPS,
}
STARTER_ACCOUNTS = [("Checking", "Cash", 0.0), ("Savings", "Cash", 0.0), ("Credit card", "Liability", 0.0)]


def empty_data() -> dict:
    """A fresh start: no money anywhere, just a checking, savings and credit card account to fill in."""
    data = {name: pd.DataFrame(columns=cols) for name, cols in TABLES.items()}
    data["accounts"] = pd.DataFrame(STARTER_ACCOUNTS, columns=TABLES["accounts"])
    return data


def save_data(data: dict, *names: str) -> None:
    """Write the named tables (all of them if none are named) to data/<name>.csv."""
    DATA_DIR.mkdir(exist_ok=True)
    for name in names or TABLES:
        df = data[name]
        if name == "history" and "Date" not in df.columns:
            df = df.rename_axis("Date").reset_index()
        df = df[TABLES[name]].copy()
        if "Date" in df.columns:
            df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
        df.to_csv(DATA_DIR / f"{name}.csv", index=False)


def load_data() -> dict:
    if not DATA_DIR.exists():
        save_data(empty_data())
    data = {}
    for name, cols in TABLES.items():
        path = DATA_DIR / f"{name}.csv"
        df = pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists() else pd.DataFrame(columns=cols)
        for col in cols:
            if col not in df.columns:
                df[col] = ""
        df = df[cols].copy()
        for col in cols:
            if col == "Date":
                df[col] = pd.to_datetime(df[col], errors="coerce")
            elif col in NUMERIC[name]:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).astype(float)
            else:
                df[col] = df[col].fillna("").astype(str).str.strip()
        if "Date" in cols:
            df = df.dropna(subset=["Date"])
        data[name] = df.reset_index(drop=True)
    txns = data["transactions"]
    txns["Type"] = np.where(txns["Amount"] >= 0, "Income", "Expense")
    data["transactions"] = txns.sort_values("Date", ascending=False, ignore_index=True, kind="stable")
    data["history"] = data["history"].set_index("Date").sort_index()
    return data


def load_sample_data() -> None:
    save_data(make_mock_data())


data: dict = load_data()
st.session_state.setdefault("imported_files", set())
has_wealth_data = not (
    data["transactions"].empty and data["holdings"].empty and data["retirement"].empty
    and (data["accounts"]["Balance"] == 0).all()
)


# ---------------------------------------------------------------------------------------------------------
# Data actions (sidebar forms and CSV import)
# ---------------------------------------------------------------------------------------------------------
def add_transaction(when: date, merchant: str, category: str, account: str, amount: float) -> None:
    row = pd.DataFrame(
        [[ts(when), merchant, category, account, amount, "Income" if amount >= 0 else "Expense"]],
        columns=TXN_COLUMNS,
    )
    data["transactions"] = pd.concat([row, data["transactions"]], ignore_index=True).sort_values(
        "Date", ascending=False, ignore_index=True, kind="stable"
    )
    accounts = data["accounts"]
    accounts.loc[accounts["Account"] == account, "Balance"] += amount
    save_data(data, "transactions", "accounts")


def add_stock(ticker: str, shares: float, price: float, price_only: bool) -> str | None:
    """Buy shares (paid from checking) or just update a price. Returns an error message, or None."""
    holdings = data["holdings"]
    match = holdings["Ticker"] == ticker
    if price_only:
        if not match.any():
            return f"{ticker} isn't in your portfolio yet. Untick “Only update the price” to buy it."
        holdings.loc[match, "Price"] = price
        save_data(data, "holdings")
        return None
    if match.any():
        old_shares = float(holdings.loc[match, "Shares"].iloc[0])
        old_cost = float(holdings.loc[match, "Avg cost"].iloc[0])
        holdings.loc[match, "Avg cost"] = (old_shares * old_cost + shares * price) / (old_shares + shares)
        holdings.loc[match, "Shares"] = old_shares + shares
        holdings.loc[match, "Price"] = price
    else:
        new = pd.DataFrame([[ticker, ticker, shares, price, price]], columns=holdings.columns)
        data["holdings"] = pd.concat([holdings, new], ignore_index=True)
    accounts = data["accounts"]
    accounts.loc[accounts["Account"] == "Checking", "Balance"] -= shares * price
    save_data(data, "holdings", "accounts")
    return None


def add_contribution(account: str, amount: float, when: date) -> None:
    """Payroll contribution: spread across the account's funds in proportion to their balances."""
    ret = data["retirement"]
    mask = ret["Account"] == account
    total = float(ret.loc[mask, "Balance"].sum())
    if not mask.any():  # no funds listed for this account yet: start one
        new = pd.DataFrame([[account, "Contributions", amount]], columns=TABLES["retirement"])
        data["retirement"] = pd.concat([ret, new], ignore_index=True)
    elif total > 0:
        ret.loc[mask, "Balance"] += amount * ret.loc[mask, "Balance"] / total
    else:
        ret.loc[mask, "Balance"] += amount / int(mask.sum())
    row = pd.DataFrame([[ts(when), account, amount]], columns=TABLES["contributions"])
    data["contributions"] = pd.concat([data["contributions"], row], ignore_index=True)
    save_data(data, "retirement", "contributions")


def import_csv(upload) -> tuple[int, str | None]:
    """Append transactions from a CSV. Returns (rows added, error message)."""
    try:
        raw = pd.read_csv(upload)
    except Exception as exc:  # noqa: BLE001 - show any parse problem to the user
        return 0, f"Couldn't read that file: {exc}"
    cols = {c.strip().lower(): c for c in raw.columns}
    pick = lambda *names: next((cols[n] for n in names if n in cols), None)  # noqa: E731
    date_col, amount_col = pick("date"), pick("amount")
    if date_col is None or amount_col is None:
        return 0, "The CSV needs at least a **Date** and an **Amount** column. Download the template for the format."
    out = pd.DataFrame(
        {
            "Date": pd.to_datetime(raw[date_col], errors="coerce"),
            "Merchant": raw[m] if (m := pick("merchant", "description", "source", "payee", "name")) else "Imported",
            "Category": raw[c] if (c := pick("category")) else "Uncategorized",
            "Account": raw[a] if (a := pick("account")) else "Imported",
            "Amount": pd.to_numeric(
                raw[amount_col].astype(str).str.replace(r"[$,\s]", "", regex=True), errors="coerce"
            ),
        }
    )
    # If there's a Type column and amounts are all positive, make expenses negative.
    if (type_col := pick("type")) and (out["Amount"] >= 0).all():
        is_expense = raw[type_col].astype(str).str.lower().str.startswith(("exp", "debit", "withdraw"))
        out.loc[is_expense, "Amount"] *= -1
    out = out.dropna(subset=["Date", "Amount"])
    if out.empty:
        return 0, "No usable rows found (check the Date and Amount values)."
    for col in ["Merchant", "Category", "Account"]:
        out[col] = out[col].fillna("").astype(str).replace("", "Uncategorized" if col == "Category" else "Imported")
    out["Type"] = np.where(out["Amount"] >= 0, "Income", "Expense")
    data["transactions"] = pd.concat([out, data["transactions"]], ignore_index=True).sort_values(
        "Date", ascending=False, ignore_index=True, kind="stable"
    )
    save_data(data, "transactions")
    return len(out), None


@st.dialog("Edit balances", width="large", icon=":material/edit:")
def edit_balances_dialog() -> None:
    st.caption("Type in your real balances. Use the table toolbar to add or delete rows, then click Save. "
               "Debts (type Liability) are saved as negative amounts.")
    tab_acc, tab_stk, tab_ret = st.tabs(
        [":material/account_balance: Accounts", ":material/show_chart: Stocks & ETFs",
         ":material/savings: 401(k) & IRA"]
    )
    with tab_acc:
        accounts = st.data_editor(
            data["accounts"], num_rows="dynamic", hide_index=True, key="edit_accounts",
            alt="Editable list of accounts with type and balance",
            column_config={
                "Account": st.column_config.TextColumn("Account", required=True),
                "Type": st.column_config.SelectboxColumn("Type", options=ACCOUNT_TYPES, required=True,
                                                         help="Cash: bank accounts. Other asset: car, home, crypto. "
                                                         "Liability: credit cards and loans."),
                "Balance": st.column_config.NumberColumn("Balance", format="dollar", required=True, default=0.0),
            },
        )
    with tab_stk:
        stocks = st.data_editor(
            data["holdings"], num_rows="dynamic", hide_index=True, key="edit_holdings",
            alt="Editable list of stock and ETF holdings",
            column_config={
                "Ticker": st.column_config.TextColumn("Ticker", required=True, max_chars=10),
                "Name": st.column_config.TextColumn("Name"),
                "Shares": st.column_config.NumberColumn("Shares", min_value=0.0, format="%g", required=True),
                "Avg cost": st.column_config.NumberColumn("Avg cost", min_value=0.0, format="dollar", required=True),
                "Price": st.column_config.NumberColumn("Current price", min_value=0.0, format="dollar",
                                                       required=True),
            },
        )
    with tab_ret:
        funds = st.data_editor(
            data["retirement"], num_rows="dynamic", hide_index=True, key="edit_retirement",
            alt="Editable list of retirement funds with balances",
            column_config={
                "Account": st.column_config.SelectboxColumn("Account", options=list(CONTRIBUTION_LIMITS),
                                                            required=True),
                "Fund": st.column_config.TextColumn("Fund", required=True),
                "Balance": st.column_config.NumberColumn("Balance", format="dollar", required=True, default=0.0),
            },
        )

    if st.button("Save", icon=":material/save:", type="primary", width="stretch"):
        accounts = accounts.dropna(subset=["Account"])
        accounts = accounts[accounts["Account"].astype(str).str.strip() != ""].copy()
        accounts["Type"] = accounts["Type"].fillna("Cash")
        accounts["Balance"] = accounts["Balance"].fillna(0.0)
        debt = accounts["Type"] == "Liability"
        accounts.loc[debt, "Balance"] = -accounts.loc[debt, "Balance"].abs()
        stocks = stocks.dropna(subset=["Ticker"]).fillna({"Shares": 0.0, "Avg cost": 0.0, "Price": 0.0})
        stocks["Ticker"] = stocks["Ticker"].astype(str).str.strip().str.upper()
        stocks = stocks[stocks["Ticker"] != ""].copy()
        stocks["Name"] = stocks["Name"].fillna("").astype(str).str.strip()
        stocks.loc[stocks["Name"] == "", "Name"] = stocks["Ticker"]
        funds = funds.dropna(subset=["Account", "Fund"]).fillna({"Balance": 0.0})
        data.update(accounts=accounts, holdings=stocks, retirement=funds)
        save_data(data, "accounts", "holdings", "retirement")
        st.rerun()

    with st.expander("Delete all wealth data", icon=":material/delete_forever:"):
        st.caption("Clears accounts, stocks, retirement funds, contributions, transactions and net worth history. "
                   "Bills are kept.")
        confirm = st.checkbox("Yes, delete all of it")
        if st.button("Delete all wealth data", disabled=not confirm, icon=":material/delete:"):
            save_data(empty_data())
            st.rerun()


# ---------------------------------------------------------------------------------------------------------
# Bills, utilities & taxes. Bills are saved to data/bills.csv.
# Each row is one payment; recurring bills get a new row each time they come due.
# ---------------------------------------------------------------------------------------------------------
def _bill_seed(today: pd.Timestamp) -> pd.DataFrame:
    """Sample bills around the current month, used only when bills.csv doesn't exist yet."""
    m0 = today.to_period("M").start_time
    seed = [
        # Item, Category, Amount, day, month offset, Frequency
        ("Mortgage payment", "Bills", 2350.00, 1, 0, "Monthly"),
        ("Electricity", "Utilities", 142.37, 15, 0, "Monthly"),
        ("Water & sewer", "Utilities", 68.90, 20, 0, "Monthly"),
        ("Natural gas", "Utilities", 96.15, 8, 0, "Monthly"),
        ("Internet", "Utilities", 79.99, 5, 0, "Monthly"),
        ("Mobile phone", "Bills", 85.00, 12, 0, "Monthly"),
        ("Car insurance", "Insurance", 678.00, 15, 1, "Semi-Annual"),
        ("Homeowners insurance", "Insurance", 1325.00, 1, 2, "Annual"),
        ("Property tax", "Taxes", 2140.00, 1, 2, "Semi-Annual"),
        ("Estimated federal tax", "Taxes", 1800.00, 15, 1, "Quarterly"),
        ("Vehicle registration", "Taxes", 186.00, 4, 0, "Annual"),
    ]
    rows = []
    for item, cat, amt, day, off, freq in seed:
        due = m0 + pd.DateOffset(months=off) + pd.Timedelta(days=day - 1)
        rows.append([item, cat, "", "", amt, due, freq, "Paid" if due < today - pd.Timedelta(days=4) else "Pending", ""])
    return pd.DataFrame(rows, columns=BILL_COLUMNS)


def load_bills() -> pd.DataFrame:
    if not BILLS_FILE.exists():
        save_bills(_bill_seed(ts(date.today())))
    df = pd.read_csv(BILLS_FILE, dtype={"Item": str, "Company": str, "Login_URL": str, "Notes": str})
    for col in BILL_COLUMNS:
        if col not in df.columns:
            df[col] = None
    df = df[BILL_COLUMNS].copy()
    df["Amount"] = pd.to_numeric(df["Amount"], errors="coerce").fillna(0.0)
    df["Due_Date"] = pd.to_datetime(df["Due_Date"], errors="coerce")
    for col in ["Item", "Category", "Company", "Login_URL", "Frequency", "Status", "Notes"]:
        df[col] = df[col].fillna("").astype(str)
    df.loc[~df["Status"].isin(["Paid", "Pending"]), "Status"] = "Pending"
    return df


def save_bills(df: pd.DataFrame) -> None:
    out = df[BILL_COLUMNS].copy()
    out["Due_Date"] = pd.to_datetime(out["Due_Date"], errors="coerce")
    out = out.sort_values(["Due_Date", "Item"], na_position="last")
    out.insert(0, "Month", out["Due_Date"].dt.strftime("%b %Y"))
    out["Due_Date"] = out["Due_Date"].dt.strftime("%Y-%m-%d")
    out.to_csv(BILLS_FILE, index=False)


def normalize_url(url: str) -> str:
    url = url.strip()
    if url and not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url


def missing_recurring_bills(log: pd.DataFrame, month: pd.Period) -> pd.DataFrame:
    """Recurring bills that fall due in `month` but aren't in the log yet (amount copied from last time)."""
    new_rows = []
    dated = log.dropna(subset=["Due_Date"])
    for _, rows in dated.groupby(dated["Item"].str.strip()):
        rows = rows.sort_values("Due_Date")
        before = rows[rows["Due_Date"] < month.start_time]
        if before.empty:
            continue
        latest = before.iloc[-1]
        step = FREQ_STEP.get(latest["Frequency"], 0)
        if step == 0 or rows["Due_Date"].between(month.start_time, month.end_time).any():
            continue
        anchor = rows["Due_Date"].iloc[0]
        gap = (month.year - anchor.year) * 12 + (month.month - anchor.month)
        if gap <= 0 or gap % step:
            continue
        new_rows.append([latest["Item"], latest["Category"], latest["Company"], latest["Login_URL"], latest["Amount"],
                         anchor + pd.DateOffset(months=gap), latest["Frequency"], "Pending", ""])
    return pd.DataFrame(new_rows, columns=BILL_COLUMNS)


def add_recurring_bills(month_label: str) -> None:
    month = ts(month_label).to_period("M")
    log = load_bills()
    new = missing_recurring_bills(log, month)
    if not new.empty:
        save_bills(pd.concat([log, new], ignore_index=True))
        st.toast(f"Added {len(new)} bills for {month_label}. Amounts are copied from last time; edit any that differ.",
                 icon=":material/playlist_add_check:")


def pay_bill(item: str, due: str) -> None:
    """Mark one bill paid, and record it as an expense paid from checking."""
    log = load_bills()
    match = (log["Item"] == item) & (log["Due_Date"] == ts(due))
    if not match.any():
        st.toast("That bill changed in the meantime; nothing was paid.", icon=":material/error:")
        return
    row = log[match].iloc[0]
    if row["Status"] == "Paid":
        return
    log.loc[match, "Status"] = "Paid"
    save_bills(log)
    add_transaction(date.today(), row["Company"] or row["Item"], row["Category"], "Checking", -float(row["Amount"]))
    st.toast(f"Paid {item}: ${row['Amount']:,.2f} from checking", icon=":material/check_circle:")


def on_bill_action() -> None:
    """Callback for the Upcoming bills action menu."""
    click = st.session_state.get("bill_action")
    rows = st.session_state.get("_bill_rows", [])
    if click is None or not 0 <= click.row < len(rows):
        return
    item, due = rows[click.row]
    if "paid" in click.label.lower():
        pay_bill(item, due)
    else:
        st.session_state["_open_company"] = item


@st.dialog("Company", icon=":material/apartment:")
def company_dialog(item: str) -> None:
    log = load_bills()
    rows = log[log["Item"] == item]
    named, linked = rows[rows["Company"] != ""], rows[rows["Login_URL"] != ""]
    name = named["Company"].iloc[-1] if not named.empty else ""
    url = linked["Login_URL"].iloc[-1] if not linked.empty else ""
    st.caption(item)
    st.subheader(name or "No company yet", anchor=False)
    if url:
        st.link_button("Open member login", url, icon=":material/open_in_new:", type="primary", width="stretch",
                       help=f"Opens {url} in a new tab")
    else:
        st.info("Add the member login address below to get a one-click link.")
    with st.expander("Edit company details", icon=":material/edit:", expanded=not (name and url)):
        with st.form("company_form", border=False):
            new_name = st.text_input("Company name", value=name, placeholder="e.g. City Power")
            new_url = st.text_input("Member login address", value=url, placeholder="e.g. citypower.com/login")
            if st.form_submit_button("Save for all payments of this bill", icon=":material/save:", type="primary"):
                log.loc[log["Item"] == item, "Company"] = new_name.strip()
                log.loc[log["Item"] == item, "Login_URL"] = normalize_url(new_url)
                save_bills(log)
                st.rerun()


TEMPLATE_CSV = (
    "Date,Merchant,Category,Account,Amount\n"
    "2026-12-01,Acme Corp payroll,Salary,Checking,4350.00\n"
    "2026-12-03,Whole Foods Market,Groceries,Credit card,-128.45\n"
    "2026-12-05,Netflix,Subscriptions,Credit card,-15.49\n"
)


# ---------------------------------------------------------------------------------------------------------
# Sidebar: brand, timeframe, quick entry, import
# ---------------------------------------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="brand"><div class="brand-mark">W</div><div>'
        '<div class="brand-name">Wealth tracker</div><div class="brand-sub">Personal finance dashboard</div>'
        "</div></div>",
        unsafe_allow_html=True,
    )
    st.space("small")
    timeframe = st.pills("Timeframe", TIMEFRAMES, default="6M", required=True, key="timeframe", width="stretch")

    st.space("small")
    with st.expander("Add transaction / asset", icon=":material/add_circle:"):
        kind = st.pills(
            "Entry type", ["Income", "Expense", "Bill", "Stock", "401(k)/IRA"], default="Expense", required=True,
            key="entry_type",
        )
        with st.form(f"add_{kind}", clear_on_submit=True, border=False):
            if kind in ("Income", "Expense"):
                is_income = kind == "Income"
                when = st.date_input("Date", value=date.today(), max_value=date.today())
                who = st.text_input("Source" if is_income else "Merchant",
                                    placeholder="e.g. Acme Corp payroll" if is_income else "e.g. Trader Joe's")
                category = st.selectbox("Category", INCOME_CATEGORIES if is_income else EXPENSE_CATEGORIES)
                acc_df = data["accounts"]
                cash_names = acc_df.loc[acc_df["Type"] == "Cash", "Account"].tolist()
                debt_names = acc_df.loc[acc_df["Type"] == "Liability", "Account"].tolist()
                account = st.selectbox("Account", cash_names if is_income else [*debt_names, *cash_names])
                amount = st.number_input("Amount ($)", min_value=0.0, step=10.0, format="%.2f")
            elif kind == "Bill":
                bill_item = st.text_input("Bill", placeholder="e.g. Electricity")
                bill_company = st.text_input("Company (optional)", placeholder="e.g. City Power")
                bill_category = st.selectbox("Category", BILL_CATEGORIES, index=1)
                bill_amount = st.number_input("Amount ($)", min_value=0.0, step=10.0, format="%.2f")
                bill_due = st.date_input("Due date", value=date.today())
                bill_freq = st.selectbox("Repeats", BILL_FREQUENCIES)
                bill_url = st.text_input("Member login (optional)", placeholder="e.g. citypower.com/login")
            elif kind == "Stock":
                ticker = st.text_input("Ticker", placeholder="e.g. AAPL", max_chars=10)
                shares = st.number_input("Shares bought", min_value=0.0, step=1.0)
                price = st.number_input("Price per share ($)", min_value=0.0, step=1.0, format="%.2f")
                price_only = st.checkbox("Only update the price (no purchase)")
            else:
                ret_account = st.selectbox("Account", list(CONTRIBUTION_LIMITS))
                ret_amount = st.number_input("Contribution ($)", min_value=0.0, step=100.0, format="%.2f")
                ret_when = st.date_input("Date", value=date.today(), max_value=date.today())
            submitted = st.form_submit_button("Add", icon=":material/add:", type="primary", width="stretch")

        if submitted:
            if kind in ("Income", "Expense"):
                if not account:
                    st.error("Add an account first with **Edit balances** below.")
                elif not who.strip() or amount <= 0:
                    st.error("Enter a name and an amount above $0.")
                else:
                    signed = amount if kind == "Income" else -amount
                    add_transaction(when, who.strip(), category, account, signed)
                    st.toast(f"Added {kind.lower()}: {who.strip()} ${amount:,.2f}", icon=":material/check_circle:")
            elif kind == "Bill":
                if not bill_item.strip() or bill_amount <= 0:
                    st.error("Enter a bill name and an amount above $0.")
                else:
                    new_bill = pd.DataFrame(
                        [[bill_item.strip(), bill_category, bill_company.strip(), normalize_url(bill_url), bill_amount,
                          ts(bill_due), bill_freq, "Pending", ""]], columns=BILL_COLUMNS)
                    save_bills(pd.concat([load_bills(), new_bill], ignore_index=True))
                    st.toast(f"Added bill: {bill_item.strip()} ${bill_amount:,.2f} due {bill_due:%b %d}",
                             icon=":material/check_circle:")
            elif kind == "Stock":
                symbol = ticker.strip().upper()
                if not symbol or price <= 0 or (not price_only and shares <= 0):
                    st.error("Enter a ticker, a price above $0 and (unless only updating the price) shares.")
                elif err := add_stock(symbol, shares, price, price_only):
                    st.error(err)
                else:
                    msg = f"Updated {symbol} price" if price_only else f"Bought {shares:g} {symbol} @ ${price:,.2f}"
                    st.toast(msg, icon=":material/check_circle:")
            else:
                if ret_amount <= 0:
                    st.error("Enter a contribution above $0.")
                else:
                    add_contribution(ret_account, ret_amount, ret_when)
                    st.toast(f"Added ${ret_amount:,.2f} to {ret_account}", icon=":material/check_circle:")

    with st.expander("Import transactions (CSV)", icon=":material/upload_file:"):
        upload = st.file_uploader(
            "CSV file", type="csv", key="csv_upload",
            help="Columns: Date, Amount (negative = expense), and optionally Merchant, Category, Account. "
            "Imported rows appear in charts and the transaction feed; they don't change account balances.",
        )
        if upload is not None and upload.file_id not in st.session_state.imported_files:
            added, err = import_csv(io.BytesIO(upload.getvalue()))
            if err:
                st.error(err)
            else:
                st.session_state.imported_files.add(upload.file_id)
                st.success(f"Imported {added} transactions.", icon=":material/check_circle:")
        st.download_button(
            "Download CSV template", TEMPLATE_CSV, file_name="transactions_template.csv", mime="text/csv",
            icon=":material/download:", type="tertiary",
        )

    if st.button("Edit balances", icon=":material/edit:", width="stretch"):
        edit_balances_dialog()
    if not has_wealth_data:
        st.button("Load sample data", icon=":material/science:", type="tertiary", on_click=load_sample_data,
                  help="Fills the app with realistic made-up numbers so you can look around. "
                  "Remove them later with Edit balances → Delete all wealth data.")
    st.caption(f"Saved on this computer in the **{DATA_DIR.name}/** folder.")


# ---------------------------------------------------------------------------------------------------------
# Derived numbers
# ---------------------------------------------------------------------------------------------------------
today = ts(date.today())
balances = current_balances(data)
# Save today's balances as one point in the net worth history (updated whenever they change today).
snapshot = pd.DataFrame([balances], index=pd.DatetimeIndex([today], name="Date"))[GROUPS]
saved = data["history"]
if today not in saved.index or not np.allclose(saved.loc[[today], GROUPS].to_numpy(float), snapshot.to_numpy()):
    rest = saved.drop(index=today, errors="ignore")
    data["history"] = (pd.concat([rest, snapshot]) if not rest.empty else snapshot).sort_index()
    save_data(data, "history")
history: pd.DataFrame = data["history"][GROUPS].astype(float)
history["Net worth"] = history.sum(axis=1)


def timeframe_start(tf: str) -> pd.Timestamp:
    offsets = {"1M": pd.DateOffset(months=1), "3M": pd.DateOffset(months=3), "6M": pd.DateOffset(months=6),
               "1Y": pd.DateOffset(years=1)}
    if tf == "YTD":
        return ts(date(date.today().year, 1, 1))
    if tf == "ALL":
        return history.index[0]
    return today - offsets[tf]


tf = timeframe or "6M"
tf_start = max(timeframe_start(tf), history.index[0])
hist_tf = history[history.index >= tf_start]

net_worth = float(history["Net worth"].iloc[-1])
nw_start = float(hist_tf["Net worth"].iloc[0])
nw_change = net_worth - nw_start
nw_pct = nw_change / nw_start if nw_start else 0.0

txns: pd.DataFrame = data["transactions"]
last30 = txns[txns["Date"] > today - pd.Timedelta(days=30)]
income_30 = float(last30.loc[last30["Amount"] > 0, "Amount"].sum())
spend_30 = float(-last30.loc[last30["Amount"] < 0, "Amount"].sum())
cash_flow = income_30 - spend_30
savings_rate = cash_flow / income_30 if income_30 else 0.0

holdings = data["holdings"].copy()
holdings["Market value"] = holdings["Shares"] * holdings["Price"]
holdings["Cost basis"] = holdings["Shares"] * holdings["Avg cost"]
holdings["Gain"] = holdings["Market value"] - holdings["Cost basis"]
holdings["Return"] = holdings["Gain"] / holdings["Cost basis"]
stock_value = float(holdings["Market value"].sum())
stock_return = float(holdings["Gain"].sum() / holdings["Cost basis"].sum()) if holdings["Cost basis"].sum() else 0.0

retire_value = balances["401(k) & IRA"]
retire_start = float(hist_tf["401(k) & IRA"].iloc[0])
contrib_log = data["contributions"]
ytd_contributions = (
    contrib_log[contrib_log["Date"].dt.year == today.year].groupby("Account")["Amount"].sum().to_dict()
)
k401_ytd = float(ytd_contributions.get("401(k)", 0.0))
k401_limit = CONTRIBUTION_LIMITS["401(k)"]
ira_ytd = float(ytd_contributions.get("Roth IRA", 0.0))


bills = load_bills()
this_month = today.to_period("M")
days_to_due = (bills["Due_Date"] - today).dt.days
bills["State"] = np.select(
    [bills["Status"] == "Paid", days_to_due < 0, days_to_due <= DUE_SOON_DAYS],
    ["Paid", "Overdue", "Due soon"],
    default="Upcoming",
)
overdue_bills = bills[bills["State"] == "Overdue"]
due_30 = bills[(bills["State"] != "Paid") & (days_to_due >= 0) & (days_to_due <= 30)]
month_bills = bills[bills["Due_Date"].dt.to_period("M") == this_month]
paid_month = month_bills[month_bills["Status"] == "Paid"]


def money(x: float, decimals: int = 0) -> str:
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.{decimals}f}"


def badge(change: float, text: str) -> str:
    kind, arrow = ("badge-up", "▲") if change > 0 else ("badge-down", "▼") if change < 0 else ("badge-flat", "■")
    return f'<span class="badge {kind}">{arrow} {text}</span>'


def kpi_card(title: str, value: str, badge_html: str, sub: str, accent: str, extra: str = "") -> str:
    return (
        f'<div class="kpi-card" style="--accent:{accent}">'
        f'<div class="kpi-title">{title}</div><div class="kpi-value">{value}</div>'
        f'{extra}<div class="kpi-row">{badge_html}<span class="kpi-sub">{sub}</span></div></div>'
    )


# ---------------------------------------------------------------------------------------------------------
# Header + KPI cards
# ---------------------------------------------------------------------------------------------------------
hour = pd.Timestamp.now().hour
greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
with st.container(horizontal=True, vertical_alignment="bottom"):
    st.title(f"{greeting}", anchor=False, width="content")
    st.space("stretch")
    st.caption(f"As of {today:%B %d, %Y} · Showing **{tf}**")

if not has_wealth_data:
    st.info(
        "Click **Edit balances** in the sidebar to enter your accounts, stocks and retirement funds, then add "
        "income and expenses as they happen (or import them from a CSV). Your net worth chart starts today and "
        "gains one point each day you open the app. Want to look around first? Click **Load sample data**.",
        title="Welcome! Your wealth tracker is empty", icon=":material/waving_hand:",
    )

if not overdue_bills.empty:
    names = ", ".join(overdue_bills.sort_values("Due_Date")["Item"].head(4)) + ("…" if len(overdue_bills) > 4 else "")
    st.warning(
        f"{names}. Mark them paid in **Bills, utilities & taxes** below.",
        title=f"{len(overdue_bills)} bill{'s' if len(overdue_bills) != 1 else ''} overdue · "
        f"{money(overdue_bills['Amount'].sum(), 2)}",
        icon=":material/warning:",
    )
elif not due_30[(due_30["Due_Date"] - today).dt.days <= DUE_SOON_DAYS].empty:
    soon = due_30[(due_30["Due_Date"] - today).dt.days <= DUE_SOON_DAYS]
    st.info(f"{', '.join(soon['Item'].head(4))} due within {DUE_SOON_DAYS} days.",
            title=f"{len(soon)} bills due soon · {money(soon['Amount'].sum(), 2)}", icon=":material/schedule:")

c1, c2, c3, c4 = st.columns(4, gap="small")
c1.markdown(
    kpi_card("Total net worth", money(net_worth), badge(nw_change, f"{nw_pct:+.1%}"),
             f"{'+' if nw_change >= 0 else ''}{money(nw_change)} in {tf}", INDIGO),
    unsafe_allow_html=True,
)
c2.markdown(
    kpi_card("Monthly cash flow", money(cash_flow), badge(cash_flow, f"{savings_rate:.0%} saved"),
             f"Last 30 days · in {money(income_30)} · out {money(spend_30)}", EMERALD if cash_flow >= 0 else ROSE),
    unsafe_allow_html=True,
)
c3.markdown(
    kpi_card("Stock portfolio", money(stock_value), badge(stock_return, f"{stock_return:+.1%}"),
             f"{money(stock_value - holdings['Cost basis'].sum())} total return", INDIGO),
    unsafe_allow_html=True,
)
progress = min(k401_ytd / k401_limit, 1.0) if k401_limit else 0.0
c4.markdown(
    kpi_card(
        "Retirement (401k / IRA)",
        money(retire_value),
        badge(retire_value - retire_start, f"{(retire_value / retire_start - 1) if retire_start else 0:+.1%} {tf}"),
        f"Roth IRA {money(ira_ytd)} / {money(CONTRIBUTION_LIMITS['Roth IRA'])}",
        SKY,
        extra=(
            f'<div class="kpi-sub">401(k) contributions {money(k401_ytd)} of {money(k401_limit)} '
            f"({progress:.0%})</div>"
            f'<div class="progress"><span style="width:{progress * 100:.1f}%"></span></div>'
        ),
    ),
    unsafe_allow_html=True,
)

st.space("small")


# ---------------------------------------------------------------------------------------------------------
# Chart helpers
# ---------------------------------------------------------------------------------------------------------
def style_fig(fig: go.Figure, legend: bool = False) -> go.Figure:
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#CBD5E1", size=12),
        margin=dict(l=4, r=4, t=8, b=4),
        hoverlabel=dict(bgcolor=SLATE_BG, bordercolor=BORDER, font=dict(color=TEXT, family="Inter, sans-serif")),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None,
                    font=dict(color=MUTED)),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=BORDER, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor="rgba(148,163,184,0.12)", zeroline=False, tickfont=dict(color=MUTED))
    return fig


PLOT_CONFIG = {"displayModeBar": False}


def panel_header(title: str, subtitle: str = "") -> None:
    st.markdown(f"**{title}**")
    if subtitle:
        st.caption(subtitle)


# ---------------------------------------------------------------------------------------------------------
# Row 1: net worth growth + asset allocation
# ---------------------------------------------------------------------------------------------------------
left, right = st.columns([2, 1], gap="small")

with left, st.container(border=True, key="panel_networth", height="stretch"):
    panel_header("Net worth growth", f"{money(nw_start)} → {money(net_worth)} · {nw_change:+,.0f} ({nw_pct:+.1%}) in {tf}")
    y = hist_tf["Net worth"]
    lo, hi = float(y.min()), float(y.max())
    pad = (hi - lo) * 0.15 or abs(hi) * 0.02 or 1_000.0
    floor = lo - pad
    change = y - nw_start
    custom = np.column_stack(
        [change, change / nw_start, hist_tf["Stocks/ETFs"], hist_tf["401(k) & IRA"], hist_tf["Cash"]]
    )
    fig = go.Figure()
    # Invisible baseline so the gradient fills only the visible band (not all the way down to $0).
    fig.add_trace(go.Scatter(x=hist_tf.index, y=np.full(len(y), floor), mode="lines", line=dict(width=0),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(
        go.Scatter(
            x=hist_tf.index, y=y, mode="lines", name="Net worth",
            line=dict(color=INDIGO, width=2.5, shape="spline", smoothing=0.6),
            fill="tonexty",
            fillgradient=dict(type="vertical",
                              colorscale=[[0, "rgba(99,102,241,0)"], [1, "rgba(99,102,241,0.45)"]]),
            customdata=custom,
            hovertemplate=(
                "<b>%{x|%b %d, %Y}</b><br>Net worth <b>$%{y:,.0f}</b><br>"
                "Change %{customdata[0]:+$,.0f} (%{customdata[1]:+.1%})<br>"
                "<span style='color:#94A3B8'>Stocks $%{customdata[2]:,.0f} · Retirement $%{customdata[3]:,.0f}"
                " · Cash $%{customdata[4]:,.0f}</span><extra></extra>"
            ),
        )
    )
    style_fig(fig)
    fig.update_yaxes(range=[floor, hi + pad * 0.4], tickprefix="$", tickformat="~s")
    st.plotly_chart(fig, height=330, config=PLOT_CONFIG, theme=None,
                    alt=f"Net worth {'grew' if nw_change >= 0 else 'fell'} {abs(nw_pct):.1%} over {tf} "
                    f"to {money(net_worth)}")

with right, st.container(border=True, key="panel_allocation", height="stretch"):
    assets = {k: v for k, v in balances.items() if k != "Liabilities"}
    total_assets = sum(assets.values())
    share_base = total_assets or 1.0  # avoids dividing by zero before any balances are entered
    panel_header("Asset allocation", f"Total assets {money(total_assets)} · liabilities {money(balances['Liabilities'])}")
    labels = [f"{k}  {v / share_base:.0%}" for k, v in assets.items()]
    fig = go.Figure(
        go.Pie(
            labels=labels, values=list(assets.values()), hole=0.65, sort=False, direction="clockwise",
            marker=dict(colors=[ALLOCATION_COLORS[k] for k in assets], line=dict(color=CARD_BG, width=3)),
            textinfo="none",
            customdata=list(assets.keys()),
            hovertemplate="<b>%{customdata}</b><br>$%{value:,.0f} · %{percent}<extra></extra>",
        )
    )
    style_fig(fig, legend=True)
    fig.update_layout(
        legend=dict(orientation="h", yanchor="top", y=-0.02, xanchor="center", x=0.5, font=dict(color=TEXT, size=12),
                    itemclick="toggleothers"),
        margin=dict(l=4, r=4, t=4, b=4),
        annotations=[dict(text=f"<span style='color:{MUTED};font-size:12px'>Total assets</span><br>"
                               f"<b style='font-size:22px;color:#F8FAFC'>${total_assets / 1000:,.0f}k</b>",
                          showarrow=False, x=0.5, y=0.5)],
    )
    top_asset = max(assets, key=lambda k: assets[k])
    st.plotly_chart(fig, height=330, config=PLOT_CONFIG, theme=None,
                    alt=f"{top_asset} is the largest share of assets at {assets[top_asset] / share_base:.0%}")


# ---------------------------------------------------------------------------------------------------------
# Row 2: income vs expenses + accounts & holdings
# ---------------------------------------------------------------------------------------------------------
st.space("xsmall")
left, right = st.columns(2, gap="small")

with left, st.container(border=True, key="panel_cashflow", height="stretch"):
    tx_tf = txns[txns["Date"] >= tf_start]
    monthly = (
        tx_tf.assign(Month=tx_tf["Date"].dt.to_period("M"))
        .groupby("Month")
        .agg(Income=("Amount", lambda s: s[s > 0].sum()), Expenses=("Amount", lambda s: -s[s < 0].sum()))
        .tail(12)
    )
    panel_header("Income vs. expenses", f"By month · {tf}" + (" (last 12 months shown)" if tf == "ALL" else ""))
    if monthly.empty:
        st.caption("No transactions in this timeframe.")
    else:
        months = [m.strftime("%b %y") for m in monthly.index]
        fig = go.Figure(
            [
                go.Bar(x=months, y=monthly["Income"], name="Income", marker_color=EMERALD,
                       hovertemplate="Income $%{y:,.0f}<extra></extra>"),
                go.Bar(x=months, y=monthly["Expenses"], name="Expenses", marker_color=ROSE,
                       hovertemplate="Expenses $%{y:,.0f}<extra></extra>"),
            ]
        )
        style_fig(fig, legend=True)
        fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.12, barcornerradius=6, hovermode="x unified")
        fig.update_yaxes(tickprefix="$", tickformat="~s")
        avg_net = float((monthly["Income"] - monthly["Expenses"]).mean())
        st.plotly_chart(fig, height=250, config=PLOT_CONFIG, theme=None,
                        alt=f"Monthly income vs expenses; average net {money(avg_net)} per month")

    spend = (-tx_tf.loc[tx_tf["Amount"] < 0].groupby("Category")["Amount"].sum()).sort_values(ascending=False)
    st.markdown("**Top spending categories**")
    if spend.empty:
        st.caption("No spending in this timeframe.")
    else:
        top = spend.head(6)[::-1]
        share = top / spend.sum()
        fig = go.Figure(
            go.Bar(
                x=top.values, y=top.index, orientation="h",
                marker=dict(color=ROSE, opacity=[0.45 + 0.55 * (i + 1) / len(top) for i in range(len(top))]),
                text=[f"{money(v)} · {s:.0%}" for v, s in zip(top.values, share.values)],
                textposition="outside", textfont=dict(color=TEXT, size=11), cliponaxis=False,
                hovertemplate="%{y}: $%{x:,.0f}<extra></extra>",
            )
        )
        style_fig(fig)
        fig.update_layout(barcornerradius=5, bargap=0.35, margin=dict(l=4, r=70, t=4, b=4))
        fig.update_xaxes(showticklabels=False, showgrid=False)
        fig.update_yaxes(showgrid=False, tickfont=dict(color=TEXT))
        st.plotly_chart(fig, height=210, config=PLOT_CONFIG, theme=None,
                        alt=f"{spend.index[0]} is the top spending category at {money(spend.iloc[0])}")

with right, st.container(border=True, key="panel_accounts", height="stretch"):
    panel_header("Accounts & holdings")
    tab_all, tab_stocks, tab_401k = st.tabs(
        [":material/account_balance: All accounts", ":material/show_chart: Stocks", ":material/savings: 401(k) & IRA"]
    )
    acc = data["accounts"]
    ret_by_acct = data["retirement"].groupby("Account", as_index=False)["Balance"].sum()
    all_accounts = pd.concat(
        [
            acc[acc["Type"] == "Cash"],
            pd.DataFrame([["Brokerage", "Investment", stock_value]], columns=acc.columns),
            ret_by_acct.assign(Type="Retirement")[acc.columns],
            acc[acc["Type"] != "Cash"],
        ],
        ignore_index=True,
    )
    all_accounts["Share"] = (all_accounts["Balance"].clip(lower=0) / share_base).astype(float)

    with tab_all:
        st.dataframe(
            all_accounts,
            hide_index=True, height=455,
            alt="All accounts with balances and share of total assets",
            column_config={
                "Account": st.column_config.TextColumn("Account", pinned=True),
                "Type": st.column_config.TextColumn("Type"),
                "Balance": st.column_config.NumberColumn("Balance", format="dollar"),
                "Share": st.column_config.ProgressColumn("Share of assets", format="percent", min_value=0, max_value=1),
            },
        )
    with tab_stocks:
        view = holdings.sort_values("Market value", ascending=False)
        view["Weight"] = view["Market value"] / stock_value
        st.dataframe(
            view[["Ticker", "Name", "Shares", "Avg cost", "Price", "Market value", "Gain", "Return", "Weight"]],
            hide_index=True, height=455,
            alt="Stock and ETF holdings with value, gain and portfolio weight",
            column_config={
                "Ticker": st.column_config.TextColumn("Ticker", pinned=True),
                "Shares": st.column_config.NumberColumn("Shares", format="%g"),
                "Avg cost": st.column_config.NumberColumn("Avg cost", format="dollar"),
                "Price": st.column_config.NumberColumn("Price", format="dollar"),
                "Market value": st.column_config.NumberColumn("Value", format="dollar"),
                "Gain": st.column_config.NumberColumn("Gain", format="dollar"),
                "Return": st.column_config.NumberColumn("Return", format="percent"),
                "Weight": st.column_config.ProgressColumn("Weight", format="percent", min_value=0, max_value=1),
            },
        )
    with tab_401k:
        ret = data["retirement"].copy()
        ret["Allocation"] = ret["Balance"] / retire_value
        st.dataframe(
            ret, hide_index=True, height=250,
            alt="Retirement funds with balances and allocation",
            column_config={
                "Balance": st.column_config.NumberColumn("Balance", format="dollar"),
                "Allocation": st.column_config.ProgressColumn("Allocation", format="percent", min_value=0,
                                                              max_value=1),
            },
        )
        st.markdown("**Contributions this year**")
        contrib = pd.DataFrame(
            [(a, float(ytd_contributions.get(a, 0.0)), lim) for a, lim in CONTRIBUTION_LIMITS.items()],
            columns=["Account", "Contributed", "Annual limit"],
        )
        contrib["Progress"] = (contrib["Contributed"] / contrib["Annual limit"]).clip(upper=1)
        st.dataframe(
            contrib, hide_index=True,
            alt="Year-to-date retirement contributions against annual limits",
            column_config={
                "Contributed": st.column_config.NumberColumn("Contributed", format="dollar"),
                "Annual limit": st.column_config.NumberColumn("Annual limit", format="dollar"),
                "Progress": st.column_config.ProgressColumn("Progress", format="percent", min_value=0, max_value=1),
            },
        )


# ---------------------------------------------------------------------------------------------------------
# Row 3: bills, utilities & taxes
# ---------------------------------------------------------------------------------------------------------
st.space("xsmall")
with st.container(border=True, key="panel_bills"):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("**Bills, utilities & taxes**")
        st.caption(f"Saved to {BILLS_FILE.name}")
        st.space("stretch")
        for m in (this_month, this_month + 1):
            missing = missing_recurring_bills(bills, m)
            if not missing.empty:
                st.button(
                    f"Add {len(missing)} recurring for {m:%b}", icon=":material/playlist_add:", key=f"add_rec_{m}",
                    on_click=add_recurring_bills, args=(m.strftime("%b %Y"),),
                    help=f"Creates {m:%B}'s bills for: " + ", ".join(missing["Item"]) +
                    ". Amounts are copied from the previous payment; edit them in Manage all bills.",
                )

    stats = [
        ("Overdue", money(overdue_bills["Amount"].sum(), 2), f"{len(overdue_bills)} bills", ROSE if len(overdue_bills) else MUTED),
        ("Due next 30 days", money(due_30["Amount"].sum(), 2), f"{len(due_30)} bills", AMBER),
        (f"Paid in {this_month:%B}", money(paid_month["Amount"].sum(), 2), f"{len(paid_month)} bills", EMERALD),
        (f"{this_month:%B} total", money(month_bills["Amount"].sum(), 2),
         f"{(paid_month['Amount'].sum() / month_bills['Amount'].sum()) if month_bills['Amount'].sum() else 0:.0%} paid", INDIGO),
    ]
    for col, (label, value, sub, accent) in zip(st.columns(4, gap="small"), stats):
        col.markdown(
            f'<div class="stat" style="--accent:{accent}"><div class="stat-label">{label}</div>'
            f'<div class="stat-value">{value}</div><div class="stat-sub">{sub}</div></div>',
            unsafe_allow_html=True,
        )

    left, right = st.columns([3, 2], gap="medium")
    with left:
        tab_up, tab_manage = st.tabs([":material/event_upcoming: Upcoming", ":material/edit_note: Manage all bills"])
        with tab_up:
            upcoming = bills[(bills["State"] != "Paid") & (bills["Due_Date"] <= today + pd.Timedelta(days=45))]
            upcoming = upcoming.sort_values("Due_Date")
            if upcoming.empty:
                st.success("All caught up: nothing unpaid in the next 45 days.", icon=":material/task_alt:")
            else:
                days_left = (upcoming["Due_Date"] - today).dt.days
                when = [
                    f"Overdue · {-d} day{'s' if d != -1 else ''}" if d < 0 else "Due today" if d == 0
                    else f"Due in {d} day{'s' if d != 1 else ''}"
                    for d in days_left
                ]
                st.session_state["_bill_rows"] = [
                    (i, dd.strftime("%Y-%m-%d")) for i, dd in zip(upcoming["Item"], upcoming["Due_Date"])
                ]
                table = pd.DataFrame(
                    {
                        "When": when,
                        "Bill": upcoming["Item"].to_numpy(),
                        "Company": upcoming["Company"].replace("", "—").to_numpy(),
                        "Category": upcoming["Category"].to_numpy(),
                        "Amount": upcoming["Amount"].to_numpy(),
                        "Due": upcoming["Due_Date"].to_numpy(),
                        "Actions": [[":material/check_circle: Mark paid", ":material/open_in_new: Open login"]]
                        * len(upcoming),
                    }
                )
                states = upcoming["State"].to_numpy()
                styled = table.style.apply(
                    lambda col: [
                        f"color: {ROSE if s == 'Overdue' else AMBER if s == 'Due soon' else MUTED}; font-weight: 600"
                        for s in states
                    ],
                    subset=["When"],
                )
                st.dataframe(
                    styled, hide_index=True, height=330,
                    alt="Unpaid bills due in the next 45 days, overdue first, with actions to mark paid or open "
                    "the company's login page",
                    column_config={
                        "When": st.column_config.TextColumn("When", pinned=True),
                        "Amount": st.column_config.NumberColumn("Amount", format="dollar"),
                        "Due": st.column_config.DateColumn("Due", format="MMM DD"),
                        "Actions": st.column_config.ButtonColumn(
                            "Actions", key="bill_action", on_click=on_bill_action, alignment="left",
                            help="Mark paid records the payment as an expense from Checking. Open login shows the "
                            "company's member login (and lets you set it).",
                        ),
                    },
                )
                if item_to_open := st.session_state.pop("_open_company", None):
                    company_dialog(item_to_open)

        with tab_manage:
            manage = bills[BILL_COLUMNS].sort_values("Due_Date", ascending=False).reset_index(drop=True)
            edited = st.data_editor(
                manage,
                key=f"bills_editor_{len(manage)}_{hash(tuple(manage['Due_Date'].astype(str)))}",
                num_rows="dynamic", hide_index=True, height=330,
                alt="Editable list of every bill payment",
                column_config={
                    "Item": st.column_config.TextColumn("Bill", required=True),
                    "Category": st.column_config.SelectboxColumn("Category", options=BILL_CATEGORIES, required=True),
                    "Company": st.column_config.TextColumn("Company"),
                    "Login_URL": None,  # set via Open login, kept in the CSV
                    "Amount": st.column_config.NumberColumn("Amount", min_value=0.0, format="dollar", required=True),
                    "Due_Date": st.column_config.DateColumn("Due date", format="MMM DD, YYYY", required=True),
                    "Frequency": st.column_config.SelectboxColumn("Repeats", options=BILL_FREQUENCIES, required=True),
                    "Status": st.column_config.SelectboxColumn("Status", options=["Paid", "Pending"], required=True),
                    "Notes": st.column_config.TextColumn("Notes"),
                },
            )
            with st.container(horizontal=True, vertical_alignment="center"):
                st.caption("Edit cells, add rows with +, or select rows to delete. Changing Status here does not "
                           "record an expense; use Mark paid for that.")
                if st.button("Save changes", type="primary", icon=":material/save:", key="save_bills"):
                    out = edited.copy()
                    out["Item"] = out["Item"].fillna("").astype(str).str.strip()
                    out = out[out["Item"] != ""]
                    for col in ["Company", "Login_URL", "Notes", "Frequency", "Category"]:
                        out[col] = out[col].fillna("").astype(str).str.strip()
                    out["Status"] = out["Status"].fillna("Pending")
                    out["Frequency"] = out["Frequency"].replace("", "One-time")
                    out["Login_URL"] = out["Login_URL"].map(normalize_url)
                    for col in ["Company", "Login_URL"]:  # new payments of a known bill inherit its company/login
                        known = out[out[col] != ""].drop_duplicates("Item", keep="last").set_index("Item")[col]
                        blank = (out[col] == "") & out["Item"].isin(known.index)
                        out.loc[blank, col] = out.loc[blank, "Item"].map(known)
                    save_bills(out)
                    st.toast(f"Saved {len(out)} bills", icon=":material/check_circle:")
                    st.rerun()

    with right:
        st.markdown("**Bills by month**")
        by_month = bills.dropna(subset=["Due_Date"]).assign(Month=lambda d: d["Due_Date"].dt.to_period("M"))
        by_month = by_month.groupby(["Month", "Category"], as_index=False)["Amount"].sum()
        if by_month.empty:
            st.caption("No bills yet.")
        else:
            month_order = list(pd.period_range(by_month["Month"].min(), by_month["Month"].max(), freq="M"))
            labels_order = [m.strftime("%b %y") for m in month_order]
            fig = go.Figure()
            for cat in [c for c in BILL_CATEGORIES if c in set(by_month["Category"])] + sorted(
                set(by_month["Category"]) - set(BILL_CATEGORIES)
            ):
                part = by_month[by_month["Category"] == cat]
                xs = [m.strftime("%b %y") for m in part["Month"]]
                fig.add_trace(go.Bar(
                    x=xs, y=part["Amount"], name=cat, marker_color=BILL_COLORS.get(cat, MUTED),
                    marker_opacity=[1.0 if m == this_month else 0.55 for m in part["Month"]],
                    hovertemplate=f"{cat}: $%{{y:,.0f}}<extra></extra>",
                ))
            style_fig(fig, legend=True)
            fig.update_layout(barmode="stack", bargap=0.35, barcornerradius=4, hovermode="x unified")
            fig.update_xaxes(categoryorder="array", categoryarray=labels_order)
            fig.update_yaxes(tickprefix="$", tickformat="~s")
            totals = bills.groupby(bills["Due_Date"].dt.to_period("M"))["Amount"].sum()
            peak = totals.idxmax()
            st.plotly_chart(fig, height=400, config=PLOT_CONFIG, theme=None,
                            alt=f"Bills by month and category; highest is {peak:%b %Y} at {money(totals.max())}")


# ---------------------------------------------------------------------------------------------------------
# Row 4: recent transactions feed
# ---------------------------------------------------------------------------------------------------------
st.space("xsmall")
with st.container(border=True, key="panel_transactions"):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("**Recent transactions**")
        st.space("stretch")
        search = st.text_input("Search transactions", type="search", icon=":material/search:",
                               placeholder="Search merchant…", label_visibility="collapsed", width=240)
        flow = st.segmented_control("Flow", ["All", "Income", "Expense"], default="All", required=True,
                                    label_visibility="collapsed")
        categories = st.multiselect("Categories", sorted(txns["Category"].unique()), placeholder="All categories",
                                    label_visibility="collapsed", width=260)

    feed = txns[txns["Date"] >= tf_start]
    if search:
        feed = feed[feed["Merchant"].str.contains(search, case=False, regex=False)]
    if flow != "All":
        feed = feed[feed["Type"] == flow]
    if categories:
        feed = feed[feed["Category"].isin(categories)]

    st.caption(
        f"{len(feed):,} transactions in {tf} · in {money(feed.loc[feed['Amount'] > 0, 'Amount'].sum())} · "
        f"out {money(-feed.loc[feed['Amount'] < 0, 'Amount'].sum())}"
    )
    styled = feed[["Date", "Merchant", "Category", "Account", "Amount"]].style.map(
        lambda v: f"color: {EMERALD if v > 0 else ROSE}; font-weight: 600", subset=["Amount"]
    )
    st.dataframe(
        styled,
        hide_index=True, height=380,
        alt=f"Transactions in the last {tf}, newest first",
        column_config={
            "Date": st.column_config.DateColumn("Date", format="MMM DD, YYYY"),
            "Merchant": st.column_config.TextColumn("Merchant / source"),
            "Amount": st.column_config.NumberColumn("Amount", format="dollar"),
        },
    )
