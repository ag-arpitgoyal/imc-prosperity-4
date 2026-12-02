# Prosperity 4 Workspace

This project is a dedicated environment for developing and testing trading algorithms for the IMC Prosperity 4 competition. It features a modular strategy architecture, a high-performance Rust-based backtester, and integrated data analysis tools.

## Project Overview

- **Core Technology:** Python (Trading Logic) & Rust (Backtester).
- **Architecture:** Modular strategy components that are bundled into a single `trader.py` for competition submission.
- **Key Components:**
    - `trader.py`: The main entry point and active submission file for the IMC platform.
    - `datamodel.py`: Definitions for competition data structures (`TradingState`, `Order`, `Trade`, etc.).
    - `strategies/`: Modular trading logic (e.g., Market Making, Mean Reversion).
    - `prosperity_rust_backtester/`: A self-contained, high-performance simulation environment.
    - `analysis/`: Scripts and notebooks for market data exploration and PnL visualization.
    - `data/`: Historical price and trade data organized by competition rounds.

## Building and Running

### Trading Algorithm
The algorithm logic resides in `trader.py` and the `strategies/` directory. 
- **Active Submission:** `trader.py` is the file to be uploaded to the IMC portal.
- **Dependencies:** Managed via `requirements.txt` or `uv.lock` for local development.

### Backtesting
The project uses a Rust-based backtester located in `prosperity_rust_backtester/`.

- **Run Tutorial Backtest:**
  ```bash
  cd prosperity_rust_backtester
  make tutorial
  ```
- **Run Custom Backtest:**
  ```bash
  cd prosperity_rust_backtester
  rust_backtester --trader ../trader.py --dataset tutorial
  ```
- **Clean Build (macOS/Linux):**
  ```bash
  cd prosperity_rust_backtester
  make build-release
  ```

### Analysis & Visualization
- **Visualize Data:** Run `analysis/visualize_data.py` to generate price charts from CSV data in `data/`.
- **Notebooks:** Use `analysis/notebooks/` for interactive research.

## Development Conventions

1. **Strategy Development:** Implement specific product logic in `strategies/`. Use the `Strategy` base class or specialized subclasses like `MarketMakingStrategy` found in `trader.py`.
2. **Data Model Integrity:** Do not modify `datamodel.py` as it reflects the IMC platform's internal structures.
3. **Logging:** Use the `Logger` class in `trader.py` for debugging. The logs are formatted as JSON to be compatible with the backtester and visualizers.
4. **Submissions:** Always save a versioned copy of a successful `trader.py` in the `submissions/` directory before starting a new iteration.
5. **Position Limits:** Rigorously adhere to the `limit` parameters defined for each asset (e.g., EMERALDS: 80) to avoid penalties.

## Directory Structure Highlights
- `/data`: Raw CSVs from IMC.
- `/backtests`: Results and logs from local simulation runs.
- `/prosperity_rust_backtester/datasets`: Data specifically formatted for the Rust engine.
- `/strategies`: Components like `ResinStrategy` (Emeralds) and `KelpStrategy` (Sea Shells).
