"""Settings shared by the whole app: colors, category lists, contribution limits and file locations."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pandas as pd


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
