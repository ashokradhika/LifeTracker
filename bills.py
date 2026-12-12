"""Bills, utilities and taxes: one row per payment in data/bills.csv, recurring bills, marking bills paid, and the company login window."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from config import BILLS_FILE, BILL_COLUMNS, FREQ_STEP, ts
from storage import load_data
from actions import add_transaction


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
    add_transaction(load_data(), date.today(), row["Company"] or row["Item"], row["Category"], "Checking", -float(row["Amount"]))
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
