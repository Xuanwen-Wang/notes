"""Shared interactive SVG + static Matplotlib chart builder for Notes reports."""
import html
import io
import math
from pathlib import Path
import re

from .tables import escape_json_for_script

PALETTE = {
    'zeus': '#2364d2',
    'zeus_ep4': '#2364d2',
    'zeus_ep4_rep3': '#5b8ff9',
    'zeus_ep8': '#d95f02',
    'h200': '#0d8d7b',
    'router': '#2364d2',
    'routed': '#d85b43',
    'shared': '#7856ad',
    'reduce': '#0d8d7b',
    'router_shared': '#7856ad',
    'ep4_router_shared': '#7856ad',
    'ep4_routed': '#2364d2',
    'ep4_reduce': '#0d8d7b',
    'ep8_router_shared': '#b07cd8',
    'ep8_routed': '#d95f02',
    'ep8_reduce': '#e09f3e',
    'reference': '#8492a6',
    'previous': '#8492a6',
    'linear': '#8695a7',
}


def configure_matplotlib(hashsalt='notes-benchmark-report', font_family='Noto Sans CJK JP'):
    """Apply unified Notes typography and deterministic SVG settings to Matplotlib."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        'font.family': font_family,
        'font.size': 11,
        'axes.spines.top': False,
        'axes.spines.right': False,
        'axes.edgecolor': '#b9c7d7',
        'text.color': '#172b48',
        'axes.labelcolor': '#49617c',
        'xtick.color': '#49617c',
        'ytick.color': '#49617c',
        'svg.fonttype': 'none',
        'svg.hashsalt': hashsalt,
    })
    return matplotlib, plt


def namespace_svg_ids(svg, prefix, title):
    """Prefix all internal SVG IDs so multiple inline charts coexist safely in one HTML."""
    svg = svg[svg.index('<svg'):]
    ids = re.findall(r'id="([^"]+)"', svg)
    for value in sorted(set(ids), key=len, reverse=True):
        svg = svg.replace(f'id="{value}"', f'id="{prefix}-{value}"')
        svg = svg.replace(f'#{value})', f'#{prefix}-{value})').replace(f'"#{value}"', f'"#{prefix}-{value}"')
    svg = svg.replace('<svg ', f'<svg role="img" aria-label="{html.escape(title)}" ', 1)
    return '\n'.join(line.rstrip() for line in svg.splitlines()) + '\n'


def normalize_series(lines, palette=None):
    """Normalize (key, label, xs, ys) tuples or rich dicts into a uniform series list."""
    colors = dict(PALETTE)
    if palette:
        colors.update(palette)
    result = []
    for item in lines:
        if isinstance(item, dict):
            key = item['key']
            default_dashed = key in ('reference', 'previous', 'linear')
            entry = dict(
                key=key,
                label=item['label'],
                x=list(item['x']),
                y=list(item['y']),
                color=item.get('color', colors.get(key, '#2364d2')),
                dashed=bool(item.get('dashed', default_dashed)),
                labelPoints=bool(item.get('labelPoints', item.get('label_points', not default_dashed))),
            )
            if item.get('note'):
                entry['note'] = item['note']
        else:
            key, label, xs, ys = item
            default_dashed = key in ('reference', 'previous', 'linear')
            entry = dict(
                key=key,
                label=label,
                x=list(xs),
                y=list(ys),
                color=colors.get(key, '#2364d2'),
                dashed=default_dashed,
                labelPoints=not default_dashed,
            )
        assert len(entry['x']) == len(entry['y']) and entry['x'], f'Invalid series {entry["key"]}'
        assert all(math.isfinite(v) for v in entry['y']), f'Non-finite y in {entry["key"]}'
        result.append(entry)
    return result


def compute_ratio_series(series_list, ratio_spec):
    """Validate and compute exact element-wise ratios from full-precision source series."""
    if isinstance(ratio_spec, (tuple, list)):
        num_key, den_key = ratio_spec
        cfg = dict(numerator=num_key, denominator=den_key)
    else:
        cfg = dict(ratio_spec)
        num_key, den_key = cfg['numerator'], cfg['denominator']
    by_key = {s['key']: s for s in series_list}
    num, den = by_key[num_key], by_key[den_key]
    assert num['x'] == den['x'], 'Ratio series must share identical X points'
    assert all(math.isfinite(y) and y >= 0 for y in num['y'])
    assert all(math.isfinite(y) and y > 0 for y in den['y'])
    ratios = [n / d for n, d in zip(num['y'], den['y'])]
    cfg.setdefault('label', f'{num["label"]} / {den["label"]}')
    cfg.setdefault('aboveColor', num['color'])
    cfg.setdefault('belowColor', den['color'])
    cfg.setdefault('compareSubject', den['label'])
    cfg.setdefault('baselineLabel', '1× · 吞吐持平')
    cfg.setdefault('legendHint', f'虚线 1×：持平    ≥ 1×：{num["label"]} 较高    < 1×：{den["label"]} 较高')
    return cfg, num['x'], ratios


def build_chart_config(series_list, *, title, ylabel, initial_x=None, labels=False,
                       zero_baseline=True, initial_visible=None, band=None,
                       ratio_cfg=None, x_axis=None, regime_split=None):
    """Build the JSON payload consumed by shared interactive_charts.js."""
    xs = series_list[0]['x']
    x_cfg = dict(
        label='req/card',
        selectLabel='req/card ',
        readoutPrefix='req/card ',
    )
    if x_axis:
        x_cfg.update(x_axis)
    config = dict(
        title=title,
        unit=ylabel,
        series=series_list,
        labels=bool(labels),
        initialX=xs[0] if initial_x is None else initial_x,
        xAxis=x_cfg,
    )
    if band is not None:
        config['band'] = band
    if ratio_cfg is not None:
        config['ratio'] = ratio_cfg
    if not zero_baseline:
        config['zeroBaseline'] = False
    if initial_visible is not None:
        assert set(initial_visible) <= {s['key'] for s in series_list}
        config['initialVisible'] = list(initial_visible)
    if regime_split is not None:
        config['regimeSplit'] = dict(regime_split)
    return config


def render_interactive_chart(
    name,
    lines,
    ylabel,
    title,
    *,
    assets_dir,
    kicker,
    footer_html,
    x_axis=None,
    top_axis=None,
    band=None,
    linear_ref=None,
    labels=False,
    initial_x=None,
    initial_visible=None,
    zero_baseline=True,
    ratio=None,
    regime_split=None,
    palette=None,
    hashsalt='notes-benchmark-report',
    software_tag='Notes benchmark report builder',
    download_prefix='assets',
):
    """Generate static PNG + SVG assets via Matplotlib and wrap them in an interactive figure."""
    matplotlib, plt = configure_matplotlib(hashsalt=hashsalt)
    series_list = normalize_series(lines, palette=palette)
    if linear_ref is not None:
        ref_label = linear_ref.get('label', '线性参考')
        ref_base = linear_ref.get('base', series_list[0]['x'][0])
        xs0 = series_list[0]['x']
        series_list.append(dict(
            key='linear',
            label=ref_label,
            x=list(xs0),
            y=[x / ref_base for x in xs0],
            color=PALETTE['linear'],
            dashed=True,
            labelPoints=False,
        ))
    ratio_cfg = None
    ratios = None
    ratio_xs = None
    if ratio is not None:
        ratio_cfg, ratio_xs, ratios = compute_ratio_series(series_list, ratio)
        fig, (ax, ratio_ax) = plt.subplots(
            2, 1, figsize=(12.6, 8.2), sharex=True,
            height_ratios=[2.45, 1], layout='constrained',
        )
    else:
        fig, ax = plt.subplots(figsize=(12.6, 5.5), layout='constrained')
        ratio_ax = None

    fig.patch.set_facecolor('#ffffff')
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='#e3eaf2', linewidth=0.8)
    ax.set_title(title, loc='left', fontsize=14, pad=42 if top_axis else 28, weight='bold')

    xs = series_list[0]['x']
    labeled_series = [s for s in series_list if s.get('labelPoints', not s['dashed'])]
    y_all = [y for s in series_list for y in s['y']]
    y_min_val = min(y_all) if y_all else 0.0
    y_max_val = max(y_all) if y_all else 1.0
    y_span = max(y_max_val - y_min_val, 1e-9)
    for s in series_list:
        ax.plot(
            s['x'], s['y'], color=s['color'],
            linewidth=1.8 if s['dashed'] else 2.6,
            marker='o', markersize=4.5 if s['dashed'] else 5.2,
            markerfacecolor='white', markeredgewidth=1.8,
            label=s['label'],
            linestyle='--' if s['dashed'] else '-',
        )
        if labels and s.get('labelPoints', not s['dashed']):
            for idx, (x, y) in enumerate(zip(s['x'], s['y'])):
                # Compare against other labeled curves so tiny auxiliary-line
                # offsets (e.g. 3-pt vs 49-pt overlay) never flip top curves downward.
                peers = [p['y'][idx] for p in labeled_series if p['key'] != s['key']]
                above_peers = [py for py in peers if py > y]
                below_peers = [py for py in peers if py < y]
                if not above_peers:
                    offset_y = 10
                elif not below_peers:
                    offset_y = -17
                else:
                    gap_above = min(above_peers) - y
                    gap_below = y - max(below_peers)
                    offset_y = 10 if gap_above >= gap_below else -17
                ax.annotate(
                    f'{y:,.1f}', (x, y), xytext=(0, offset_y),
                    textcoords='offset points', ha='center', fontsize=8.2,
                    color=s['color'],
                    bbox=dict(facecolor='#ffffff', edgecolor='none', alpha=0.82, pad=0.4),
                )

    if band is not None:
        ax.fill_between(*band, color=PALETTE['h200'], alpha=0.1, linewidth=0, label='输入间 P10–P90')

    x_step = xs[1] - xs[0] if len(xs) > 1 else 2
    ax.set_xticks(xs)
    ax.set_xlim(xs[0] - x_step * 0.65, xs[-1] + x_step * 0.65)
    ax.margins(y=0.30 if (labels and ratio_ax is not None) else (0.22 if labels else 0.16))
    if zero_baseline:
        ax.set_ylim(bottom=0)
    elif y_min_val >= 0:
        # Non-negative metrics (throughput, latency, ratios) must not expose negative Y space.
        ax.set_ylim(bottom=max(0.0, ax.get_ylim()[0]))
    ax.set_ylabel(ylabel)

    x_label = (x_axis or {}).get('label', 'req/card')
    if ratio_ax is None:
        ax.set_xlabel(x_label, labelpad=10)

    if top_axis is not None:
        top = ax.secondary_xaxis('top', functions=top_axis['functions'])
        if 'ticks' in top_axis:
            top.set_xticks(top_axis['ticks'])
        top.set_xlabel(top_axis['label'], labelpad=8, fontsize=10)
        top.spines['top'].set_visible(False)

    if regime_split is not None:
        sx = regime_split['x']
        ax.axvline(sx, color='#94a3b8', linestyle=':', linewidth=1.4, zorder=2)
        ax.axvspan(sx, xs[-1] + x_step * 0.65, color='#fff7ed', alpha=0.45, zorder=0)
        y_low, y_top = ax.get_ylim()
        # Keep regime labels below the top-inside legend when a ratio panel is present.
        label_y = (y_low + (y_top - y_low) * 0.05) if ratio_ax is not None else (y_low + (y_top - y_low) * 0.96)
        label_va = 'bottom' if ratio_ax is not None else 'top'
        if regime_split.get('leftLabel'):
            ax.text(sx - x_step * 0.25, label_y, regime_split['leftLabel'],
                    ha='right', va=label_va, fontsize=8.5, color='#64748b')
        if regime_split.get('rightLabel'):
            ax.text(sx + x_step * 0.25, label_y, regime_split['rightLabel'],
                    ha='left', va=label_va, fontsize=8.5, color='#9a3412')

    ax.legend(
        loc='upper left',
        bbox_to_anchor=(0, 1.01 if ratio_ax is not None else -0.18),
        ncol=min(len(series_list) + int(band is not None), 4),
        frameon=False, fontsize=9,
    )

    if ratio_ax is not None:
        ratio_ax.set_facecolor('#f7faff')
        ratio_ax.set_axisbelow(True)
        ratio_ax.grid(axis='y', color='#e3eaf2', linewidth=0.8)
        if regime_split is not None:
            ratio_ax.axvline(regime_split['x'], color='#94a3b8', linestyle=':', linewidth=1.3, zorder=2)
            ratio_ax.axvspan(regime_split['x'], xs[-1] + x_step * 0.65, color='#fff7ed', alpha=0.35, zorder=0)
        bar_colors = [
            ratio_cfg['aboveColor'] if y >= 1 else ratio_cfg['belowColor']
            for y in ratios
        ]
        ratio_ymax = max(1.05, max(ratios)) * 1.22
        ratio_ax.bar(ratio_xs, ratios, width=x_step * 0.55, color=bar_colors, alpha=0.84, zorder=3)
        for x, y, col in zip(ratio_xs, ratios, bar_colors):
            if labels:
                # Place labels inside the top edge of near-1x sub-parity bars so
                # text never crosses the 1x horizontal parity dashed line.
                near_parity_below = 0.80 <= y < 1.0 and (1.0 - y) < ratio_ymax * 0.15
                if near_parity_below:
                    ratio_ax.annotate(
                        f'{y:.2f}×', (x, y), xytext=(0, -4), textcoords='offset points',
                        ha='center', va='top', fontsize=8.3, color='#ffffff', weight='bold',
                        zorder=5,
                    )
                else:
                    ratio_ax.annotate(
                        f'{y:.2f}×', (x, y), xytext=(0, 5), textcoords='offset points',
                        ha='center', fontsize=8.5, color=col,
                        bbox=dict(facecolor='#f7faff', edgecolor='none', pad=0.3), zorder=5,
                    )
        ratio_ax.axhline(1, color='#687c95', linestyle=(0, (4, 4)), linewidth=1.2, zorder=4)
        ratio_ax.set_ylim(0, ratio_ymax)
        ratio_ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda y, _: f'{y:g}×'))
        ratio_ax.set_ylabel('吞吐比值（倍）')
        ratio_ax.set_title(f'{ratio_cfg["label"]} · 吞吐比值', loc='left', fontsize=12, pad=14, weight='bold')
        ratio_ax.text(1, 1.08, ratio_cfg['legendHint'],
                      transform=ratio_ax.transAxes, ha='right', fontsize=8.8, color='#687c95')
        ratio_ax.set_xlabel(f'{x_label} · 上下图共用横轴', labelpad=10)

    assets = Path(assets_dir)
    assets.mkdir(parents=True, exist_ok=True)
    fig.savefig(assets / f'{name}.png', dpi=180, metadata={'Software': software_tag})
    buffer = io.StringIO()
    fig.savefig(buffer, format='svg', metadata={'Date': None})
    svg = namespace_svg_ids(buffer.getvalue(), name, title)
    (assets / f'{name}.svg').write_text(svg, encoding='utf-8')
    plt.close(fig)

    config = build_chart_config(
        series_list,
        title=title,
        ylabel=ylabel,
        initial_x=initial_x,
        labels=labels,
        zero_baseline=zero_baseline,
        initial_visible=initial_visible,
        band=band,
        ratio_cfg=ratio_cfg,
        x_axis=x_axis,
        regime_split=regime_split,
    )
    payload = escape_json_for_script(config)
    return (
        f'<figure class="interactive-chart" id="chart-{name}"><figcaption><div>'
        f'<span class="chart-kicker">{html.escape(kicker)}</span>'
        f'<h3>{html.escape(title)}</h3></div>'
        f'<span class="chart-unit">{html.escape(ylabel)}</span></figcaption>'
        '<div class="chart-controls"></div><div class="chart-frame">' + svg + '</div>'
        '<div class="chart-readout"></div><div class="chart-footer">'
        f'<span>{footer_html}</span>'
        f'<span><a href="{download_prefix}/{name}.png" download>完整图 PNG</a>'
        f'<a href="{download_prefix}/{name}.svg" download>完整图 SVG</a></span></div>'
        f'<script type="application/json" class="chart-config">{payload}</script></figure>'
    )
