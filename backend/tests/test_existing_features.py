"""Regression tests confirming existing StockMind.AI backtesting, tax, and API features remain intact."""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from api.models import StrategyParams
from backtest_engine.engine import run_backtest
from main import app
from utils.taxes import calculate_indian_taxes


def _make_sample_ohlc() -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=30, freq="D")
    closes = [100.0 + i * 2.0 for i in range(30)]
    return pd.DataFrame(
        {
            "Date": dates,
            "Open": [c - 1.0 for c in closes],
            "High": [c + 2.0 for c in closes],
            "Low": [c - 2.0 for c in closes],
            "Close": closes,
            "Volume": [10000] * 30,
        }
    )


def test_one_time_backtest_preserved():
    df = _make_sample_ohlc()
    strategy = StrategyParams(
        strategy_type="one_time",
        ticker="RELIANCE.NS",
        start_date="2025-01-01",
        end_date="2025-01-20",
        capital=10000.0,
    )
    result = run_backtest(df, strategy)
    assert result.buys == 1
    assert result.sells == 1
    assert result.win_rate == 100.0
    assert result.profit > 0
    assert len(result.transactions) == 2


def test_recurring_backtest_preserved():
    df = _make_sample_ohlc()
    strategy = StrategyParams(
        strategy_type="recurring",
        ticker="SUNPHARMA.NS",
        buy_day="Monday",
        sell_day="Friday",
        start_date="2025-01-01",
        end_date="2025-01-30",
        capital=10000.0,
    )
    result = run_backtest(df, strategy)
    assert result.buys >= 1
    assert result.final_value > 0


def test_percentage_swing_backtest_preserved():
    dates = pd.date_range("2025-01-01", periods=10, freq="D")
    closes = [100, 100, 94, 95, 102, 105, 98, 99, 107, 108]
    df = pd.DataFrame(
        {
            "Date": dates,
            "Open": closes,
            "High": closes,
            "Low": closes,
            "Close": closes,
        }
    )
    strategy = StrategyParams(
        strategy_type="percentage_swing",
        ticker="ADANIENT.NS",
        buy_drop_pct=5.0,
        sell_rise_pct=5.0,
        start_date="2025-01-01",
        end_date="2025-01-10",
        capital=100000.0,
    )
    result = run_backtest(df, strategy)
    assert result.buys >= 1
    assert result.profit > 0


def test_indian_tax_calculator_stcg_and_ltcg():
    stcg_res = calculate_indian_taxes(100000.0, 120000.0, "2025-01-01", "2025-06-01")
    assert stcg_res.stcg > 0
    assert stcg_res.ltcg == 0.0
    assert stcg_res.stt > 0

    ltcg_res = calculate_indian_taxes(100000.0, 120000.0, "2023-01-01", "2025-06-01")
    assert ltcg_res.ltcg > 0
    assert ltcg_res.stcg == 0.0


def test_existing_fastapi_routes_intact():
    client = TestClient(app)
    root = client.get("/")
    assert root.status_code == 200
    assert "Stock Mindfull AI Backend" in root.json()["message"]

    # Mock LLM router & data fetch for /api/chat
    fake_strategy = StrategyParams(
        strategy_type="one_time",
        ticker="RELIANCE.NS",
        start_date="2025-01-01",
        end_date="2025-01-15",
        capital=10000.0,
    )
    with patch("main.log_prompt"), patch(
        "main.parse_chat_message", return_value=fake_strategy
    ), patch("main.fetch_data", return_value=_make_sample_ohlc()):
        resp = client.post("/api/chat", json={"text": "Buy RELIANCE.NS Jan 1 to Jan 15 2025"})
        assert resp.status_code == 200
        assert resp.json()["buys"] == 1
