"""What happens when you add something: transactions, stock buys, contributions, CSV import, and the Edit balances window."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import streamlit as st

from config import ACCOUNT_TYPES, CONTRIBUTION_LIMITS, TXN_COLUMNS, ts
from storage import TABLES, empty_data, save_data


def add_transaction(data: dict, when: date, merchant: str, category: str, account: str, amount: float) -> None:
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


def add_stock(data: dict, ticker: str, shares: float, price: float, price_only: bool) -> str | None:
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


def add_contribution(data: dict, account: str, amount: float, when: date) -> None:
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


def import_csv(data: dict, upload) -> tuple[int, str | None]:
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
def edit_balances_dialog(data: dict) -> None:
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


TEMPLATE_CSV = (
    "Date,Merchant,Category,Account,Amount\n"
    "2026-12-01,Acme Corp payroll,Salary,Checking,4350.00\n"
    "2026-12-03,Whole Foods Market,Groceries,Credit card,-128.45\n"
    "2026-12-05,Netflix,Subscriptions,Credit card,-15.49\n"
)
