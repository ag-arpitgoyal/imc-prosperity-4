import base64
import io
import json
from dataclasses import dataclass, field

import pandas as pd


@dataclass
class BacktestLog:
    activities: pd.DataFrame
    trades: pd.DataFrame
    products: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def is_valid(self) -> bool:
        return len(self.errors) == 0 and not self.activities.empty


def parse_backtest_log(contents: str, filename: str) -> BacktestLog:
    try:
        if "base64," in contents:
            _, content_string = contents.split("base64,", 1)
            decoded = base64.b64decode(content_string).decode("utf-8")
        else:
            decoded = contents
        data = json.loads(decoded)
    except Exception as e:
        return BacktestLog(pd.DataFrame(), pd.DataFrame(), errors=[f"Failed to parse '{filename}': {e}"])

    activities_raw = data.get("activitiesLog") or data.get("activities", "")
    activities = _parse_activities(activities_raw)
    
    trades_raw = data.get("tradeHistory") or data.get("trades") or []
    trades = _parse_trade_history(trades_raw)
    
    products = sorted(activities["product"].dropna().unique().tolist()) if not activities.empty else []

    errors = []
    if activities.empty:
        errors.append("No activity log rows found in backtest file.")

    return BacktestLog(activities=activities, trades=trades, products=products, errors=errors)


def _parse_activities(raw: str) -> pd.DataFrame:
    if not raw or not raw.strip():
        return pd.DataFrame()

    try:
        # Use StringIO and read_csv for robust parsing
        df = pd.read_csv(io.StringIO(raw.strip()), sep=";")
        
        # Convert all columns to numeric except product
        for col in df.columns:
            if col != "product":
                df[col] = pd.to_numeric(df[col], errors="coerce")
        
        if not df.empty and "product" in df.columns and "timestamp" in df.columns:
            df = df.sort_values(["product", "timestamp"]).reset_index(drop=True)
            
        return df
    except Exception:
        # Fallback to manual parsing if read_csv fails for some reason
        lines = raw.strip().split("\n")
        if len(lines) < 2:
            return pd.DataFrame()

        header = [h.strip() for h in lines[0].split(";")]
        n_cols = len(header)
        rows = []
        for line in lines[1:]:
            if not line.strip():
                continue
            parts = [p.strip() for p in line.split(";")]
            if len(parts) == n_cols:
                rows.append(parts)
            elif len(parts) > n_cols:
                rows.append(parts[:n_cols])
            else:
                rows.append(parts + [""] * (n_cols - len(parts)))

        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows, columns=header)
        for col in df.columns:
            if col != "product":
                df[col] = pd.to_numeric(df[col], errors="coerce")
                
        if "product" in df.columns and "timestamp" in df.columns:
            df = df.sort_values(["product", "timestamp"]).reset_index(drop=True)
        return df


def _parse_trade_history(trade_list: list[dict]) -> pd.DataFrame:
    if not trade_list:
        return pd.DataFrame()

    df = pd.DataFrame(trade_list)
    for col in ["timestamp", "price", "quantity"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.sort_values(["symbol", "timestamp"]).reset_index(drop=True)
    return df
