# Wealth tracker

A personal finance dashboard built with [Streamlit](https://streamlit.io). It tracks net worth, cash flow, a stock portfolio, 401(k)/IRA retirement savings, and recurring bills, utilities, insurance and taxes. Everything you enter is saved to CSV files on your own computer.

## About this project

This app is my project submission for an Agentic AI course. I built it by vibe coding with an AI coding agent (Claude Code in VS Code): I described what I wanted in plain English, and the agent wrote, ran and tested the code.

**[Project documentation](https://docs.google.com/document/d/1JEZc_D8laFmiVhy3muSgRXaOAv4jfAa_igidlkrj-I0/edit?usp=sharing)** covers the project overview, datasets, the prompts I used, the iterations I tried, and what I learned.

To see the app quickly, run it (see [Getting started](#getting-started)) and click **Load sample data** in the sidebar.

## Features

- **Net worth.** Your total net worth, how much it changed over the chosen timeframe (1M, 3M, 6M, YTD, 1Y, ALL), and a growth chart.
- **Asset allocation.** How your money splits across cash, stocks/ETFs, retirement accounts and other assets such as a car or crypto.
- **Cash flow.** Income and expenses for the last 30 days, your savings rate, monthly income-vs-expense bars and your top spending categories.
- **Stock portfolio.** Holdings with market value, gain, return and portfolio weight.
- **Retirement.** 401(k) and Roth IRA funds, plus this year's contributions against the annual limits.
- **Bills, utilities and taxes.** Upcoming and overdue bills with alerts. You can mark bills paid, add a month's recurring bills in one click, edit every bill in a table, and keep each company's member login link one click away.
- **Transactions.** A searchable feed you can filter by income/expense and category. You can add entries one at a time or import them from a CSV.

## Getting started

You need Python 3.10 or newer. The app was developed on Python 3.13.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app
streamlit run app.py
```

The app opens at http://localhost:8501.

## Using it

On the first run the tracker is empty, apart from a Checking, a Savings and a Credit card account, all at $0.

1. Click **Edit balances** in the sidebar and enter your accounts, stocks and retirement funds. Account types:
   - **Cash:** bank accounts.
   - **Other asset:** car, home, crypto and so on.
   - **Liability:** credit cards and loans. These are saved as negative amounts.
2. Use **Add transaction / asset** in the sidebar to record:
   - income and expenses (these update the account's balance)
   - bills
   - stock purchases or price updates
   - 401(k)/IRA contributions
3. Use **Import transactions (CSV)** to bring in a bank export. The file needs at least a `Date` and an `Amount` column; expenses are negative amounts. `Merchant`, `Category` and `Account` columns are optional. **Download CSV template** gives you the format.

**Load sample data**, shown while the tracker is empty, fills the app with realistic made-up numbers so you can look around first. To remove them, use **Edit balances → Delete all wealth data**. This keeps your bills.

## Where your data lives

The app saves everything to the `data/` folder next to `app.py`. It creates the folder on the first run.

| File | Contents |
|---|---|
| `accounts.csv` | Cash accounts, other assets and liabilities with their balances |
| `holdings.csv` | Stocks and ETFs: ticker, shares, average cost, current price |
| `retirement.csv` | 401(k) and IRA funds with balances |
| `contributions.csv` | Each retirement contribution, used for the year-to-date limits |
| `transactions.csv` | Income and expenses |
| `history.csv` | One snapshot of your balances per day you open the app; this drives the net worth chart |
| `bills.csv` | One row per bill payment (recurring bills get a row each time they come due) |

`data/` is listed in `.gitignore`, so your financial data never gets committed. To back it up, copy the folder.

## How the code is organized

Run `app.py`; it imports the other modules. Each file has one job:

| File | What it holds |
|---|---|
| `app.py` | The page itself, top to bottom in the order you see it: sidebar, KPI cards, then four rows of panels |
| `config.py` | Colors, category lists, contribution limits and file locations |
| `styles.py` | The custom CSS, the HTML for the KPI cards, and the shared chart styling |
| `storage.py` | Loading and saving the CSV files in `data/` |
| `sample_data.py` | The made-up numbers behind **Load sample data** |
| `actions.py` | Adding transactions, stock buys and contributions; CSV import; the **Edit balances** window |
| `bills.py` | Bills: loading and saving, recurring bills, marking paid, company logins |
| `.streamlit/config.toml` | Streamlit's theme: dark background, accent color, font |

Streamlit reruns `app.py` from top to bottom on every click, so reading it in order follows the page as it is drawn.

## Good to know

- **Prices are manual.** Stock prices change only when you enter a new price under **Add transaction / asset → Stock**, or in **Edit balances**.
- **The net worth chart grows over time.** It gains one point each day you open the app, so it starts out flat.
- **Contribution limits** are set in `CONTRIBUTION_LIMITS` in `config.py`: 2026 limits, under age 50. Change them there if yours differ.
- **Re-importing a CSV adds it again.** The same CSV is imported only once per browser session; importing it again after a restart adds its transactions a second time.
- **Theme.** The dark theme and fonts are set in `.streamlit/config.toml`.
