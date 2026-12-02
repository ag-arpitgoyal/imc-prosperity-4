# Prosperity 4 Workspace Specification

This document defines the project structure and workflow for the IMC Prosperity 4 competition. The goal is to maintain a modular codebase that supports rapid iteration across multiple rounds.

## 1. Directory Structure

```text
Prosperity 4/
├── data/                   # Raw historical data from IMC
│   ├── round_0/            # Tutorial / Practice data
│   ├── round_1/
│   └── ...
├── strategies/             # Modular strategy components
│   ├── base_strategy.py    # Common logic/interfaces
│   ├── market_making/      # Round-specific or asset-specific logic
│   └── arbitrage/
├── backtester/             # Local simulation environment
│   ├── engine.py           # Order matching and state simulation
│   └── results/            # Backtest PnL logs and charts
├── submissions/            # Archive of submitted files
│   ├── round_1_v1.py       # Snapshots of what was uploaded
│   └── round_1_final.py
├── analysis/               # Data exploration and research
│   └── notebooks/          # Jupyter Notebooks for EDA
├── scripts/                # Utility scripts (bundling, automation)
├── trader.py               # ACTIVE submission file (uploaded to IMC)
├── datamodel.py            # IMC provided data structures
├── requirements.txt        # Local python dependencies
└── spec.md                 # This file
```

## 2. Core Components

### Data Management (`/data`)
Store all CSVs provided by IMC here. Organize by round to avoid confusion.
- `prices_round_X_day_Y.csv`: Market depth and mid-prices.
- `trades_round_X_day_Y.csv`: External market trades (signals).

### Strategy Logic (`/strategies`)
Instead of writing everything in one giant `trader.py`, break logic into modules (e.g., a class for each product). Use a script to bundle these into the final `trader.py` if needed, or keep `trader.py` as a clean wrapper that imports from `strategies/` (if the platform allows multi-file, though usually, it requires a single file).

### Backtester (`/backtester`)
A critical component to validate logic before wasting submission slots.
- Should simulate the `TradingState` for each timestamp.
- Should track PnL, position limits, and execution quality.

### Submissions (`/submissions`)
Always save a copy of your submitted `trader.py` with a version number. The IMC platform doesn't always make it easy to revert to previous versions.

## 3. Standard Workflow

1.  **Research**: Use `analysis/notebooks/` to identify patterns (correlations, mean reversion, seasonality) in the latest `data/`.
2.  **Develop**: Implement or update logic in `strategies/`.
3.  **Backtest**: Run the local backtester against historical data. Check `backtester/results/` for performance metrics.
4.  **Bundle**: If using modular code, run a script to generate the final `trader.py`.
5.  **Submit**: Upload `trader.py` to the IMC portal and save a copy in `submissions/`.

## 4. Dependencies
Commonly used libraries for this competition:
- `pandas`, `numpy`: For data analysis.
- `matplotlib`, `plotly`: For visualization.
- `scipy`: For statistical modeling.
