"""Loading and saving the wealth data: one CSV file per table in the data/ folder."""

from __future__ import annotations

import numpy as np
import pandas as pd

from config import DATA_DIR, GROUPS, TXN_COLUMNS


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
