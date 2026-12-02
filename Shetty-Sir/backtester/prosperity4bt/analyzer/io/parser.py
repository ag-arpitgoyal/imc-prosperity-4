import base64
import io
import re
from typing import Optional

import pandas as pd

from prosperity4bt.analyzer.io.types import ParsedDataset
from prosperity4bt.analyzer.io.validation import validate_prices_frame, validate_trades_frame


def parse_upload_contents(contents: list[str], filenames: list[str]) -> ParsedDataset:
    price_frames: list[pd.DataFrame] = []
    trade_frames: list[pd.DataFrame] = []
    errors: list[str] = []
    warnings: list[str] = []

    for content, filename in zip(contents, filenames):
        frame = _decode_csv(content)
        if frame is None:
            errors.append(f"Could not parse '{filename}' as CSV.")
            continue

        frame.columns = [str(col).strip() for col in frame.columns]
        file_type = _infer_file_type(filename, frame.columns.tolist())

        if file_type == "prices":
            frame = _inject_day_from_filename(frame, filename)
            price_frames.append(frame)
        elif file_type == "trades":
            frame = _inject_day_from_filename(frame, filename)
            trade_frames.append(frame)
        else:
            warnings.append(
                f"Skipped '{filename}'. Expected prices/trades schema or a filename containing 'prices'/'trades'."
            )

    prices = pd.concat(price_frames, ignore_index=True) if price_frames else pd.DataFrame()
    trades = pd.concat(trade_frames, ignore_index=True) if trade_frames else pd.DataFrame()

    if prices.empty:
        errors.append("No valid prices files were uploaded.")
    else:
        prices = _normalize_prices(prices)
        errors.extend(validate_prices_frame(prices))

    if not trades.empty:
        trades = _normalize_trades(trades)
    errors.extend(validate_trades_frame(trades))

    return ParsedDataset(prices=prices, trades=trades, errors=errors, warnings=warnings)


def restore_dataset_from_store(store: dict) -> ParsedDataset:
    prices = pd.read_json(io.StringIO(store["prices"]), orient="split")
    trades = pd.read_json(io.StringIO(store["trades"]), orient="split")
    return ParsedDataset(
        prices=prices,
        trades=trades,
        errors=store.get("errors", []),
        warnings=store.get("warnings", []),
    )


def _decode_csv(contents: str) -> Optional[pd.DataFrame]:
    try:
        if "base64," in contents:
            _, content_string = contents.split("base64,", 1)
            decoded = base64.b64decode(content_string).decode("utf-8")
        else:
            decoded = contents
        
        # Try semicolon first
        df = pd.read_csv(io.StringIO(decoded), sep=";")
        if len(df.columns) <= 1:
            # Try comma if semicolon failed to split
            df = pd.read_csv(io.StringIO(decoded), sep=",")
        return df
    except Exception:
        return None


def _infer_file_type(filename: str, columns: list[str]) -> str:
    lower_name = filename.lower()
    if "prices" in lower_name:
        return "prices"
    if "trades" in lower_name:
        return "trades"

    column_set = set(columns)
    if {"product", "mid_price"}.issubset(column_set):
        return "prices"
    if {"symbol", "price", "quantity"}.issubset(column_set):
        return "trades"
    return "unknown"


def _normalize_prices(prices: pd.DataFrame) -> pd.DataFrame:
    out = prices.copy()
    for col in [
        "day",
        "timestamp",
        "bid_price_1",
        "bid_volume_1",
        "bid_price_2",
        "bid_volume_2",
        "bid_price_3",
        "bid_volume_3",
        "ask_price_1",
        "ask_volume_1",
        "ask_price_2",
        "ask_volume_2",
        "ask_price_3",
        "ask_volume_3",
    ]:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")

    if "mid_price" in out.columns:
        out["mid_price"] = pd.to_numeric(out["mid_price"], errors="coerce")
    if "profit_and_loss" in out.columns:
        out["profit_and_loss"] = pd.to_numeric(out["profit_and_loss"], errors="coerce")

    out["product"] = out["product"].astype(str)
    out = out.sort_values(["day", "product", "timestamp"]).reset_index(drop=True)
    return out


def _normalize_trades(trades: pd.DataFrame) -> pd.DataFrame:
    out = trades.copy()
    if "day" not in out.columns:
        out["day"] = 0

    out["timestamp"] = pd.to_numeric(out["timestamp"], errors="coerce")
    out["price"] = pd.to_numeric(out["price"], errors="coerce")
    out["quantity"] = pd.to_numeric(out["quantity"], errors="coerce")
    out["symbol"] = out["symbol"].astype(str)
    out = out.sort_values(["day", "symbol", "timestamp"]).reset_index(drop=True)
    return out


def _inject_day_from_filename(frame: pd.DataFrame, filename: str) -> pd.DataFrame:
    if "day" in frame.columns:
        return frame
    match = re.search(r"day_(-?\d+)", filename.lower())
    if not match:
        return frame
    out = frame.copy()
    out["day"] = int(match.group(1))
    return out
