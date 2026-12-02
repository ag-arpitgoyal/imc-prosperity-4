import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import os
import glob

# —— Visual system ——
THEME = {
    "app_bg": "#0a0e14",
    "surface": "#121820",
    "surface2": "#1a2230",
    "border": "#2d3a4d",
    "text": "#e8eef7",
    "muted": "#8b9aaf",
    "accent": "#5b9cf5",
}

TRACE = {
    "ask": "#f87171",
    "bid": "#4ade80",
    "mid": "#38bdf8",
}


def _apply_dashboard_style() -> None:
    bg, surf, bdr, txt = (
        THEME["app_bg"],
        THEME["surface"],
        THEME["border"],
        THEME["text"],
    )
    st.markdown(
        f"""
        <style>
        .stApp {{
            background: linear-gradient(180deg, {bg} 0%, #0d1219 100%);
            color: {txt};
        }}
        [data-testid="stSidebar"] {{ display: none !important; }}
        [data-testid="collapsedControl"] {{ display: none !important; }}
        header[data-testid="stHeader"] {{
            background: linear-gradient(180deg, rgba(10,14,20,0.98) 0%, rgba(10,14,20,0.92) 100%);
        }}
        .block-container {{
            padding-top: 3.25rem !important;
            padding-bottom: 2rem;
            max-width: 1400px;
        }}
        section[data-testid="stMain"] > div {{ padding-top: 0.5rem; }}
        h1 {{
            font-weight: 600 !important;
            letter-spacing: -0.03em;
            border-bottom: 1px solid {bdr};
            padding-bottom: 0.75rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _plotly_layout(title: str | None, height: int, *, uirevision: str | None = None) -> dict:
    return dict(
        height=height,
        paper_bgcolor=THEME["app_bg"],
        plot_bgcolor=THEME["surface2"],
        font=dict(color=THEME["muted"], family="system-ui, sans-serif", size=12),
        margin=dict(l=48, r=16, t=40, b=36),
        hovermode="x unified",
        xaxis=dict(gridcolor=THEME["border"], zeroline=False, linecolor=THEME["border"]),
        yaxis=dict(gridcolor=THEME["border"], zeroline=False, linecolor=THEME["border"]),
        legend=dict(
            bgcolor="rgba(0,0,0,0.35)",
            bordercolor=THEME["border"],
            borderwidth=1,
            font=dict(color=THEME["text"], size=11),
        ),
        showlegend=False,
        title=dict(text=title, font=dict(size=14, color=THEME["text"])) if title else None,
        uirevision=uirevision,
    )


# —— App setup ——
st.set_page_config(page_title="Prosperity · Prices", layout="wide", initial_sidebar_state="collapsed")
_apply_dashboard_style()

DATA_DIR = "data"
rounds = sorted(d for d in os.listdir(DATA_DIR) if os.path.isdir(os.path.join(DATA_DIR, d)))
if not rounds:
    st.error(f"No round folders found under `{DATA_DIR}/`.")
    st.stop()

_default_round = "ROUND_5" if "ROUND_5" in rounds else rounds[-1]
st.session_state.setdefault("hub_round", _default_round)

round_path = os.path.join(DATA_DIR, st.session_state.hub_round)
price_files = glob.glob(os.path.join(round_path, "prices_*.csv"))
days = sorted([f.split("day_")[-1].replace(".csv", "") for f in price_files]) if price_files else []

if not days:
    st.warning(f"No price CSVs under `{round_path}`.")
    st.stop()

_ALL = "__ALL__"
_day_options = [_ALL] + days
if st.session_state.get("hub_day") not in _day_options:
    st.session_state.hub_day = _ALL


# —— Data loading (only columns we need) ——
_USECOLS = ["timestamp", "product", "mid_price", "bid_price_1", "ask_price_1"]


@st.cache_data
def load_prices(round_name: str, day: str) -> pd.DataFrame:
    path = os.path.join(DATA_DIR, round_name, f"prices_{round_name}_day_{day}.csv")
    df = pd.read_csv(path, sep=";", usecols=_USECOLS)
    return df


# —— Controls ——
st.title("Prosperity · Price Viewer")

c_r, c_d = st.columns(2)
with c_r:
    st.selectbox("Round", rounds, key="hub_round")
with c_d:
    st.selectbox("Day", _day_options, key="hub_day", format_func=lambda d: "All days" if d == _ALL else d)

selected_round = st.session_state.hub_round
selected_day = st.session_state.hub_day
_all_days = selected_day == _ALL

df_primary = load_prices(selected_round, days[0] if _all_days else selected_day)
_products_list = sorted(df_primary["product"].unique())

st.multiselect("Products", _products_list, default=_products_list[:1], key="hub_products")
st.slider("Chart height scale", min_value=0.3, max_value=2.0, value=0.5, step=0.05, key="chart_height_scale")

selected_products = list(st.session_state.get("hub_products", []))
_height_scale = float(st.session_state.get("chart_height_scale", 0.5))


def _chart_height() -> int:
    return max(250, int(550 * _height_scale))


# —— Rendering ——
def _render_chart(product: str, df: pd.DataFrame, *, day_label: str | None = None, container=None) -> None:
    if container is None:
        container = st
    sub = df[(df["product"] == product) & (df["mid_price"] > 0)]
    if sub.empty:
        container.info(f"No data for {product}" + (f" day {day_label}" if day_label else ""))
        return

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=sub["timestamp"], y=sub["ask_price_1"],
        name="Ask L1", mode="lines",
        line=dict(color=TRACE["ask"], width=1.2),
        hovertemplate="Ask: %{y}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=sub["timestamp"], y=sub["mid_price"],
        name="Mid", mode="lines",
        line=dict(color=TRACE["mid"], width=2),
        hovertemplate="Mid: %{y}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=sub["timestamp"], y=sub["bid_price_1"],
        name="Bid L1", mode="lines",
        line=dict(color=TRACE["bid"], width=1.2),
        hovertemplate="Bid: %{y}<extra></extra>",
    ))

    title = f"{product}" + (f" · Day {day_label}" if day_label else "")
    fig.update_layout(**_plotly_layout(title, _chart_height(), uirevision=f"{product}-{day_label}"))
    fig.update_xaxes(title_text="Timestamp")
    fig.update_yaxes(title_text="Price")
    container.plotly_chart(fig, use_container_width=True)


# —— Main ——
if not selected_products:
    st.info("Select at least one product above.")
    st.stop()

st.divider()

if _all_days:
    for product in selected_products:
        st.subheader(product)
        cols = st.columns(len(days))
        for col, day_val in zip(cols, days):
            with col:
                st.caption(f"Day {day_val}")
                df_day = load_prices(selected_round, day_val)
                _render_chart(product, df_day, day_label=day_val, container=col)
else:
    for product in selected_products:
        st.subheader(product)
        _render_chart(product, df_primary)
