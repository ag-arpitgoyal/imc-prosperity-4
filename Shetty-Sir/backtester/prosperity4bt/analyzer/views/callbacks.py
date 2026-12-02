import io
import json

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, State, callback, dcc, html, dash_table, no_update, ALL, ctx
from plotly.subplots import make_subplots

from prosperity4bt.analyzer.config import DEFAULT_CONFIG
from prosperity4bt.analyzer.features.execution import compute_execution_diagnostics
from prosperity4bt.analyzer.features.microstructure import build_price_features, compute_microstructure_kpis
from prosperity4bt.analyzer.features.opportunity import build_opportunity_scores
from prosperity4bt.analyzer.features.strategy import compute_strategy_metrics, build_position_series, build_per_product_pnl_timeseries, _build_pnl_timeseries
from prosperity4bt.analyzer.io.parser import parse_upload_contents
from prosperity4bt.analyzer.io.backtest_parser import parse_backtest_log

ACCENT = "#00d4aa"
BG = "#0d1117"
SURFACE = "#161b22"
SURFACE2 = "#1c2333"
BORDER = "#30363d"
TEXT = "#e6edf3"
TEXT_DIM = "#8b949e"
DANGER = "#f85149"
SUCCESS = "#3fb950"

CHART_COLORS = ["#00d4aa", "#58a6ff", "#f0883e", "#bc8cff", "#ff7b72", "#3fb950", "#d2a8ff", "#79c0ff"]

DARK_TEMPLATE = go.layout.Template(
    layout=go.Layout(
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE2,
        font=dict(color=TEXT, family="Inter, system-ui, sans-serif", size=12),
        title=dict(font=dict(size=15, color=TEXT)),
        xaxis=dict(gridcolor=BORDER, zerolinecolor=BORDER, tickfont=dict(color=TEXT_DIM)),
        yaxis=dict(gridcolor=BORDER, zerolinecolor=BORDER, tickfont=dict(color=TEXT_DIM)),
        colorway=CHART_COLORS,
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(size=11, color=TEXT_DIM)),
        margin=dict(l=48, r=16, t=48, b=36),
    )
)

TABLE_STYLE_HEADER = {"backgroundColor": SURFACE, "color": TEXT, "fontWeight": "600", "fontSize": "12px", "border": f"1px solid {BORDER}", "textAlign": "left", "padding": "10px 12px"}
TABLE_STYLE_CELL = {"backgroundColor": SURFACE2, "color": TEXT, "fontSize": "12px", "border": f"1px solid {BORDER}", "padding": "8px 12px", "textAlign": "left", "maxWidth": "180px", "overflow": "hidden", "textOverflow": "ellipsis"}
TABLE_STYLE_DATA_CONDITIONAL = [{"if": {"row_index": "odd"}, "backgroundColor": SURFACE}, {"if": {"state": "active"}, "backgroundColor": "rgba(0,212,170,0.08)", "border": f"1px solid {ACCENT}"}]


