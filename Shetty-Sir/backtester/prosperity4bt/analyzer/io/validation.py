import pandas as pd

PRICE_REQUIRED_COLUMNS = {
    "day",
    "timestamp",
    "product",
    "bid_price_1",
    "bid_volume_1",
    "ask_price_1",
    "ask_volume_1",
    "mid_price",
}

TRADE_REQUIRED_COLUMNS = {
    "timestamp",
    "buyer",
    "seller",
    "symbol",
    "price",
    "quantity",
}


def validate_prices_frame(df: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    missing = sorted(PRICE_REQUIRED_COLUMNS.difference(df.columns))
    if missing:
        errors.append(f"Prices file missing required columns: {', '.join(missing)}")
        return errors

    if df.empty:
        errors.append("Prices file is empty after parsing.")
        return errors

    _append_numeric_errors(errors, df, ["day", "timestamp", "mid_price"])
    _append_numeric_errors(errors, df, ["bid_price_1", "ask_price_1", "bid_volume_1", "ask_volume_1"])

    duplicated = df.duplicated(subset=["day", "timestamp", "product"]).sum()
    if duplicated:
        errors.append(f"Prices file has {duplicated} duplicate rows by (day, timestamp, product).")
    return errors


def validate_trades_frame(df: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    if df.empty:
        return errors

    missing = sorted(TRADE_REQUIRED_COLUMNS.difference(df.columns))
    if missing:
        errors.append(f"Trades file missing required columns: {', '.join(missing)}")
        return errors

    _append_numeric_errors(errors, df, ["timestamp", "price", "quantity"])
    duplicated = df.duplicated(subset=["timestamp", "symbol", "price", "quantity"]).sum()
    if duplicated:
        errors.append(f"Trades file has {duplicated} duplicate rows by (timestamp, symbol, price, quantity).")
    return errors


def _append_numeric_errors(errors: list[str], df: pd.DataFrame, columns: list[str]) -> None:
    for col in columns:
        if col not in df.columns:
            continue
        # We allow NaNs, but we check if the column was already numeric
        # or if it has strings that are not numeric.
        # If we can't coerce to numeric, it's an error.
        # But wait, pd.to_numeric with errors="coerce" turns anything non-numeric into NaN.
        # So we should check if there are values that are NOT NaN in the original
        # but ARE NaN in the coerced version.
        
        original_non_na = df[col].notna()
        coerced = pd.to_numeric(df[col], errors="coerce")
        coerced_is_na = coerced.isna()
        
        # If it was NOT NA before, but IS NA now, it means it was a non-numeric string.
        failed_to_coerce = original_non_na & coerced_is_na
        
        if failed_to_coerce.any():
            errors.append(f"Column '{col}' contains non-numeric values.")
