# Prosperity 4 Trading Environment

This workspace is designed for modular development of trading algorithms for the IMC Prosperity 4 competition.

## Project Structure

- `active/`: **Active Development.** Put your unbundled trader files (using imports) here.
- `bundled/`: **Submission Ready.** Contains single-file traders ready to upload to IMC.
- `strategies/`: **Modular Logic.** Individual strategy components (Market Making, OBI, etc.).
- `analysis/`: **Research Tools.** Streamlit dashboard and data visualization.
- `scripts/`: **Automation.** Tools for bundling, versioning, and initializing code.
- `data/`: **Market Data.** Historical CSVs from previous rounds.

---

## Workflow Commands

Run all commands from the **root** of the repository.

### 1. Initialize a New Trader
Create a fresh boilerplate trader with all current strategies imported and limits predefined.
```bash
python scripts/init_trader.py active/my_new_trader.py
```
*If no path is provided, it defaults to `active/unbundled_trader.py`.*

### 2. Bundle for Submission
Convert your modular code in `active/` into a single file for the IMC platform.
```bash
python scripts/bundle.py active/my_new_trader.py
```
*This will create `bundled/bundled_my_new_trader.py`.*

### 3. Versioning & Snapshots
Keep track of your changes without polluting Git history.

**Save a snapshot of the `active/` folder (Default):**
```bash
python scripts/version.py save "Tuned some parameters"
```

**Save a specific bundled file (e.g., before submitting):**
```bash
python scripts/version.py save "Submission for Round 2" --file bundled/bundled_trader.py
```

**Save a full snapshot (includes `strategies/` folder):**
```bash
python scripts/version.py save "Major refactor" --full
```

**List available versions:**
```bash
python scripts/version.py list
```

**Restore a version:**
```bash
python scripts/version.py restore <version_folder_name>
```

### 4. Running the Dashboard
Visualize market data, backtest logs, and replay pricing strategies.
```bash
streamlit run analysis/dashboard.py
```

---

## Technical Notes

- **Position Limits**: Managed centrally in `active/*.py` (inside `Trader.__init__`).
- **Data Separator**: All CSVs use `;` (semicolon) as the separator.
- **Hot Reloading**: The dashboard automatically reloads `strategies/market_making.py` whenever you change it.
- **Formatting**: Scripts will automatically try to use `ruff` or `black` to format generated files if they are installed.