def register_callbacks() -> None:
    @callback(Output("active-tab", "data"), Input({"type": "nav-label", "index": ALL}, "n_clicks"), State("active-tab", "data"), prevent_initial_call=True)
    def switch_tab(n_clicks_list, current_tab):
        if not ctx.triggered_id or not any(n_clicks_list):
            return no_update
        return ctx.triggered_id["index"]

    @callback(Output("nav-links", "children"), Input("active-tab", "data"))
    def highlight_nav(active_tab):
        from prosperity4bt.analyzer.views.layout import NAV_ITEMS, ACCENT, ACCENT_DIM, TEXT_DIM
        items = []
        for value, label in NAV_ITEMS:
            active = value == active_tab
            items.append(html.Div(html.Div(label, id={"type": "nav-label", "index": value}, n_clicks=0, style={
                "padding": "10px 16px", "borderRadius": "6px", "cursor": "pointer", "fontSize": "13px",
                "fontWeight": "600" if active else "400", "color": ACCENT if active else TEXT_DIM,
                "background": ACCENT_DIM if active else "transparent",
                "borderLeft": f"3px solid {ACCENT}" if active else "3px solid transparent",
                "transition": "all 0.15s", "marginBottom": "2px",
            })))
        return items

    # --- Market data upload ---
    @callback(
        Output("ingestion-report", "children"), Output("raw-dataset-store", "data"),
        Output("featured-prices-store", "data"), Output("kpi-store", "data"),
        Output("execution-store", "data"), Output("execution-summary-store", "data"),
        Output("opportunity-store", "data"), Output("product-filter", "options"),
        Output("product-filter", "value"), Output("day-filter", "options"), Output("day-filter", "value"),
        Input("upload-data", "contents"), State("upload-data", "filename"),
    )
    def handle_upload(contents, filenames):
        empty = (None, None, None, None, None, None, [], None, [], None)
        if not contents:
            return (html.Div(), *empty)
        parsed = parse_upload_contents(contents, filenames or [])
        if not parsed.is_valid():
            return (_status_bar(parsed.errors, parsed.warnings, parsed.prices, parsed.trades, False), *empty)
        fp = build_price_features(parsed.prices, DEFAULT_CONFIG)
        kpis = compute_microstructure_kpis(fp)
        ex, es = compute_execution_diagnostics(fp, parsed.trades, DEFAULT_CONFIG)
        opp = build_opportunity_scores(kpis, es)
        products = sorted(fp["product"].dropna().unique().tolist())
        days = sorted(fp["day"].dropna().unique().tolist())
        return (
            _status_bar(parsed.errors, parsed.warnings, parsed.prices, parsed.trades, True),
            parsed.to_store(), _s(fp), _s(kpis), _s(ex), _s(es), _s(opp),
            [{"label": p, "value": p} for p in products], products[0] if products else None,
            [{"label": str(d), "value": d} for d in days], days[0] if days else None,
        )

    # --- Backtest log upload ---
    @callback(
        Output("backtest-report", "children"),
        Output("backtest-activities-store", "data"),
        Output("backtest-trades-store", "data"),
        Output("backtest-metrics-store", "data"),
        Input("upload-backtest", "contents"),
        State("upload-backtest", "filename"),
    )
    def handle_backtest_upload(contents, filename):
        if not contents:
            return html.Div(), None, None, None
        log = parse_backtest_log(contents, filename or "backtest.log")
        if not log.is_valid():
            items = [html.Div(e, style={"color": DANGER, "fontSize": "12px"}) for e in log.errors]
            return html.Div(items, style={"background": "rgba(248,81,73,0.08)", "border": f"1px solid {DANGER}", "borderRadius": "8px", "padding": "10px 16px", "marginTop": "8px"}), None, None, None
        metrics = compute_strategy_metrics(log.activities, log.trades)
        n_products = len(log.products)
        n_trades = len(log.trades)
        msg = f"Backtest loaded: {n_products} products, {n_trades} trades, {len(log.activities)} activity rows."
        report = html.Div(
            [html.Span(msg, style={"color": "#58a6ff", "fontWeight": "600", "fontSize": "13px"})],
            style={"background": "rgba(88,166,255,0.08)", "border": "1px solid #58a6ff", "borderRadius": "8px", "padding": "10px 16px", "marginTop": "8px"},
        )
        return report, _s(log.activities), _s(log.trades), json.dumps(metrics)

    # --- Tab rendering ---
    @callback(
        Output("tab-content", "children"),
        Input("active-tab", "data"),
        Input("featured-prices-store", "data"), Input("kpi-store", "data"),
        Input("execution-store", "data"), Input("opportunity-store", "data"),
        Input("backtest-activities-store", "data"), Input("backtest-trades-store", "data"),
        Input("backtest-metrics-store", "data"),
        Input("product-filter", "value"), Input("day-filter", "value"),
    )
    def render_tab(tab, fp_store, kpi_store, ex_store, opp_store, bt_act_store, bt_tr_store, bt_met_store, product, day):
        fp = _r(fp_store)
        kpis = _r(kpi_store)
        ex = _r(ex_store)
        opp = _r(opp_store)
        filtered = _filt(fp, product, day) if not fp.empty else pd.DataFrame()

        if tab == "tab-intake":
            return _build_intake_tab(fp, kpis) if not fp.empty else _empty_state()
        if tab == "tab-micro":
            return _build_micro_tab(filtered) if not filtered.empty else _no_data()
        if tab == "tab-signal":
            return _build_signal_lab_tab(filtered) if not filtered.empty else _no_data()
        if tab == "tab-opportunity":
            return _build_opportunity_tab(opp, product, day)
        if tab == "tab-execution":
            return _build_execution_tab(ex, product, day)
        if tab == "tab-returns":
            return _build_returns_tab(filtered, fp) if not filtered.empty else _no_data()
        if tab == "tab-features":
            return _build_feature_tab(filtered) if not filtered.empty else _no_data()
        if tab == "tab-strategy":
            return _build_strategy_tab(bt_act_store, bt_tr_store, bt_met_store)
        return _no_data()

    @callback(Output("download-features", "data"), Input("download-features-btn", "n_clicks"), State("featured-prices-store", "data"), State("product-filter", "value"), State("day-filter", "value"), prevent_initial_call=True)
    def download_features(n, store, product, day):
        if not n: return no_update
        fp = _r(store)
        if fp.empty: return no_update
        return dcc.send_data_frame(_filt(fp, product, day).to_csv, filename="prosperity_features.csv", index=False)


# ── Shared UI helpers ──────────────────────────────────────────────────────

