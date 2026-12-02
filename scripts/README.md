# Prosperity Scripts

This folder contains utility scripts to help manage your codebase and bundle submissions for the IMC Prosperity 4 competition.

Because of the `.envrc` setup, these scripts are automatically added to your `$PATH`. You can run them from anywhere in the project simply by calling their name (e.g., `bundle.py`).

## 1. The Submission Bundler (`bundle.py`)

Since the Prosperity platform requires a single file upload, but keeping all your code in one file is a nightmare, you can use this script to organize your codebase into modules (like `strategies/`).

This script acts like a C/C++ preprocessor. It recursively crawls your `trader.py` file, finds all your local imports (e.g., `from strategies.basic import BasicBoundsStrategy`), copies the actual code from those files, and bundles it all into a single, perfectly ordered file. It also extracts and deduplicates all external imports (like `math` or `datamodel`) and places them at the top.

**Usage:**
```bash
bundle.py <entrypoint> [output_file]

# Example 1: Generates bundled_sample_trader.py automatically
bundle.py sample_trader.py

# Example 2: Specify a custom output name
bundle.py sample_trader.py submission.py
```

## 2. The Local Version Manager (`version.py`)

When tuning strategy parameters or experimenting, you often don't want to create 50 messy Git commits just to find out your old settings were better. 
This script gives you a lightweight, local "snapshot" system to backup your `trader.py` and `strategies/` directory without polluting your Git history.

It also works in tandem with the bundler! Every time `bundle.py` creates a submission file, it invisibly stamps the MD5 hash of every local file into the bundle. `version.py` can read those hashes to tell you exactly which files you've modified since you generated that submission!

**Check if your workspace matches a submission:**
```bash
version.py check <submission_file>

# Example:
version.py check bundled_submission.py
```
*(Outputs a table showing which files are UP TO DATE or MODIFIED since the bundle was created).*

**Save a snapshot of your current workspace:**
```bash
version.py save "<message>"

# Example:
version.py save "testing_narrow_offsets"
```

**List all your saved snapshots:**
```bash
version.py list
```

**Restore a previous snapshot:**
```bash
version.py restore <snapshot_folder_name>

# Example:
version.py restore 20260418_143022_testing_narrow_offsets
```
*(Note: It automatically creates a safety backup of your current workspace before restoring an old one!)*

## 3. The Backtester Wrapper (`backtest.py`)

This script acts as a seamless bridge between your modular workspace and the `rust_backtester`. It automatically runs the `bundle.py` script on your chosen trader file, creates a temporary bundled submission, and instantly feeds it into the `rust_backtester`.

It is hardcoded to automatically append `--artifact-mode none` to keep your logs clean.

**Usage:**
```bash
backtest.py <trader_file.py> [additional rust_backtester args...]

# Example 1: Run your main trader
backtest.py trader_samrudh.py

# Example 2: Pass extra flags directly to the rust_backtester
backtest.py sample_trader.py --dataset ROUND_1
```

## 4. The LSP Helper (`init_trader.py`)

If you use Neovim or VSCode, importing strategies using wildcard syntax (e.g., `from strategies.basic import *`) causes your LSP to throw constant "unused import" warnings and lose auto-completion capabilities. 

This script scans your `strategies/` folder, extracts every single class name dynamically, and generates a fresh, clean `unbundled_trader.py` boilerplate file with strict, explicit imports for everything.

**Usage:**
```bash
init_trader.py [output_filename.py]

# Example 1: Generates "unbundled_trader.py" by default
init_trader.py

# Example 2: Generates a specific filename
init_trader.py my_awesome_trader.py
```
