import os


def create_app():
    _patch_metadata_version_lookup()
    _force_plotly_json_engine()

    from dash import Dash
    from prosperity4bt.analyzer.views.callbacks import register_callbacks
    from prosperity4bt.analyzer.views.layout import build_layout

    app = Dash(
        __name__,
        suppress_callback_exceptions=True,
        external_stylesheets=[
            "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap",
        ],
    )
    app.title = "Prosperity Quant Analyzer"
    app.index_string = _index_html()
    app.layout = build_layout()
    register_callbacks()
    return app


def main() -> None:
    app = create_app()
    host = os.getenv("PROSPERITY_ANALYZER_HOST", "127.0.0.1")
    port = int(os.getenv("PROSPERITY_ANALYZER_PORT", "8060"))
    debug = os.getenv("PROSPERITY_ANALYZER_DEBUG", "1") == "1"
    app.run(host=host, port=port, debug=debug)


def _index_html() -> str:
    return """<!DOCTYPE html>
<html>
<head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    {%css%}
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        html, body { background: #0d1117; color: #e6edf3; font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; }
        ::-webkit-scrollbar { width: 8px; height: 8px; }
        ::-webkit-scrollbar-track { background: #161b22; }
        ::-webkit-scrollbar-thumb { background: #30363d; border-radius: 4px; }
        ::-webkit-scrollbar-thumb:hover { background: #484f58; }

        /* Dash dropdown dark overrides */
        .dark-dropdown .Select-control,
        .Select-control {
            background-color: #1c2333 !important;
            border: 1px solid #30363d !important;
            border-radius: 6px !important;
            color: #e6edf3 !important;
        }
        .Select-menu-outer {
            background-color: #1c2333 !important;
            border: 1px solid #30363d !important;
            border-radius: 6px !important;
        }
        .Select-option {
            background-color: #1c2333 !important;
            color: #e6edf3 !important;
        }
        .Select-option.is-focused {
            background-color: rgba(0,212,170,0.15) !important;
        }
        .Select-value-label,
        .Select-placeholder {
            color: #8b949e !important;
        }
        .Select-input > input {
            color: #e6edf3 !important;
        }
        .Select-arrow-zone .Select-arrow {
            border-color: #8b949e transparent transparent !important;
        }
        .Select.is-focused > .Select-control {
            border-color: #00d4aa !important;
            box-shadow: 0 0 0 1px rgba(0,212,170,0.2) !important;
        }
        .Select-clear-zone { color: #8b949e !important; }

        .dash-spreadsheet-container .dash-spreadsheet-inner th,
        .dash-spreadsheet-container .dash-spreadsheet-inner td {
            border-color: #30363d !important;
        }

        .dash-table-container .previous-next-container .page-number {
            color: #e6edf3 !important;
        }
        .dash-table-container .previous-next-container button {
            color: #e6edf3 !important;
            background: #161b22 !important;
            border: 1px solid #30363d !important;
        }

        ._dash-loading { background: #0d1117 !important; }
        .dash-spinner { color: #00d4aa !important; }
    </style>
</head>
<body>
    {%app_entry%}
    <footer>
        {%config%}
        {%scripts%}
        {%renderer%}
    </footer>
</body>
</html>"""


def _patch_metadata_version_lookup() -> None:
    try:
        from importlib import metadata as std_metadata
    except Exception:
        std_metadata = None

    try:
        import importlib_metadata as backport_metadata
    except Exception:
        backport_metadata = None

    def _safe_factory(fn):
        def _safe_version(name: str):
            try:
                version = fn(name)
                if version is not None:
                    return version
            except Exception:
                pass
            if name.lower() == "plotly":
                try:
                    import plotly
                    return getattr(plotly, "__version__", "0")
                except Exception:
                    return "0"
            return "0"
        return _safe_version

    if std_metadata is not None:
        std_metadata.version = _safe_factory(std_metadata.version)
    if backport_metadata is not None:
        backport_metadata.version = _safe_factory(backport_metadata.version)


def _force_plotly_json_engine() -> None:
    os.environ["PLOTLY_JSON_ENGINE"] = "json"
    try:
        import plotly.io as pio
        pio.json.config.default_engine = "json"
    except Exception:
        pass


if __name__ == "__main__":
    main()