def _kpi(title, value, subtitle="", color=ACCENT):
    return html.Div([
        html.Div(title, style={"fontSize": "11px", "color": TEXT_DIM, "textTransform": "uppercase", "letterSpacing": "1px", "fontWeight": "600", "marginBottom": "6px"}),
        html.Div(value, style={"fontSize": "24px", "fontWeight": "700", "color": color, "lineHeight": "1.1"}),
        html.Div(subtitle, style={"fontSize": "11px", "color": TEXT_DIM, "marginTop": "4px"}) if subtitle else None,
    ], style={"background": SURFACE, "border": f"1px solid {BORDER}", "borderRadius": "10px", "padding": "16px 20px", "flex": "1", "minWidth": "140px"})


def _title(text):
    return html.Div(text, style={"fontSize": "16px", "fontWeight": "700", "color": TEXT, "marginBottom": "12px", "marginTop": "20px"})


def _card(fig):
    return html.Div(dcc.Graph(figure=fig, config={"displayModeBar": True, "displaylogo": False}), style={"background": SURFACE, "borderRadius": "10px", "border": f"1px solid {BORDER}", "padding": "8px", "marginBottom": "16px"})


def _tbl(data, page_size=12):
    return dash_table.DataTable(data=data, page_size=page_size, sort_action="native", style_header=TABLE_STYLE_HEADER, style_cell=TABLE_STYLE_CELL, style_data_conditional=TABLE_STYLE_DATA_CONDITIONAL, style_table={"borderRadius": "8px", "overflow": "hidden"})


def _cards_row(cards):
    return html.Div(cards, style={"display": "flex", "gap": "12px", "marginBottom": "16px", "flexWrap": "wrap"})


def _row2(a, b):
    return html.Div([html.Div(a, style={"flex": "1"}), html.Div(b, style={"flex": "1"})], style={"display": "flex", "gap": "12px"})


def _empty_state():
    return html.Div([
        html.Div("No Data Loaded", style={"fontSize": "20px", "fontWeight": "700", "color": TEXT, "marginBottom": "8px"}),
        html.Div("Upload prices/trades CSV files to begin market analysis, or upload a backtest .log for strategy visualization.", style={"color": TEXT_DIM, "fontSize": "14px"}),
    ], style={"textAlign": "center", "padding": "80px 20px", "background": SURFACE, "borderRadius": "12px", "border": f"1px solid {BORDER}"})


def _no_data():
    return html.Div("No rows match the current filter selection.", style={"textAlign": "center", "padding": "60px", "color": TEXT_DIM, "background": SURFACE, "borderRadius": "10px", "border": f"1px solid {BORDER}"})


def _status_bar(errors, warnings, prices, trades, ok):
    if ok:
        np_ = prices["product"].nunique() if "product" in prices.columns else 0
        nd = prices["day"].nunique() if "day" in prices.columns else 0
        return html.Div([html.Span(f"Loaded {len(prices):,} price rows, {len(trades):,} trade rows across {np_} products and {nd} days.", style={"color": SUCCESS, "fontWeight": "600", "fontSize": "13px"})], style={"background": "rgba(63,185,80,0.08)", "border": f"1px solid {SUCCESS}", "borderRadius": "8px", "padding": "10px 16px", "marginTop": "8px"})
    items = [html.Div(e, style={"color": DANGER, "fontSize": "12px"}) for e in errors] + [html.Div(w, style={"color": "#d29922", "fontSize": "12px"}) for w in warnings]
    return html.Div(items, style={"background": "rgba(248,81,73,0.08)", "border": f"1px solid {DANGER}", "borderRadius": "8px", "padding": "10px 16px", "marginTop": "8px"})


def _s(df):
    return "" if df.empty else df.to_json(orient="split", date_format="iso")


def _r(payload):
    return pd.DataFrame() if not payload else pd.read_json(io.StringIO(payload), orient="split")


def _filt(df, product, day):
    out = df.copy()
    if "product" in out.columns and product: out = out[out["product"] == product]
    if "symbol" in out.columns and product: out = out[out["symbol"] == product]
    if day is not None and "day" in out.columns: out = out[out["day"] == day]
    return out


# ── Tab: Data Intake ───────────────────────────────────────────────────────

def _build_intake_tab(fp, kpis):
    cards = _cards_row([_kpi("Products", str(fp["product"].nunique())), _kpi("Days", str(fp["day"].nunique())), _kpi("Timestamps", f"{fp['timestamp'].nunique():,}"), _kpi("Total Rows", f"{len(fp):,}")])
    preview_cols = [c for c in ["day", "timestamp", "product", "mid_price", "spread", "relative_spread", "book_imbalance", "microprice", "hurst_proxy"] if c in fp.columns]
    kpi_section = html.Div()
    if not kpis.empty:
        kc = [c for c in ["product", "day", "avg_spread", "avg_relative_spread", "realized_vol", "liquidity_score", "max_drawdown", "avg_hurst", "avg_abs_imbalance", "ma_cross_count"] if c in kpis.columns]
        kpi_section = html.Div([_title("Summary Statistics"), _tbl(kpis[kc].round(6).to_dict("records"))])
    return html.Div([_title("Dataset Overview"), cards, _title("Data Preview"), _tbl(fp[preview_cols].head(50).round(4).to_dict("records")), kpi_section])


