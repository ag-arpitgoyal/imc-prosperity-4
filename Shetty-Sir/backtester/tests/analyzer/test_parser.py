import base64

from prosperity4bt.analyzer.io.parser import parse_upload_contents


def _encode(content: str) -> str:
    encoded = base64.b64encode(content.encode("utf-8")).decode("utf-8")
    return f"data:text/csv;base64,{encoded}"


def test_parse_upload_contents_accepts_prices_and_trades():
    prices_csv = "\n".join(
        [
            "day;timestamp;product;bid_price_1;bid_volume_1;ask_price_1;ask_volume_1;mid_price",
            "-1;0;TOMATOES;99;10;101;9;100.0",
            "-1;100;TOMATOES;100;8;102;7;101.0",
        ]
    )
    trades_csv = "\n".join(
        [
            "timestamp;buyer;seller;symbol;currency;price;quantity",
            "0;;;TOMATOES;XIRECS;100.0;4",
        ]
    )
    parsed = parse_upload_contents(
        [_encode(prices_csv), _encode(trades_csv)],
        ["prices_round_0_day_-1.csv", "trades_round_0_day_-1.csv"],
    )
    assert parsed.is_valid()
    assert len(parsed.prices) == 2
    assert len(parsed.trades) == 1
    assert parsed.trades.iloc[0]["day"] == -1


def test_parse_upload_contents_returns_error_without_prices():
    trades_csv = "\n".join(
        [
            "timestamp;buyer;seller;symbol;currency;price;quantity",
            "0;;;TOMATOES;XIRECS;100.0;4",
        ]
    )
    parsed = parse_upload_contents([_encode(trades_csv)], ["trades_round_0_day_-1.csv"])
    assert not parsed.is_valid()
    assert any("No valid prices files" in err for err in parsed.errors)
