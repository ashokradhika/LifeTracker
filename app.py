"""Wealth tracker - a personal net worth, cash flow, portfolio and retirement dashboard.

This file builds the page, top to bottom in the order you see it: sidebar, KPI cards, then four rows of
panels. The other modules hold everything else:

    config.py       colors, categories, limits, file locations
    styles.py       CSS, KPI card HTML, chart styling
    storage.py      loading and saving the CSV files in data/
    sample_data.py  the "Load sample data" demo numbers
    actions.py      adding transactions, stocks, contributions; CSV import; Edit balances
    bills.py        bills, recurring bills, marking paid, company logins

Everything you enter is saved to CSV files in the data/ folder next to this script. The first run starts
with empty accounts: set your balances with "Edit balances" in the sidebar, add transactions, stock buys
and retirement contributions, or import transactions from a CSV. "Load sample data" fills the files with
realistic demo numbers if you just want to look around. Net worth history is built from a snapshot of
your balances saved each day you open the app.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import io
from datetime import date

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import (
    ALLOCATION_COLORS,
    AMBER,
    BILLS_FILE,
    BILL_CATEGORIES,
    BILL_COLORS,
    BILL_COLUMNS,
    BILL_FREQUENCIES,
    CARD_BG,
    CONTRIBUTION_LIMITS,
    DATA_DIR,
    DUE_SOON_DAYS,
    EMERALD,
    EXPENSE_CATEGORIES,
    GROUPS,
    INCOME_CATEGORIES,
    INDIGO,
    MUTED,
    ROSE,
    SKY,
    TEXT,
    TIMEFRAMES,
    ts,
)
from styles import PLOT_CONFIG, badge, inject_css, kpi_card, money, panel_header, style_fig
from storage import current_balances, load_data, save_data
from sample_data import load_sample_data
from actions import TEMPLATE_CSV, add_contribution, add_stock, add_transaction, edit_balances_dialog, import_csv
from bills import (
    add_recurring_bills,
    company_dialog,
    load_bills,
    missing_recurring_bills,
    normalize_url,
    on_bill_action,
    save_bills,
)

# ---------------------------------------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------------------------------------
st.set_page_config(page_title="Wealth tracker", page_icon=":material/account_balance_wallet:", layout="wide")
inject_css()


# ---------------------------------------------------------------------------------------------------------
# Load the saved data (read fresh on every rerun)
# ---------------------------------------------------------------------------------------------------------
data: dict = load_data()
st.session_state.setdefault("imported_files", set())
has_wealth_data = not (
    data["transactions"].empty and data["holdings"].empty and data["retirement"].empty
    and (data["accounts"]["Balance"] == 0).all()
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
                    add_transaction(data, when, who.strip(), category, account, signed)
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
                elif err := add_stock(data, symbol, shares, price, price_only):
                    st.error(err)
                else:
                    msg = f"Updated {symbol} price" if price_only else f"Bought {shares:g} {symbol} @ ${price:,.2f}"
                    st.toast(msg, icon=":material/check_circle:")
            else:
                if ret_amount <= 0:
                    st.error("Enter a contribution above $0.")
                else:
                    add_contribution(data, ret_account, ret_amount, ret_when)
                    st.toast(f"Added ${ret_amount:,.2f} to {ret_account}", icon=":material/check_circle:")

    with st.expander("Import transactions (CSV)", icon=":material/upload_file:"):
        upload = st.file_uploader(
            "CSV file", type="csv", key="csv_upload",
            help="Columns: Date, Amount (negative = expense), and optionally Merchant, Category, Account. "
            "Imported rows appear in charts and the transaction feed; they don't change account balances.",
        )
        if upload is not None and upload.file_id not in st.session_state.imported_files:
            added, err = import_csv(data, io.BytesIO(upload.getvalue()))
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
        edit_balances_dialog(data)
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