# ── Tab: Microstructure ────────────────────────────────────────────────────

def _build_micro_tab(f):
    cards = _cards_row([_kpi("Avg Spread", f"{f['spread'].mean():.2f}"), _kpi("Rel Spread", f"{f['relative_spread'].mean():.6f}" if "relative_spread" in f.columns else "N/A"), _kpi("Avg |Imbalance|", f"{f['book_imbalance'].abs().mean():.4f}"), _kpi("Hurst", f"{f['hurst_proxy'].mean():.3f}" if "hurst_proxy" in f.columns else "N/A")])
    fig = make_subplots(rows=2, cols=2, subplot_titles=["Mid Price + Bollinger Bands", "Spread", "Book Depth", "Book Imbalance"], vertical_spacing=0.12, horizontal_spacing=0.08)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["mid_price"], name="mid", line=dict(color=CHART_COLORS[0], width=1.5)), row=1, col=1)
    if "bb_upper" in f.columns:
        fig.add_trace(go.Scatter(x=f["timestamp"], y=f["bb_upper"], name="BB+", line=dict(color=CHART_COLORS[3], width=0.8, dash="dot")), row=1, col=1)
        fig.add_trace(go.Scatter(x=f["timestamp"], y=f["bb_lower"], name="BB-", line=dict(color=CHART_COLORS[3], width=0.8, dash="dot"), fill="tonexty", fillcolor="rgba(188,140,255,0.06)"), row=1, col=1)
    if "microprice" in f.columns:
        fig.add_trace(go.Scatter(x=f["timestamp"], y=f["microprice"], name="microprice", line=dict(color=CHART_COLORS[2], width=1, dash="dash")), row=1, col=1)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["spread"], name="spread", line=dict(color=CHART_COLORS[1], width=1.2)), row=1, col=2)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["bid_total_volume"], name="bid", line=dict(color=CHART_COLORS[5], width=1.2)), row=2, col=1)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["ask_total_volume"], name="ask", line=dict(color=CHART_COLORS[4], width=1.2)), row=2, col=1)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["book_imbalance"], name="imb", line=dict(color=CHART_COLORS[3], width=1.2)), row=2, col=2)
    fig.add_hline(y=0, line_dash="dot", line_color=TEXT_DIM, opacity=0.4, row=2, col=2)
    fig.update_layout(template=DARK_TEMPLATE, height=660, showlegend=True, legend=dict(orientation="h", y=-0.08))

    extras = []
    if "hurst_proxy" in f.columns:
        hfig = go.Figure(go.Scatter(x=f["timestamp"], y=f["hurst_proxy"], line=dict(color=CHART_COLORS[2], width=1.2), name="hurst"))
        hfig.add_hline(y=0.5, line_dash="dash", line_color=TEXT_DIM, opacity=0.5)
        hfig.update_layout(template=DARK_TEMPLATE, height=260, title="Hurst Exponent Proxy (< 0.5 = mean reversion)", xaxis_title="Timestamp")
        extras.append(_card(hfig))
    if "vol_ratio" in f.columns:
        vfig = go.Figure(go.Scatter(x=f["timestamp"], y=f["vol_ratio"], line=dict(color=CHART_COLORS[4], width=1.2), name="vol_ratio"))
        vfig.add_hline(y=1.0, line_dash="dash", line_color=TEXT_DIM, opacity=0.5)
        vfig.update_layout(template=DARK_TEMPLATE, height=260, title="Volatility Ratio (short/long)", xaxis_title="Timestamp")
        extras.append(_card(vfig))
    return html.Div([_title("Microstructure Monitor"), cards, _card(fig)] + extras)


# ── Tab: Signal Lab ────────────────────────────────────────────────────────

