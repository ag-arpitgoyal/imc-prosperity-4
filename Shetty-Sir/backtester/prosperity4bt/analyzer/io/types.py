from dataclasses import dataclass, field
from typing import Any

import pandas as pd


@dataclass
class ParsedDataset:
    prices: pd.DataFrame
    trades: pd.DataFrame
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def is_valid(self) -> bool:
        return len(self.errors) == 0 and not self.prices.empty

    def to_store(self) -> dict[str, Any]:
        return {
            "prices": self.prices.to_json(orient="split", date_format="iso"),
            "trades": self.trades.to_json(orient="split", date_format="iso"),
            "errors": self.errors,
            "warnings": self.warnings,
        }
