"""Reusable HTML table and CSV helpers for Notes benchmark reports."""
import csv
import html
from pathlib import Path


def render_table(headers, rows, caption):
    """Render an accessible horizontal-scrolling HTML table with a sticky first column."""
    head = ''.join(f'<th scope="col">{h}</th>' for h in headers)
    body = ''.join(
        '<tr>' + ''.join(f'<td>{v}</td>' for v in row) + '</tr>'
        for row in rows
    )
    return (
        f'<div class="table-scroll" tabindex="0"><table><caption>{caption}</caption>'
        f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    )


def write_csv_rows(path, rows, fieldnames=None):
    """Write a list of dict rows to CSV with deterministic field order."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        if not fieldnames:
            raise ValueError('fieldnames is required when writing empty CSV rows')
        cols = list(fieldnames)
    else:
        cols = list(fieldnames) if fieldnames else list(rows[0].keys())
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)


def escape_json_for_script(payload):
    """Serialize JSON safely for inline <script type="application/json"> tags."""
    import json
    return json.dumps(payload, ensure_ascii=False).replace('<', '\\u003c')


def format_pct(value, *, digits=2):
    """Format a signed percentage delta, returning an em-dash for None."""
    if value is None:
        return '—'
    return f'{value:+.{digits}f}%'


def escape_attr(text):
    """Escape text for HTML attribute values."""
    return html.escape(str(text), quote=True)