def _build_signal_lab_tab(f):
    n_bull = int((f["ma_cross_signal"] > 0).sum())
    n_bear = int((f["ma_cross_signal"] < 0).sum())
    n_up = int(f["imbalance_extreme_up"].sum()) if "imbalance_extreme_up" in f.columns else 0
    n_dn = int(f["imbalance_extreme_down"].sum()) if "imbalance_extreme_down" in f.columns else 0
    cards = _cards_row([_kpi("Bull", str(n_bull), color=SUCCESS), _kpi("Bear", str(n_bear), color=DANGER), _kpi("Ext Up", str(n_up), color=SUCCESS), _kpi("Ext Down", str(n_dn), color=DANGER)])

    fig = make_subplots(rows=2, cols=2, subplot_titles=["Cumulative Return", "MA Crossovers", "Cumulative Imbalance", "Trend-Corrected Price"], vertical_spacing=0.12, horizontal_spacing=0.08)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["cum_orderbook_return"], name="cum_ret", line=dict(color=CHART_COLORS[0], width=1.5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["mid_price"], name="mid", line=dict(color=TEXT_DIM, width=1)), row=1, col=2)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["ma_fast"], name="MA20", line=dict(color=CHART_COLORS[2], width=1.2)), row=1, col=2)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["ma_mid"], name="MA40", line=dict(color=CHART_COLORS[5], width=1.2)), row=1, col=2)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["ma_slow"], name="MA100", line=dict(color=CHART_COLORS[1], width=1.2)), row=1, col=2)
    cup, cdn = f[f["ma_cross_signal"] > 0], f[f["ma_cross_signal"] < 0]
    fig.add_trace(go.Scatter(x=cup["timestamp"], y=cup["mid_price"], mode="markers", marker=dict(symbol="triangle-up", color=SUCCESS, size=9), name="Bull"), row=1, col=2)
    fig.add_trace(go.Scatter(x=cdn["timestamp"], y=cdn["mid_price"], mode="markers", marker=dict(symbol="triangle-down", color=DANGER, size=9), name="Bear"), row=1, col=2)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["cum_imbalance"], name="cum_imb", line=dict(color=CHART_COLORS[0], width=1.5)), row=2, col=1)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["imbalance_curvature"], name="curv", line=dict(color=CHART_COLORS[3], width=1, dash="dot")), row=2, col=1)
    eup = f[f.get("imbalance_extreme_up", False) == True]
    edn = f[f.get("imbalance_extreme_down", False) == True]
    fig.add_trace(go.Scatter(x=eup["timestamp"], y=eup["cum_imbalance"], mode="markers", marker=dict(color=SUCCESS, size=7), name="ExtUp"), row=2, col=1)
    fig.add_trace(go.Scatter(x=edn["timestamp"], y=edn["cum_imbalance"], mode="markers", marker=dict(color=DANGER, size=7), name="ExtDn"), row=2, col=1)
    fig.add_trace(go.Scatter(x=f["timestamp"], y=f["trend_corrected_price"], name="trend_corr", line=dict(color=CHART_COLORS[1], width=1.5)), row=2, col=2)
    fig.add_hline(y=0, line_dash="dot", line_color=TEXT_DIM, opacity=0.4, row=2, col=2)
    fig.update_layout(template=DARK_TEMPLATE, height=720, showlegend=True, legend=dict(orientation="h", y=-0.08))

    bb_fig = None
    if "bb_pctb" in f.columns:
        bb_fig = go.Figure(go.Scatter(x=f["timestamp"], y=f["bb_pctb"], line=dict(color=CHART_COLORS[3], width=1.2), name="%B"))
        bb_fig.add_hline(y=1.0, line_dash="dash", line_color=DANGER, opacity=0.5)
        bb_fig.add_hline(y=0.0, line_dash="dash", line_color=SUCCESS, opacity=0.5)
        bb_fig.add_hline(y=0.5, line_dash="dot", line_color=TEXT_DIM, opacity=0.3)
        bb_fig.update_layout(template=DARK_TEMPLATE, height=260, title="Bollinger %B (0=lower band, 1=upper band)")

    parts = [_title("Signal Lab"), cards, _card(fig)]
    if bb_fig:
        parts.append(_card(bb_fig))
    return html.Div(parts)


# ── Tab: Opportunity ───────────────────────────────────────────────────────

def _build_opportunity_tab(opp, product, day):
    if opp.empty: return _no_data()
    f = _filt(opp, product, day)
    if f.empty: return _no_data()
    best = f.iloc[0]
    cards = _cards_row([_kpi("Top", str(best.get("product", "?"))), _kpi("Score", f"{best.get('opportunity_score', 0):.3f}"), _kpi("Vol", f"{best.get('realized_vol', 0):.6f}"), _kpi("Liquidity", f"{best.get('liquidity_score', 0):.1f}")])
    sc = px.scatter(f, x="liquidity_score", y="realized_vol", color="opportunity_score", hover_data=["product", "day", "opportunity_rank"], color_continuous_scale=["#161b22", ACCENT])
    sc.update_layout(template=DARK_TEMPLATE, height=420, title="Opportunity Map")
    sc.update_traces(marker=dict(size=12, line=dict(width=1, color=BORDER)))
    tc = [c for c in ["opportunity_rank", "product", "day", "opportunity_score", "liquidity_score", "realized_vol", "avg_spread", "max_drawdown", "avg_hurst"] if c in f.columns]
    return html.Div([_title("Opportunity Scanner"), cards, _card(sc), _title("Rankings"), _tbl(f[tc].round(6).to_dict("records"))])


# ── Tab: Execution ─────────────────────────────────────────────────────────

