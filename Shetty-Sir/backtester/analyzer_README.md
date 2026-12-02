# Prosperity Quant Analyzer

This dashboard is a research cockpit for multi-day Prosperity `prices` and `trades` CSV files.

## Run

```bash
cd backtester
pip install -e .
prosperity4-analyzer
```

Default URL: `http://127.0.0.1:8060`

You can override host/port:

```bash
PROSPERITY_ANALYZER_HOST=0.0.0.0 PROSPERITY_ANALYZER_PORT=8090 prosperity4-analyzer
```

## Upload Contract

- Upload one or more `prices_*.csv` files with `;` separators and at least:
  - `day,timestamp,product,bid_price_1,bid_volume_1,ask_price_1,ask_volume_1,mid_price`
- Upload optional `trades_*.csv` files with at least:
  - `timestamp,buyer,seller,symbol,price,quantity`
  - If `day` is not provided, it is inferred from filename pattern `day_<N>`.

## Pages

- Data Intake
- Microstructure
- Signal Lab
- Opportunity Scanner
- Execution Diagnostics
- Feature Factory (CSV download)
