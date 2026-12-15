# Nexus · Portfolio Dashboard

Personal stock-portfolio dashboard on GitHub Pages: **https://ngangom01.github.io/portfolio-dashboard/**
Built to merge later with the [Aurum gold dashboard](https://github.com/ngangom01/gold-dashboard) (same theme variables; includes an "Aurum" theme).

**Pages:** Overview (value, P/L, returns 1D–5Y vs benchmark, movers, contribution, watchlist, accounts) · Holdings (group by account, broker, owner, security across accounts, type, sector, region, currency or signal; filters; sorting) · Signals (heatmap, momentum leaders/laggards, strong/weak week, momentum map, unusual moves) · Risk (volatility, Sharpe, Sortino, beta, drawdown, VaR, tracking error, risk contribution, correlation) · Allocation.

## Accounts
Airbus ESOP (Commerzbank) · Trade Republic · TR Kinderdepot · Scalable Capital · Degiro · Zerodha (INR). A security held in several accounts (e.g. CSSPX.MI, NVDA, Freshworks) is one row per account; group by "Security (all accounts)" to see the total.

## How it works
- `scripts/update.py` runs in GitHub Actions about every 15 minutes. It pulls 5 years of daily prices, 5 days of 15-minute prices and EUR exchange rates from Yahoo Finance and writes `data/prices.json` into the deployed site. Nothing is committed, so the repo doesn't grow.
- Symbols priced: `data/universe.json` (symbols only) plus, once the `DATA_REPO`/`DATA_TOKEN` secrets are set, every symbol in the private holdings file.
- **Amounts are never in this public repo.** They live in the private repo `portfolio-data` (`holdings.json`), read and saved by the page with a fine-grained key that is stored only in your browser.
- Holdings without an entered quantity are estimated from their 27 May 2026 snapshot value (shown with ≈) until you enter the real quantity.

## Adding a holding
Tap **+** (top right) or ⚙ → "+ Add holding": Yahoo symbol, account (or a new account), type, sector, region, quantity, average buy price and currency, cost €, buy date, realised P/L, notes, and a "checked against broker" tick. ✎ in the ⚙ table opens the same form for any existing row.

## Setup
1. Settings → Pages → Build and deployment → Source: **GitHub Actions**. (Actions → "Update prices & deploy" → Run workflow, if it hasn't run.)
2. Create a fine-grained token (GitHub → Settings → Developer settings → Fine-grained tokens): repository access **portfolio-data only**, permission **Contents: Read and write**.
3. Open the site → ⚙ → Private sync → paste the token → Connect & load. Do this once per device (iPhone, Mac…).
4. Optional, so new symbols get prices automatically: this repo → Settings → Secrets and variables → Actions → add `DATA_REPO` = `ngangom01/portfolio-data` and `DATA_TOKEN` = a token with **Contents: Read** on portfolio-data.

GitHub pauses scheduled workflows after 60 days without repo activity; re-enable it in the Actions tab if that happens.