def _build_execution_tab(ex, product, day):
    if ex.empty: return _no_data()
    f = ex.copy()
    if product and "symbol" in f.columns: f = f[f["symbol"] == product]
    if day is not None and "day" in f.columns: f = f[f["day"] == day]
    if f.empty: return _no_data()
    cards = _cards_row([_kpi("Trades", f"{len(f):,}"), _kpi("Avg Eff Spread", f"{f['effective_spread'].mean():.4f}"), _kpi("Med Eff Spread", f"{f['effective_spread'].median():.4f}"), _kpi("Avg Adverse", f"{f['adverse_move_abs'].mean():.4f}" if "adverse_move_abs" in f.columns else "N/A", color=DANGER)])
    fig = make_subplots(rows=1, cols=2, subplot_titles=["Eff Spread Distribution", "Adverse Move Distribution"])
    fig.add_trace(go.Histogram(x=f["effective_spread"], nbinsx=50, marker_color=CHART_COLORS[1], opacity=0.85), row=1, col=1)
    if "adverse_move_abs" in f.columns:
        fig.add_trace(go.Histogram(x=f["adverse_move_abs"].dropna(), nbinsx=50, marker_color=CHART_COLORS[4], opacity=0.85), row=1, col=2)
    fig.update_layout(template=DARK_TEMPLATE, height=360, showlegend=False)
    ts = go.Figure(go.Scatter(x=f["timestamp"], y=f["effective_spread"], mode="markers", marker=dict(color=CHART_COLORS[1], size=4, opacity=0.6)))
    ts.update_layout(template=DARK_TEMPLATE, height=280, title="Effective Spread Over Time")
    tc = [c for c in ["day", "timestamp", "symbol", "price", "quantity", "effective_spread", "adverse_move_abs"] if c in f.columns]
    return html.Div([_title("Execution Diagnostics"), cards, _card(fig), _card(ts), _title("Trade Details"), _tbl(f[tc].head(80).round(6).to_dict("records"))])


# ── Tab: Returns ───────────────────────────────────────────────────────────

def _build_returns_tab(f, full_fp):
    if "mid_return" not in f.columns: return _no_data()
    ret = f["mid_return"].dropna()
    n = len(ret)
    mu, sigma = ret.mean(), ret.std()
    skw, krt = ret.skew(), ret.kurtosis()
    sharpe = (mu / sigma) * np.sqrt(n) if sigma > 0 else 0
    downside = ret[ret < 0].std()
    sortino = (mu / downside) * np.sqrt(n) if downside > 0 else 0
    var95 = np.percentile(ret, 5)
    max_dd = f["drawdown"].min() if "drawdown" in f.columns else 0

    cards = _cards_row([_kpi("Sharpe", f"{sharpe:.3f}", color=SUCCESS if sharpe > 0 else DANGER), _kpi("Sortino", f"{sortino:.3f}", color=SUCCESS if sortino > 0 else DANGER), _kpi("VaR 95%", f"{var95:.6f}", color=DANGER), _kpi("Max DD", f"{max_dd:.6f}", color=DANGER), _kpi("Skew", f"{skw:.3f}"), _kpi("Kurtosis", f"{krt:.3f}")])

    rh = go.Figure(go.Histogram(x=ret, nbinsx=80, marker_color=CHART_COLORS[0], opacity=0.85))
    rh.add_vline(x=0, line_dash="dot", line_color=TEXT_DIM, opacity=0.6)
    rh.add_vline(x=var95, line_dash="dash", line_color=DANGER, opacity=0.7, annotation_text="VaR 95%")
    rh.update_layout(template=DARK_TEMPLATE, height=350, title="Return Distribution", xaxis_title="Return")

    cum = (1 + ret).cumprod() - 1
    cf = go.Figure(go.Scatter(y=cum.values, line=dict(color=CHART_COLORS[0], width=1.5)))
    cf.add_hline(y=0, line_dash="dot", line_color=TEXT_DIM, opacity=0.4)
    cf.update_layout(template=DARK_TEMPLATE, height=320, title="Cumulative Return")

    acf = _acf(ret, 40)
    af = go.Figure(go.Bar(x=list(range(1, len(acf) + 1)), y=acf, marker_color=CHART_COLORS[1], opacity=0.85))
    ci = 1.96 / np.sqrt(n)
    af.add_hline(y=ci, line_dash="dash", line_color=SUCCESS, opacity=0.5)
    af.add_hline(y=-ci, line_dash="dash", line_color=SUCCESS, opacity=0.5)
    af.update_layout(template=DARK_TEMPLATE, height=300, title="Autocorrelation (ACF)")

    vf = go.Figure(go.Scatter(y=ret.rolling(50, min_periods=10).std().values, line=dict(color=CHART_COLORS[2], width=1.5)))
    vf.update_layout(template=DARK_TEMPLATE, height=300, title="Rolling Volatility (50)")

    corr_section = html.Div()
    if not full_fp.empty and full_fp["product"].nunique() > 1:
        pivot = full_fp.pivot_table(index="timestamp", columns="product", values="mid_return", aggfunc="first")
        corr = pivot.corr()
        hm = go.Figure(go.Heatmap(z=corr.values, x=corr.columns.tolist(), y=corr.index.tolist(), colorscale=[[0, DANGER], [0.5, SURFACE2], [1, SUCCESS]], zmin=-1, zmax=1, text=corr.round(3).values, texttemplate="%{text}"))
        hm.update_layout(template=DARK_TEMPLATE, height=400, title="Cross-Product Return Correlation")
        corr_section = html.Div([_title("Cross-Product Correlation"), _card(hm)])

    dd_fig = None
    if "drawdown" in f.columns:
        dd_fig = go.Figure(go.Scatter(x=f["timestamp"], y=f["drawdown"], fill="tozeroy", fillcolor="rgba(248,81,73,0.15)", line=dict(color=DANGER, width=1.2)))
        dd_fig.update_layout(template=DARK_TEMPLATE, height=260, title="Drawdown Over Time")

    parts = [_title("Return Analysis"), cards, _row2(_card(rh), _card(cf)), _row2(_card(af), _card(vf))]
    if dd_fig:
        parts.append(_card(dd_fig))
    parts.append(corr_section)
    return html.Div(parts)


