from dash import dcc, html

ACCENT = "#00d4aa"
ACCENT_DIM = "rgba(0,212,170,0.15)"
BG = "#0d1117"
SURFACE = "#161b22"
SURFACE2 = "#1c2333"
BORDER = "#30363d"
TEXT = "#e6edf3"
TEXT_DIM = "#8b949e"
DANGER = "#f85149"
WARNING = "#d29922"
SUCCESS = "#3fb950"

NAV_ITEMS = [
    ("tab-intake", "Data Intake"),
    ("tab-micro", "Microstructure"),
    ("tab-signal", "Signal Lab"),
    ("tab-opportunity", "Opportunity Scanner"),
    ("tab-execution", "Execution Diagnostics"),
    ("tab-returns", "Return Analysis"),
    ("tab-features", "Feature Factory"),
    ("tab-strategy", "Strategy Visualizer"),
]


def build_layout() -> html.Div:
    sidebar = html.Div(
        [
            html.Div(
                [
                    html.Div(
                        "PQ",
                        style={
                            "width": "36px",
                            "height": "36px",
                            "borderRadius": "8px",
                            "background": f"linear-gradient(135deg, {ACCENT}, #0088ff)",
                            "display": "flex",
                            "alignItems": "center",
                            "justifyContent": "center",
                            "fontWeight": "800",
                            "fontSize": "14px",
                            "color": BG,
                            "letterSpacing": "1px",
                        },
                    ),
                    html.Div(
                        [
                            html.Div("Prosperity", style={"fontWeight": "700", "fontSize": "15px", "color": TEXT}),
                            html.Div("Quant Analyzer", style={"fontSize": "11px", "color": TEXT_DIM}),
                        ],
                        style={"marginLeft": "10px"},
                    ),
                ],
                style={"display": "flex", "alignItems": "center", "padding": "20px 16px 24px"},
            ),
            html.Div(
                [
                    html.Div(
                        html.Div(
                            label,
                            id={"type": "nav-label", "index": value},
                            style={
                                "padding": "10px 16px",
                                "borderRadius": "6px",
                                "cursor": "pointer",
                                "fontSize": "13px",
                                "color": TEXT_DIM,
                                "transition": "all 0.15s",
                                "marginBottom": "2px",
                            },
                        )
                    )
                    for value, label in NAV_ITEMS
                ],
                id="nav-links",
            ),
            html.Hr(style={"borderColor": BORDER, "margin": "16px 12px"}),
            html.Div(
                [
                    html.Div("FILTERS", style={"fontSize": "10px", "color": TEXT_DIM, "letterSpacing": "1.5px", "fontWeight": "600", "marginBottom": "10px", "padding": "0 16px"}),
                    html.Div(
                        [
                            html.Label("Product", style={"fontSize": "11px", "color": TEXT_DIM, "marginBottom": "4px"}),
                            dcc.Dropdown(id="product-filter", placeholder="All products", className="dark-dropdown"),
                        ],
                        style={"marginBottom": "12px", "padding": "0 12px"},
                    ),
                    html.Div(
                        [
                            html.Label("Day", style={"fontSize": "11px", "color": TEXT_DIM, "marginBottom": "4px"}),
                            dcc.Dropdown(id="day-filter", placeholder="All days", className="dark-dropdown"),
                        ],
                        style={"padding": "0 12px"},
                    ),
                ],
            ),
        ],
        style={
            "width": "220px",
            "minWidth": "220px",
            "height": "100vh",
            "background": SURFACE,
            "borderRight": f"1px solid {BORDER}",
            "position": "fixed",
            "top": "0",
            "left": "0",
            "overflowY": "auto",
            "zIndex": "100",
        },
    )

    main_content = html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    dcc.Upload(
                                        id="upload-data",
                                        children=html.Div(
                                            [
                                                html.Span("Drop prices/trades CSV or ", style={"color": TEXT_DIM}),
                                                html.Span("browse", style={"color": ACCENT, "fontWeight": "600", "textDecoration": "underline", "cursor": "pointer"}),
                                            ],
                                            style={"display": "flex", "alignItems": "center", "justifyContent": "center", "gap": "4px"},
                                        ),
                                        multiple=True,
                                        style={
                                            "width": "100%",
                                            "height": "48px",
                                            "lineHeight": "48px",
                                            "border": f"1px dashed {BORDER}",
                                            "borderRadius": "8px",
                                            "textAlign": "center",
                                            "background": SURFACE2,
                                            "fontSize": "13px",
                                        },
                                    ),
                                ],
                                style={"flex": "1"},
                            ),
                            html.Div(
                                [
                                    dcc.Upload(
                                        id="upload-backtest",
                                        children=html.Div(
                                            [
                                                html.Span("Drop backtest .log or ", style={"color": TEXT_DIM}),
                                                html.Span("browse", style={"color": "#58a6ff", "fontWeight": "600", "textDecoration": "underline", "cursor": "pointer"}),
                                            ],
                                            style={"display": "flex", "alignItems": "center", "justifyContent": "center", "gap": "4px"},
                                        ),
                                        multiple=False,
                                        style={
                                            "width": "100%",
                                            "height": "48px",
                                            "lineHeight": "48px",
                                            "border": f"1px dashed #58a6ff",
                                            "borderRadius": "8px",
                                            "textAlign": "center",
                                            "background": SURFACE2,
                                            "fontSize": "13px",
                                        },
                                    ),
                                ],
                                style={"flex": "1"},
                            ),
                        ],
                        style={"display": "flex", "gap": "12px"},
                    ),
                    html.Div(id="ingestion-report"),
                    html.Div(id="backtest-report"),
                ],
                style={"marginBottom": "16px"},
            ),
            dcc.Loading(
                html.Div(id="tab-content", style={"minHeight": "500px"}),
                type="dot",
                color=ACCENT,
            ),
            dcc.Store(id="active-tab", data="tab-intake"),
            dcc.Store(id="raw-dataset-store"),
            dcc.Store(id="featured-prices-store"),
            dcc.Store(id="kpi-store"),
            dcc.Store(id="execution-store"),
            dcc.Store(id="execution-summary-store"),
            dcc.Store(id="opportunity-store"),
            dcc.Store(id="backtest-activities-store"),
            dcc.Store(id="backtest-trades-store"),
            dcc.Store(id="backtest-metrics-store"),
            dcc.Download(id="download-features"),
        ],
        style={"marginLeft": "220px", "padding": "20px 28px", "minHeight": "100vh"},
    )

    return html.Div(
        [sidebar, main_content],
        style={"background": BG, "color": TEXT, "fontFamily": "'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif", "minHeight": "100vh", "margin": "0"},
    )
