"""Shared benchmark report kit for Notes model performance notebooks."""
from pathlib import Path

from .charts import (
    PALETTE,
    build_chart_config,
    compute_ratio_series,
    configure_matplotlib,
    namespace_svg_ids,
    normalize_series,
    render_interactive_chart,
)
from .tables import (
    escape_attr,
    escape_json_for_script,
    format_pct,
    render_table,
    write_csv_rows,
)

ASSETS_DIR = Path(__file__).resolve().parent / 'assets'


def load_shared_css():
    """Return shared interactive chart and table CSS for inline embedding."""
    return (ASSETS_DIR / 'interactive_charts.css').read_text(encoding='utf-8')


def load_shared_js():
    """Return shared interactive SVG chart JS for inline embedding."""
    return (ASSETS_DIR / 'interactive_charts.js').read_text(encoding='utf-8')


__all__ = [
    'ASSETS_DIR',
    'PALETTE',
    'build_chart_config',
    'compute_ratio_series',
    'configure_matplotlib',
    'escape_attr',
    'escape_json_for_script',
    'format_pct',
    'load_shared_css',
    'load_shared_js',
    'namespace_svg_ids',
    'normalize_series',
    'render_interactive_chart',
    'render_table',
    'write_csv_rows',
]