# ── Tab: Features ──────────────────────────────────────────────────────────

def _build_feature_tab(f):
    cols = ["day", "timestamp", "product", "mid_price", "spread", "relative_spread", "book_imbalance", "microprice", "cum_orderbook_return", "ma_fast", "ma_mid", "ma_slow", "trend_corrected_price", "bb_pctb", "imbalance_z", "hurst_proxy", "vol_ratio", "mid_return", "log_return", "drawdown"]
    ac = [c for c in cols if c in f.columns]
    preview = f[ac].head(200).round(6)
    cards = _cards_row([_kpi("Features", str(len(ac) - 3)), _kpi("Rows", f"{len(f):,}"), _kpi("Columns", str(len(ac)))])
    return html.Div([_title("Feature Factory"), cards, html.Div(html.Button("Download Features CSV", id="download-features-btn", n_clicks=0, style={"background": f"linear-gradient(135deg, {ACCENT}, #0088ff)", "color": BG, "border": "none", "borderRadius": "8px", "padding": "10px 24px", "fontWeight": "700", "fontSize": "13px", "cursor": "pointer", "marginBottom": "16px"})), _title("Feature Preview"), _tbl(preview.to_dict("records"), page_size=15)])


# ── Tab: Strategy Visualizer ───────────────────────────────────────────────

