"""
===============================================================================
Dashboard IDE context — types for snippets (this file is **not** run by Streamlit)
===============================================================================

Import from here in a normal ``.py`` scratch file so **Pylance / Pyright** can
complete symbols while you edit **pricing** and **graph plugin** snippets that
``dashboard.py`` later runs via ``exec()``. The dashboard never imports this module
at runtime.

-------------------------------------------------------------------------------
What you can analyze (scope) — and what you cannot
-------------------------------------------------------------------------------

**In scope (supported data and hooks)**

- **Order book:** L1–L3 bids/asks from ``prices_*.csv`` (and backtest logs with
  the same columns), rebuilt each tick into ``OrderDepth`` / ``TradingState`` the
  same way as ``PricingStrategy.get_price``.
- **Trades:** optional ``trades_*.csv``; can be colored vs a chosen **fair value**
  (mid, manual, book column, or replayed snippet price).
- **Fair value / “pricing” curves:** any strategy implementing
  ``get_price(TradingState) -> int | None``, composed from
  ``strategies/market_making.py`` (mid, microprice, L2, VWAP, SMA/EMA wrappers,
  etc.). Stateful strategies carry state **across ticks in timestamp order** for a
  single product.
- **Custom per-tick series (graph plugins):** arbitrary scalar per timestamp from
  the current CSV row **and/or** ``state.order_depths[symbol]`` (OBI-style metrics,
  spreads, rolling logic you code yourself).
- **Highlights:** use ``add_highlight(plugin, condition_func)`` within a graph
  plugin snippet to color regions on the main price chart based on plugin output.
- **Backtest logs:** book + logged PnL, optional snippet overlays, optional FV
  reference lines (including “PnL + offset” as a reference curve).
- **Lightweight row logic (no new file):** **Market rules** in the UI —
  *Highlight* (``DataFrame.query``) and *Fold* (``eval`` on column namespaces).

**Out of scope or partial**

- **No full simulator** in the dashboard: no order placement, fill model, or
  inventory path unless you put it inside snippet code yourself (not recommended
  in ``exec``).
- **Book depth:** only three levels as present in CSV; no deeper L2 unless you
  extend the pipeline.
- **Multi-product coupling:** each chart is **one product**; strategies see only
  that symbol’s book in ``TradingState``.
- **Snippets = trusted code:** they run with full ``__builtins__``; do not paste
  untrusted code.

-------------------------------------------------------------------------------
Complexity ladder (how deep you can go)
-------------------------------------------------------------------------------

**Level 0 — UI only (no Python snippets)**  
Use **Page options** and **Tools** toggles: pick round/day/products, chart height,
panel order, FV source (off / mid / manual / CSV column), trade display, backtest
JSON, pricing replay compare sets, presets JSON. **Market rules** text areas still
count as “code” but stay in the UI.

**Level 1 — Declarative strategies (pricing snippet)**  
Assign ``strategies = { "label": SomeStrategy(SYMBOL), ... }``. You get multiple
fair-value traces on **Market**, **Pricing replay**, and **Backtest** overlays
without writing loops. Complexity is bounded by the **library of strategies** and
their parameters (windows, alphas, child strategies). Good for: fair value vs mid,
smoothers, microstructure-based quotes.

**Level 2 — Stateful fair value**  
Strategies like SMA/EMA/L2 keep internal state across ticks **automatically** when
you reuse the same instance during replay. Good for: adaptive fair value,
filtered mid, learning-ish smoothers (still deterministic on the CSV).

**Level 3 — Custom indicators on the chart (graph plugins)**  
Implement ``GraphPluginBase`` (or legacy ``step(row, state)``): return one float
per tick. Use **CSV columns** for anything already in the row; use
``state.order_depths[symbol]`` for the canonical book object. Good for: OBI,
microprice distance, custom imbalance, tick-to-tick algebra **that does not need
to be a PricingStrategy**.

**Level 4 — Row-level screening (Market rules)**  
**Highlight:** pandas ``query`` string over the book dataframe (plus aliases like
``best_bid``, ``spread``). **Fold:** a boolean expression over whole columns
(``eval``). Good for: “find wide spreads”, “sanity check this day”.

**Level 5 — Arbitrary Python in snippets (advanced, high trust)**  
Anything you can do in ``exec`` with the injected namespace: extra imports (if
on ``sys.path``), ``numpy``, holding your own globals on plugin instances, etc.
Same power as a script; same risks. Prefer Levels 1–3 first.

-------------------------------------------------------------------------------
Where each mechanism lives (three dashboard “surfaces”)
-------------------------------------------------------------------------------

**Market data**

- Raw book + trades + optional **full pricing snippet overlay** (all strategy
  lines) and optional **single FV** styling for trade coloring.
- **Graph plugins** row: your custom per-tick series.
- **Market rules:** highlight / fold.

**Pricing replay**

- Same **pricing snippet**, replayed on one or **several** CSV days; **shared
  y-axis** across subplots for comparable price zoom.
- Table of replayed columns for the primary dataset.

**Backtest**

- Logged book + PnL (+ offset on same axis), optional snippet fair values,
  optional **FV reference** line (mid, column, PnL curve, snippet key).
- **Sim truth vs pricing table:** **Fair value overlay** (e.g. PnL+offset) is the
  **truth**; each row scores **logged mid** or a **pricing snippet** vs that truth
  (``mid_price > 0`` rows).
- Graph plugins are **not** wired on this page (only Market); extend
  ``dashboard.py`` if you need them there.

-------------------------------------------------------------------------------
Choosing a tool (“I want …”)
-------------------------------------------------------------------------------

- **… a fair value curve next to mid** → **Pricing snippet** + strategies
  (Level 1–2). Enable overlay on **Market** / run **Pricing replay** / **Backtest**
  overlay toggle.
- **… trades colored cheap vs rich vs a model price** → **Fair value source**
  (Market) using snippet or mid; trades split above/at/below FV.
- **… a metric that is not ``get_price`` (OBI, custom formula)** → **Graph
  plugins** (Level 3).
- **… to compare my model across two calendar days** → **Pricing replay** +
  extra datasets + shared y.
- **… to see model vs simulator log** → **Backtest** + snippet overlay + FV ref.
- **… to flag weird ticks** → **Market rules** Highlight / Fold (Level 4).
- **… reusable typed editing** → this module + scratch file; copy into dashboard.

-------------------------------------------------------------------------------
Quick start (IDE)
-------------------------------------------------------------------------------

.. code-block:: python

    # scratch_snippets.py  (any path under the repo)
    from dashboard_ide_context import (
        SYMBOL,
        MidPriceStrategy,
        MicropriceStrategy,
        GraphPluginBase,
        TradingState,
        OrderDepth,
        np,
        pd,
    )

    strategies = {"mid": MidPriceStrategy(SYMBOL)}

    class MyPlugin(GraphPluginBase):
        name = "mine"

        def step(self, row, state, symbol):
            _ = state.order_depths[symbol]
            return float(row.get("mid_price") or 0)

    graph_plugins = [MyPlugin()]

**Workspace:** open the **repo root** as the editor folder, or add it to Pylance
``python.analysis.extraPaths``.

**Smaller imports:** ``pricing_snippet_context`` (pricing only),
``graph_plugin_context`` (plugins + book row typing only).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from graph_plugin_context import (
    GraphPlugin,
    GraphPluginBase,
    MarketPriceBookRow,
    OrderBookImbalancePlugin,
    OrderDepth,
    TradingState,
    add_highlight,
    fake_state,
    replay_graph_plugins,
    row_to_order_depth,
)
from pricing_snippet_context import (
    EMAPricingStrategy,
    Level2PricingStrategy,
    LinearDriftStrategy,
    MicropriceStrategy,
    MidPriceStrategy,
    MidPriceWorstStrategy,
    PRODUCT,
    PricingStrategy,
    SMAPricingStrategy,
    SYMBOL,
    VolumeWeightedPricingStrategy,
    strategy_limits,
)

__all__ = [
    "EMAPricingStrategy",
    "GraphPlugin",
    "GraphPluginBase",
    "Level2PricingStrategy",
    "LinearDriftStrategy",
    "MarketPriceBookRow",
    "MicropriceStrategy",
    "MidPriceStrategy",
    "MidPriceWorstStrategy",
    "OrderBookImbalancePlugin",
    "OrderDepth",
    "PRODUCT",
    "PricingStrategy",
    "SMAPricingStrategy",
    "SYMBOL",
    "TradingState",
    "VolumeWeightedPricingStrategy",
    "add_highlight",
    "fake_state",
    "np",
    "pd",
    "replay_graph_plugins",
    "row_to_order_depth",
    "strategy_limits",
]
