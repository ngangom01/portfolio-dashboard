# Portfolio Dashboard

A personal stock-portfolio dashboard that runs on GitHub Pages.

**Pages:** Overview (value, profit/loss, returns from 1 day to 5 years against a benchmark index, movers, contribution, alerts, accounts) · Holdings (group and filter by account, broker, owner, security, type, sector, region, currency or signal) · Signals (heatmap, momentum leaders and laggards, strong and weak moves, momentum map, unusual moves, watchlist) · Risk (volatility, Sharpe, Sortino, beta, drawdown, value at risk, tracking error, risk contribution, correlation) · Allocation.

## How it works
- `scripts/update.py` runs in GitHub Actions about every 15 minutes. It collects daily and intraday prices and exchange rates from Yahoo Finance and writes `data/prices.json` into the deployed site. Nothing is committed, so the repository does not grow.
- Holdings are **not** stored in this public repository. They live in a separate private repository and are read and saved by the page with a fine-grained access token that is kept only in the browser.
- Symbols to price come from `data/universe.json` and, if the secrets below are set, from the private holdings file.
- Holdings bought in a foreign currency keep their cost in that currency, so the dashboard can separate the stock's own return from the currency effect.

## Adding a holding
Use **+** (top right) or ⚙ → "+ Add holding": Yahoo symbol, account, type, sector, region, quantity, average buy price and currency, total cost, buy date, realised profit/loss and notes. Tick "Track only" to add a ticker to the watchlist without holding it. ✎ in the ⚙ list edits any existing entry.

## Setup
1. Settings → Pages → Build and deployment → Source: **GitHub Actions**, then run the "Update prices & deploy" workflow once.
2. Create a private repository with a `holdings.json` file.
3. Create a fine-grained token with access to that private repository only, permission **Contents: Read and write**.
4. On the site: ⚙ → Private sync → enter the owner, repository and token → Connect & load. Repeat once per device.
5. Optional: add the Actions secrets `DATA_REPO` (owner/repository of the private repo) and `DATA_TOKEN` (token with **Contents: Read**), so new symbols are priced automatically.

GitHub pauses scheduled workflows after 60 days without repository activity; re-enable the workflow in the Actions tab if that happens.

Prices can be delayed. Signals are rule-based screens for monitoring, not investment advice.