def _build_strategy_tab(act_store, tr_store, met_store):
    if not act_store:
        return html.Div([
            html.Div("No Backtest Loaded", style={"fontSize": "20px", "fontWeight": "700", "color": TEXT, "marginBottom": "8px"}),
            html.Div("Upload a backtester .log file using the blue upload zone above to visualize your strategy.", style={"color": TEXT_DIM, "fontSize": "14px"}),
        ], style={"textAlign": "center", "padding": "80px 20px", "background": SURFACE, "borderRadius": "12px", "border": f"1px solid {BORDER}"})

    act = _r(act_store)
    trades = _r(tr_store)
    metrics = json.loads(met_store) if met_store else {}

    sharpe = metrics.get("sharpe_ratio", 0)
    sortino = metrics.get("sortino_ratio", 0)
    max_dd = metrics.get("max_drawdown", 0)
    total_pnl = metrics.get("total_pnl", 0)
    win_rate = metrics.get("win_rate", 0)
    pf = metrics.get("profit_factor", 0)
    var95 = metrics.get("var_95", 0)
    calmar = metrics.get("calmar_ratio", 0)
    n_trades = metrics.get("total_trades", 0)

    cards = _cards_row([
        _kpi("Total PnL", f"{total_pnl:,.2f}", color=SUCCESS if total_pnl >= 0 else DANGER),
        _kpi("Sharpe", f"{sharpe:.3f}", color=SUCCESS if sharpe > 0 else DANGER),
        _kpi("Sortino", f"{sortino:.3f}", color=SUCCESS if sortino > 0 else DANGER),
        _kpi("Max Drawdown", f"{max_dd:,.2f}", color=DANGER),
        _kpi("Win Rate", f"{win_rate:.1%}"),
        _kpi("Profit Factor", f"{pf:.2f}" if pf != float("inf") else "INF", color=SUCCESS),
    ])

    dd_dur = metrics.get("max_dd_duration", 0)
    dd_rec = metrics.get("max_dd_recovery", 0)
    cards2 = _cards_row([
        _kpi("VaR 95%", f"{var95:.4f}", color=DANGER),
        _kpi("Calmar", f"{calmar:.3f}"),
        _kpi("DD Duration", f"{dd_dur:,} ticks", subtitle="peak to trough", color=DANGER),
        _kpi("DD Recovery", f"{dd_rec:,} ticks", subtitle="trough to recovery"),
        _kpi("Trades", str(n_trades)),
        _kpi("Avg Size", f"{metrics.get('avg_trade_size', 0):.1f}"),
    ])

    pnl_fig = go.Figure()
    pnl_ts = _build_pnl_timeseries(act)
    if pnl_ts is not None and len(pnl_ts) > 0:
        pnl_fig.add_trace(go.Scatter(x=pnl_ts["timestamp"], y=pnl_ts["total_pnl"], line=dict(color=CHART_COLORS[0], width=2.5), name="Total PnL"))
        pp_ts = build_per_product_pnl_timeseries(act)
        if not pp_ts.empty:
            for i, product in enumerate(pp_ts["product"].unique()):
                pp = pp_ts[pp_ts["product"] == product]
                pnl_fig.add_trace(go.Scatter(x=pp["timestamp"], y=pp["profit_and_loss"], line=dict(color=CHART_COLORS[(i + 1) % len(CHART_COLORS)], width=1.2, dash="dot"), name=product, opacity=0.8))
    pnl_fig.add_hline(y=0, line_dash="dot", line_color=TEXT_DIM, opacity=0.4)
    pnl_fig.update_layout(template=DARK_TEMPLATE, height=420, title="PnL Equity Curve (Cumulative Mark-to-Market)", xaxis_title="Timestamp", yaxis_title="Profit & Loss")

    dd_fig = go.Figure()
    if pnl_ts is not None and len(pnl_ts) > 1:
        cum = pnl_ts["total_pnl"].values
        ts_vals = pnl_ts["timestamp"].values
        running_max = np.maximum.accumulate(cum)
        dd = cum - running_max
        dd_fig.add_trace(go.Scatter(x=ts_vals, y=dd, fill="tozeroy", fillcolor="rgba(248,81,73,0.12)", line=dict(color=DANGER, width=1.5), name="Drawdown"))
        worst_idx = int(np.argmin(dd))
        dd_fig.add_trace(go.Scatter(x=[ts_vals[worst_idx]], y=[dd[worst_idx]], mode="markers+text", marker=dict(color=DANGER, size=10, symbol="x"), text=[f"Max: {dd[worst_idx]:,.0f}"], textposition="bottom center", textfont=dict(color=DANGER, size=11), showlegend=False))
    dd_fig.update_layout(template=DARK_TEMPLATE, height=280, title="Drawdown from Peak", xaxis_title="Timestamp", yaxis_title="Drawdown")

    pos_fig = go.Figure()
    if not trades.empty:
        positions = build_position_series(trades)
        if not positions.empty:
            for i, sym in enumerate(positions["symbol"].unique()):
                sp = positions[positions["symbol"] == sym]
                pos_fig.add_trace(go.Scatter(x=sp["timestamp"], y=sp["position"], mode="lines+markers", marker=dict(size=3), line=dict(color=CHART_COLORS[(i) % len(CHART_COLORS)], width=1.5), name=sym))
    pos_fig.add_hline(y=0, line_dash="dot", line_color=TEXT_DIM, opacity=0.4)
    pos_fig.update_layout(template=DARK_TEMPLATE, height=320, title="Position Over Time", xaxis_title="Timestamp", yaxis_title="Position")

    per_product = metrics.get("per_product", {})
    pp_section = html.Div()
    if per_product:
        pp_fig = go.Figure(go.Bar(x=list(per_product.keys()), y=list(per_product.values()), marker_color=[SUCCESS if v >= 0 else DANGER for v in per_product.values()]))
        pp_fig.update_layout(template=DARK_TEMPLATE, height=300, title="PnL by Product", xaxis_title="Product", yaxis_title="PnL")
        pp_section = _card(pp_fig)

    trade_tbl = html.Div()
    if not trades.empty:
        tc = [c for c in ["timestamp", "symbol", "buyer", "seller", "price", "quantity"] if c in trades.columns]
        trade_tbl = html.Div([_title("Trade History"), _tbl(trades[tc].head(100).round(4).to_dict("records"))])

    return html.Div([_title("Strategy Visualizer"), cards, cards2, _card(pnl_fig), _row2(_card(dd_fig), _card(pos_fig)), pp_section, trade_tbl])


# ── Helpers ────────────────────────────────────────────────────────────────

def _acf(series, max_lag=40):
    s = series.values
    n, mu, var = len(s), np.mean(s), np.var(s)
    if var == 0: return [0.0] * max_lag
    return [np.mean((s[:n - lag] - mu) * (s[lag:] - mu)) / var for lag in range(1, min(max_lag + 1, n))]
