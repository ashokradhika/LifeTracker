"""Realistic made-up data for the "Load sample data" button: stocks, funds, transactions, history."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from config import ts
from storage import TABLES, current_balances, save_data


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


def load_sample_data() -> None:
    save_data(make_mock_data())
