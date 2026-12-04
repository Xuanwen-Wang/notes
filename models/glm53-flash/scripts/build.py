"""Build the portable GLM-5.3-Flash MoE throughput HTML report using shared scripts.benchmark_report."""
import html
import json
import math
from pathlib import Path
import sys

from sampling_policy import INCLUDED_STEPS, write_csv
import dp16_report

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(REPO))
from scripts.benchmark_report import (  # noqa: E402
    load_shared_css,
    load_shared_js,
    render_interactive_chart,
    render_table,
)
from scripts.site_utils import write_article  # noqa: E402

REQS = list(range(4, 33, 2))
REGIME_SPLIT = dict(
    x=17,
    leftLabel='R≤16：单组真实捕获 (≤128)',
    rightLabel='R≥18：双组真实捕获拼接 (144–256)',
)
REGIME_BY_REQ = {str(r): ('单组捕获 (≤128)' if r <= 16 else '双组拼接 (144–256)') for r in REQS}
REQ_X_AXIS = dict(
    label='req/card（每卡请求数，步长 2）',
    selectLabel='req/card ',
    readoutPrefix='req/card ',
    secondaryMeta=[
        dict(label='4卡 BS', scale=4),
        dict(label='8卡 BS', scale=8),
        dict(label='8卡输入口径', byX=REGIME_BY_REQ),
    ],
)
TOP_AXIS_4C_8C = dict(
    functions=(lambda x: x * 8, lambda x: x / 8),
    ticks=[r * 8 for r in REQS],
    label='8卡总 BS = 8 × req/card（4卡总 BS = 4 × req/card，为上轴一半）',
)


def _chart(name, lines, ylabel, title, *, kicker, footer_html, **kwargs):
    return render_interactive_chart(
        name,
        lines,
        ylabel,
        title,
        assets_dir=ROOT / 'assets',
        kicker=kicker,
        footer_html=footer_html,
        x_axis=REQ_X_AXIS,
        top_axis=TOP_AXIS_4C_8C,
        regime_split=REGIME_SPLIT,
        hashsalt='glm53-moe-benchmark',
        software_tag='GLM53 benchmark builder (shared benchmark_report)',
        **kwargs,
    )


def build():
    d = json.loads((ROOT / 'data/benchmark.json').read_text(encoding='utf-8'))
    assert d['schema_version'] == 2, 'Re-export with the current sampling policy before publishing'
    policy = d['protocol']['sampling_policy']
    assert policy['excluded_steps'] == [1] and policy['included_steps'] == list(INCLUDED_STEPS)
    assert d['h200']['pairs'] == d['zeus_population']['pairs'] == 49
    assert d['protocol']['pair'] == dict(group='train00', step=17)

    ep8_21 = json.loads((ROOT / 'data/ep8-b1-21-summary.json').read_text(encoding='utf-8'))
    assert ep8_21['cards'] == 8 and ep8_21['world_size'] == 32 and ep8_21['layers'] == 42
    assert [r['req_per_card'] for r in ep8_21['rows']] == REQS
    for r in ep8_21['rows']:
        assert math.isclose(r['tokens_s_card'], r['req_per_card'] * 400e6 / r['cycles'], rel_tol=1e-12)
    assert ep8_21['pairs'] == 21 and ep8_21['cases'] == 423360

    h, kz = d['h200']['rows'], d['zeus_population']['rows']
    assert d['zeus_population']['complete']
    bs_4c = [r * 4 for r in REQS]
    assert [r['batch_size'] for r in h] == [r['batch_size'] for r in kz] == bs_4c
    for r in kz:
        assert math.isclose(r['tokens_s_card'], r['batch_size'] * 1e8 / r['cycles'], rel_tol=1e-12)

    ep4_21 = dp16_report.load_ep4_matched21_baseline(ROOT / 'data')
    assert [r['req_per_card'] for r in ep4_21] == REQS

    f = d['zeus_population']
    dp16 = d['protocol']['flow'] == 'owner_router_shared_dp16_fp8_transport'
    assert dp16, 'Current GLM-5.3-Flash page expects DP16 EP4 baseline'

    # 1. Main throughput comparison on unified req/card X-axis (4-card EP4 vs 8-card EP8 vs 4-card H200)
    population_lines = [
        ('zeus_ep4', '4卡 Zeus EP4 (49点)', REQS, [r['tokens_s_card'] for r in kz]),
        ('zeus_ep8', '8卡 Zeus EP8 (21对)', REQS, [r['tokens_s_card'] for r in ep8_21['rows']]),
        ('h200', '4卡 H200 EP4 (49点)', REQS, [r['tokens_s_card'] for r in h]),
        dict(key='zeus_ep4_21', label='4卡 Zeus EP4 (同21点)', x=REQS,
             y=[r['tokens_s_card'] for r in ep4_21], dashed=True, labelPoints=False),
    ]
    population_chart = _chart(
        'population-comparison',
        population_lines,
        'tokens/s/card',
        '同 req/card 下 4卡 Zeus EP4、8卡 Zeus EP8 与 4卡 H200 计算吞吐对比',
        kicker='4-CARD EP4 (49 PT) VS 8-CARD EP8 (21 PAIRS) VS 4-CARD H200 · 42 MoE LAYERS · COMPUTE-ONLY',
        footer_html=(
            '横轴：每卡请求数 req/card（4–32，步长 2；4卡 BS = 4×R，8卡 BS = 8×R）<br>'
            '纵轴：单卡计算吞吐 tokens/s/card（未计通信与专家负载均衡）；附图为同 21 点口径 8卡 EP8 / 4卡 EP4 吞吐比值<br>'
            '数据口径：4卡 EP4 与 4卡 H200 为 49 点单组冻结捕获（BS16–128）；8卡 EP8 为 21 对不重叠真实采样（R≤16 复用单组捕获，R≥18 双组拼接至 BS256，423,360 case）'
        ),
        labels=True,
        initial_x=32,
        initial_visible=('zeus_ep4', 'zeus_ep8', 'h200'),
        ratio=dict(
            numerator='zeus_ep8',
            denominator='zeus_ep4_21',
            label='8卡 Zeus EP8 / 4卡 Zeus EP4（同 21 点）',
            compareSubject='4卡 Zeus EP4 (同 21 点)',
            aboveColor='#d95f02',
            belowColor='#2364d2',
            legendHint='虚线 1×：持平    橙 ≥ 1×：8卡 EP8 较高    蓝 < 1×：4卡 EP4 较高（同 21 点口径）',
        ),
    )

    ep4_ep8_overview, ep4_ep8_stages = dp16_report.ep4_ep8_tables(h, kz, ep4_21, ep8_21, render_table)
    ep8_findings = dp16_report.ep8_findings_html(ep8_21, ep4_21)

    population_table = render_table(
        ['req/card', '4卡总 BS', '4卡 H200 · ms', '4卡 H200 · tokens/s/card', '4卡 EP4 · ms', '4卡 EP4 · tokens/s/card'],
        [[r['batch_size'] // 4, r['batch_size'], f"{r['mean_ms']:.4f}", f"{r['tokens_s_card']:.1f}",
          f"{z['milliseconds']:.4f}", f"{z['tokens_s_card']:.1f}"] for r, z in zip(h, kz)],
        '行：req/card 与 4卡总 batch；列：49 点下 4卡 H200 与 4卡 Zeus EP4 42 层平均耗时（ms）与单卡吞吐。',
    )
    distribution = render_table(
        ['req/card', '4卡总 BS', '4卡 H200 · P10–P90', '4卡 EP4 · P10–P90', '4卡 EP4 · 平均 cycles', '4卡 H200 · 活跃专家/层'],
        [[r['batch_size'] // 4, r['batch_size'], f"{r['p10']:.1f}–{r['p90']:.1f}", f"{z['p10']:.1f}–{z['p90']:.1f}",
          f"{z['cycles']:,.1f}", f"{r['mean_active_experts']:.1f}"] for r, z in zip(h, kz)],
        '行：req/card 与 4卡总 batch；P10–P90 单位为 tokens/s/card，来自 49 点分布；cycles 为完整 42 层平均周期。',
    )
    selection_table = render_table(
        ['平台', 'train 选择 req/card（4卡总 BS）', 'validation · tokens/s/card', 'test · tokens/s/card'],
        [[lbl, f"{obj['selected_batch_size'] // 4}（BS{obj['selected_batch_size']}）",
          f"{obj['holdout']['validation']:.2f}", f"{obj['holdout']['test']:.2f}"]
         for lbl, obj in [('4卡 H200 EP4', d['h200']['selection']), ('4卡 Zeus EP4', f)]],
        '行：49 点全量平台；列：只用 train 选择的档位，以及该档在 validation / test 上的单卡吞吐。',
    )

    # 2. Per-stage kernel throughput, latency, relative growth, and per-token cost (EP4 + EP8)
    stages = dp16_report.STAGES
    label = dp16_report.label
    hz = d['protocol']['frequency_mhz'] * 1e6
    cards = d['protocol']['cards']
    ep4_stage_rates = {s: [r['batch_size'] * hz / (r['stages'][s] * cards) for r in kz] for s in stages}
    ep8_stage_rates = {s: [r['stage_rates'][s] for r in ep8_21['rows']] for s in stages}

    throughput_rows, peak_rows, throughput_export = [], [], []
    for i, row in enumerate(kz):
        req = REQS[i]
        cells = [req, row['batch_size'], req * 8]
        for stage in stages:
            value = ep4_stage_rates[stage][i]
            delta = (value / ep4_stage_rates[stage][i - 1] - 1) * 100 if i else None
            v8 = ep8_stage_rates[stage][i]
            cells.extend([f'{value:,.1f}', f'{v8:,.1f}', f'{(v8 / value - 1) * 100:+.1f}%'])
            throughput_export.append(dict(
                batch_size=row['batch_size'],
                batch_per_card=row['batch_size'] / cards,
                kernel=stage,
                mean_42_layer_cycles=row['stages'][stage],
                mean_42_layer_ms=row['stages'][stage] / hz * 1000,
                tokens_s_card=value,
                previous_batch_size=kz[i - 1]['batch_size'] if i else '',
                change_vs_previous_pct=delta if delta is not None else '',
                cards=cards,
                frequency_mhz=d['protocol']['frequency_mhz'],
                source_commit=f['source_commit'],
            ))
        throughput_rows.append(cells)

    for topo_name, rates_map, bs_mult in (('4卡 EP4 (49点)', ep4_stage_rates, 4), ('8卡 EP8 (21对)', ep8_stage_rates, 8)):
        for stage in stages:
            values = rates_map[stage]
            peak = max(range(len(REQS)), key=lambda i: values[i])
            worst = min(range(1, len(REQS)), key=lambda i: values[i] / values[i - 1])
            peak_rows.append([
                f'{topo_name} · {label(stage)}',
                f'R={REQS[peak]}（BS{REQS[peak]*bs_mult}）· {values[peak]:,.1f}',
                f'{values[-1]:,.1f}',
                f'{(values[-1] / values[peak] - 1) * 100:+.2f}%',
                f'R={REQS[worst - 1]} → R={REQS[worst]} · {(values[worst] / values[worst - 1] - 1) * 100:+.2f}%',
            ])
    write_csv(ROOT / 'data/kernel-throughput.csv', throughput_export)

    stage_kicker = '4-CARD EP4 (49 PT) VS 8-CARD EP8 (21 PAIRS) · PER-STAGE INDEPENDENT MAX RANK · 42 MoE LAYERS'
    stage_footer_base = (
        '横轴：每卡请求数 req/card（4–32，步长 2；4卡 BS = 4×R，8卡 BS = 8×R）<br>'
        '统计范围：4卡 EP4 为 49 点均值，8卡 EP8 为 21 对不重叠真实采样均值（R≤16 单组捕获，R≥18 双组拼接）；逐阶段独立取最慢 rank'
    )
    matched_stage_kicker = '4-CARD EP4 VS 8-CARD EP8 · MATCHED 21 PAIRS (3 SPLITS × 7 STEPS) · PER-STAGE INDEPENDENT MAX RANK · 42 MoE LAYERS'
    matched_stage_footer_base = (
        '横轴：每卡请求数 req/card（4–32，步长 2；4卡 BS = 4×R，8卡 BS = 8×R）<br>'
        '统计范围：4卡 EP4 与 8卡 EP8 均取同 21 点均值（train00 / validation00 / test00 × 7 步；8卡 EP8 在 R≥18 拼接对应 +01 组）；逐阶段独立取最慢 rank'
    )

    throughput = _chart(
        'kernel-throughput',
        [
            ('ep4_router_shared', '4卡 EP4 · Router + Shared', REQS, ep4_stage_rates['router_shared']),
            ('ep4_routed', '4卡 EP4 · Routed', REQS, ep4_stage_rates['routed']),
            ('ep4_reduce', '4卡 EP4 · Reduce', REQS, ep4_stage_rates['reduce']),
            dict(key='ep8_router_shared', label='8卡 EP8 · Router + Shared', x=REQS, y=ep8_stage_rates['router_shared'], dashed=True),
            dict(key='ep8_routed', label='8卡 EP8 · Routed', x=REQS, y=ep8_stage_rates['routed'], dashed=True),
            dict(key='ep8_reduce', label='8卡 EP8 · Reduce', x=REQS, y=ep8_stage_rates['reduce'], dashed=True),
        ],
        'tokens/s/card（阶段等效）',
        '各 kernel 阶段等效吞吐：4卡 EP4 vs 8卡 EP8',
        kicker=stage_kicker,
        footer_html=stage_footer_base + '<br>纵轴：req/card × 400,000,000 ÷ 该阶段 42 层平均 cycles',
        initial_x=32,
        initial_visible=('ep4_routed', 'ep8_routed', 'ep4_reduce', 'ep8_reduce'),
        zero_baseline=True,
    )
    throughput += (
        '<p class="reading-note">口径：<code>req/card × 400,000,000 ÷ 该阶段 42 层平均 cycles</code>（等价于 4卡 <code>4R×f÷c÷4</code> 与 8卡 <code>8R×f÷c÷8</code>）。'
        '默认显示瓶颈阶段 Routed 与 Reduce 的 4卡 EP4 / 8卡 EP8 对照（纵轴从 0 开始以保留阶段间绝对比例），可在图例一键勾选 Router + Shared，或点「只看」并取消「纵轴从 0 开始」放大单阶段起伏。</p>'
        '<div class="note">单阶段等效吞吐仅用于定位扩展性瓶颈，各阶段吞吐不能直接相加，亦不代表端到端流水线容量。</div>'
    )
    throughput += render_table(
        ['拓扑 · 阶段', '扫描峰值 · req/card / tokens/s/card', 'R=32 · tokens/s/card', 'R=32 相对峰值', '最大相邻档回落'],
        peak_rows,
        '行：4卡 EP4（49点）与 8卡 EP8（21对）的三个阶段；列：扫描峰值、R=32 等效吞吐、相对峰值变化及最大相邻回落。',
    )
    throughput += '<details class="data-details"><summary>查看 15 档 4卡 EP4 vs 8卡 EP8 阶段等效吞吐与耗时明细</summary>' + ep4_ep8_stages + render_table(
        ['req/card', '4卡 BS', '8卡 BS'] + [col for s in stages for col in (label(s) + ' 4卡 EP4', label(s) + ' 8卡 EP8', '8卡 vs 4卡')],
        throughput_rows,
        '行：req/card；每阶段三列：4卡 EP4（49点）与 8卡 EP8（21对）的阶段等效 tokens/s/card 及相对差异。',
    ) + '</details>'

    ep4_us = {s: [r['stage_layer_us'][s] for r in ep4_21] for s in stages}
    ep8_us = {s: [r['stage_layer_us'][s] for r in ep8_21['rows']] for s in stages}
    absolute = _chart(
        'kernel-time',
        [
            ('ep4_router_shared', '4卡 EP4 (同21点) · Router + Shared', REQS, ep4_us['router_shared']),
            ('ep4_routed', '4卡 EP4 (同21点) · Routed', REQS, ep4_us['routed']),
            ('ep4_reduce', '4卡 EP4 (同21点) · Reduce', REQS, ep4_us['reduce']),
            dict(key='ep8_router_shared', label='8卡 EP8 (21对) · Router + Shared', x=REQS, y=ep8_us['router_shared'], dashed=True),
            dict(key='ep8_routed', label='8卡 EP8 (21对) · Routed', x=REQS, y=ep8_us['routed'], dashed=True),
            dict(key='ep8_reduce', label='8卡 EP8 (21对) · Reduce', x=REQS, y=ep8_us['reduce'], dashed=True),
        ],
        '平均每层耗时（μs）',
        '各阶段单层耗时对比（同 21 点 4卡 EP4 vs 8卡 EP8）· 耗时增量来自哪？',
        kicker='4-CARD EP4 VS 8-CARD EP8 · MATCHED 21 PAIRS · PER-LAYER LATENCY (μs)',
        footer_html=matched_stage_footer_base + '<br>纵轴：单层平均微秒数（42 层 cycles ÷ 42 ÷ 400）',
        initial_x=32,
    )

    ep4_growth = {s: [r['stages'][s] / ep4_21[0]['stages'][s] for r in ep4_21] for s in stages}
    ep8_growth = {s: [r['stages'][s] / ep8_21['rows'][0]['stages'][s] for r in ep8_21['rows']] for s in stages}
    growth = _chart(
        'kernel-growth',
        [
            ('ep4_routed', '4卡 EP4 (同21点) · Routed', REQS, ep4_growth['routed']),
            ('ep8_routed', '8卡 EP8 (21对) · Routed', REQS, ep8_growth['routed']),
            ('ep4_reduce', '4卡 EP4 (同21点) · Reduce', REQS, ep4_growth['reduce']),
            ('ep8_reduce', '8卡 EP8 (21对) · Reduce', REQS, ep8_growth['reduce']),
            dict(key='ep4_router_shared', label='4卡 EP4 (同21点) · Router + Shared', x=REQS, y=ep4_growth['router_shared'], dashed=True),
            dict(key='ep8_router_shared', label='8卡 EP8 (21对) · Router + Shared', x=REQS, y=ep8_growth['router_shared'], dashed=True),
        ],
        '周期增长倍数（R=4 基线 = 1）',
        '相对增长（以 req/card = 4 为 1）· 同 21 点 4卡 EP4 与 8卡 EP8 的扩展斜率',
        kicker=matched_stage_kicker,
        footer_html=matched_stage_footer_base + '<br>纵轴：当前 req/card 周期 ÷ R=4 周期；虚线为线性增长 R / 4',
        linear_ref=dict(label='线性增长参考 R / 4', base=4),
        initial_x=32,
        initial_visible=('ep4_routed', 'ep8_routed', 'ep4_reduce', 'ep8_reduce', 'linear'),
    )

    ep4_per_tok = {s: [r['stages'][s] / ep4_21[0]['stages'][s] / (r['req_per_card'] / 4) for r in ep4_21] for s in stages}
    ep8_per_tok = {s: [r['stages'][s] / ep8_21['rows'][0]['stages'][s] / (r['req_per_card'] / 4) for r in ep8_21['rows']] for s in stages}
    normalized = _chart(
        'kernel-per-token',
        [
            ('ep4_routed', '4卡 EP4 (同21点) · Routed', REQS, ep4_per_tok['routed']),
            ('ep8_routed', '8卡 EP8 (21对) · Routed', REQS, ep8_per_tok['routed']),
            ('ep4_reduce', '4卡 EP4 (同21点) · Reduce', REQS, ep4_per_tok['reduce']),
            ('ep8_reduce', '8卡 EP8 (21对) · Reduce', REQS, ep8_per_tok['reduce']),
            dict(key='ep4_router_shared', label='4卡 EP4 (同21点) · Router + Shared', x=REQS, y=ep4_per_tok['router_shared'], dashed=True),
            dict(key='ep8_router_shared', label='8卡 EP8 (21对) · Router + Shared', x=REQS, y=ep8_per_tok['router_shared'], dashed=True),
            dict(key='reference', label='R=4 单 token 成本 = 1', x=REQS, y=[1.0] * len(REQS), dashed=True),
        ],
        '单 token 周期比（R=4 = 1）',
        '单 token 成本（同 21 点 4卡 EP4 vs 8卡 EP8）· 随 req/card 增大是否持续摊薄？',
        kicker=matched_stage_kicker,
        footer_html=matched_stage_footer_base + '<br>纵轴：周期增长倍数 ÷ (req/card ÷ 4)；低于 1 表示每 token 周期成本下降',
        initial_x=32,
        initial_visible=('ep4_routed', 'ep8_routed', 'ep4_reduce', 'ep8_reduce', 'reference'),
    )

    ep4_21_by_req = {r['req_per_card']: r for r in ep4_21}
    r32_e8 = ep8_21['rows'][-1]
    r32_e4 = ep4_21_by_req[32]
    ep8_ratios = [r['tokens_s_card'] / ep4_21_by_req[r['req_per_card']]['tokens_s_card'] for r in ep8_21['rows']]
    r32_ratio = r32_e8['tokens_s_card'] / r32_e4['tokens_s_card']
    r32_gap_pct = (1.0 - r32_ratio) * 100.0
    r32_rtd_delta = (r32_e8['stage_layer_us']['routed'] / r32_e4['stage_layer_us']['routed'] - 1.0) * 100.0
    r32_red_delta = (r32_e8['stage_layer_us']['reduce'] / r32_e4['stage_layer_us']['reduce'] - 1.0) * 100.0

    kernel = (
        absolute
        + f'<p class="reading-note">上图按同 21 点直出 4卡 EP4 与 8卡 EP8 的三阶段单层耗时（μs/层）：<b>Router + Shared</b> 全 15 档与 4卡 EP4 持平或略快（<code>R=6/8</code> 快 0.20 μs/层，<code>R=10</code> 快 0.99 μs/层），'
        f'<b>Routed</b> 在 R=32 为 {r32_e8["stage_layer_us"]["routed"]:.2f} μs/层（较 4卡 EP4 的 {r32_e4["stage_layer_us"]["routed"]:.2f} μs/层仅多 {r32_rtd_delta:+.1f}%，对应无 EPLB 固定均分 <code>1.417×</code> 偏斜；32-rank 均值仅 207.23 μs/层），'
        f'<b>Reduce</b> 在 R=32 为 {r32_e8["stage_layer_us"]["reduce"]:.2f} μs/层（较 4卡 EP4 多 {r32_red_delta:+.1f}%，对应 2× 输出写回流量）。</p>'
        + growth
        + '<p class="reading-note">纵轴 = 当前 <code>req/card</code> 阶段周期 ÷ <code>R=4</code> 阶段周期；虚线 = <code>R / 4</code>。'
        '曲线低于虚线表示次线性扩展（摊薄权重开销）；8卡 EP8 Routed 在 R=4–32 全程与 4卡 EP4 保持平行的次线性扩展斜率。</p>'
        + normalized
        + f'<p class="reading-note">纵轴 = 周期增长倍数 ÷ batch 增长倍数。4卡 EP4 Routed 从 R=4 到 R=32 单 token 成本持续摊薄至 {ep4_per_tok["routed"][-1]:.2f}×，'
        f'8卡 EP8 Routed 同步单调摊薄至 <b>{ep8_per_tok["routed"][-1]:.2f}×</b>，带动 8卡 EP8 总体吞吐持续爬坡并在 R=32 达峰。</p>'
    )

    analysis = (
        f'结论汇总：严格保持奇偶均分专家（18 专家/core，无 EPLB）与同一冻结工具链下，8卡 Zeus EP8 全 21 对不重叠真实采样（423,360 case）'
        f'在 R=32 峰值达 <b>{r32_e8["tokens_s_card"]:,.1f} tokens/s/card</b>（P10–P90：{r32_e8["p10_tokens_s_card"]:,.1f}–{r32_e8["p90_tokens_s_card"]:,.1f}），'
        f'8卡 EP8 / 4卡 EP4（同 21 点）达 {min(ep8_ratios):.3f}×～{max(ep8_ratios):.3f}×（R=32 为 {r32_ratio:.3f}×），且 R=4–30 共 14/15 档超越 4卡 H200。'
        f'剩余 {r32_gap_pct:.1f}% 差距来自 8-EP 固定均分路由偏斜（1.417×，32-rank Routed 均值仅 207.23 μs/层，引入 EPLB 后预计可反超 4卡 EP4）与 Reduce 2× 全局输出写回（2 MiB vs 1 MiB）逼近 51.2 GB/s GDG 物理带宽上限。'
    )

    evidence = dp16_report.ep8_evidence(ep8_21) + '<hr style="border:0;border-top:1px solid #e6edf5;margin:16px 0">' + dp16_report.evidence(d)

    exceptions = len(d['qualification']['historical_full_mode']['analytic_budget_exceptions'])
    history = json.loads((ROOT / 'data/zeus-history-20261102.json').read_text(encoding='utf-8'))
    historical = render_table(
        ['总 BS', '优化前 cycles', '优化后 cycles', '时间降低', '优化后 ms', 'tokens/s/card'],
        [[r['batch_size'], f"{int(r['baseline_cycles']):,}", f"{int(r['candidate_cycles']):,}",
          f"{float(r['total_reduction_pct']):.2f}%", f"{float(r['candidate_ms']):.4f}",
          f"{float(r['candidate_tokens_per_second_per_card']):.1f}"] for r in history['comparison']],
        '历史五档 A/B 归档（四卡总 batch）。不同 batch 的 step 不同，不参与当前曲线。',
    )

    source = f['source_commit']
    best_h = max(h, key=lambda r: r['tokens_s_card'])
    best_z = max(kz, key=lambda r: r['tokens_s_card'])
    best_ep8 = max(ep8_21['rows'], key=lambda r: r['tokens_s_card'])
    ep4_r_best8 = next(r for r in ep4_21 if r['req_per_card'] == best_ep8['req_per_card'])
    latest_update = dp16_report.ep8_update_text(d, ep8_21, ep4_21)

    version = f"versions/{d['updated'].replace('-', '')}-{source[:8]}"
    current_history = (
        '<div class="timeline"><div><time>2026-12-04</time><p>'
        '<b>8卡 Zeus EP8（DP32）同 req/card 计算侧评估与三阶段协同优化（21 对真实采样，423,360 case）</b><br>'
        '基于 4卡 EP4 冻结工具链与算子框架在隔离 worktree 扩展至 8卡 EP8（32 rank / 64 core，每核奇偶均分 18 专家、不做 EPLB，Shared DP32 本地融合），'
        '并完成三阶段协同优化：① Router+Shared <code>CAN_SPLIT_MASK</code> 覆盖 <code>T≤2</code> 独立 <code>PARITY_MASKS</code> owner，使 <code>R=6/8</code>（19.47 μs/层）与 <code>R=10</code>（21.66 μs/层）略快于 4卡 EP4；'
        '② Routed 在 <code>INFO_W&gt;4</code> 启用 3-标量游标、<code>T&gt;64</code> 启用 M6 跨 batch <code>x0</code> 流水预取，并将 <code>MASK_W==24</code> 掩码分块收窄至 <code>PHYSICAL_T ∈ {192, 224}</code>；'
        '③ Reduce 采用 VP 掩码预计算、2D 跨步 DMA、非共享 <code>ring4</code> <code>num_vp=2</code> 与 <code>STREAM_DP16/32</code> L2 stage packing。'
        f'全 21 对不重叠采样（<b>{ep8_21["cases"]:,}</b> case，5,376 Stage-2 shard 零失败）峰值 R={best_ep8["req_per_card"]}（8卡 BS{best_ep8["batch_size"]}）达 '
        f'<b>{best_ep8["tokens_s_card"]:,.1f} tokens/s/card</b>（P10–P90：{best_ep8["p10_tokens_s_card"]:,.1f}–{best_ep8["p90_tokens_s_card"]:,.1f}，同 21 点 4卡 EP4 的 {r32_ratio:.3f}×）。'
        '<a href="data/ep8-b1-21-summary.json">8卡 EP8 汇总 JSON</a> · '
        '<a href="data/ep8-b1-21-paired.csv">8卡 EP8 逐点 CSV</a> · '
        '<a href="data/ep8-b1-21-stages.csv">8卡 EP8 阶段 CSV</a>。</p></div></div>'
        f'<div class="timeline"><div><time>{html.escape(d["updated"])}</time><p>'
        '<b>4卡 Zeus EP4 · PR #824：FP8 直接读取、Routed M6 合组、Shared Down 与 Reduce 流式归并</b><br>'
        + dp16_report.update_text(d)
        + f' <a href="{version}/data/benchmark.json">本轮固定快照</a> · '
        '<a href="data/dp16-comparison.csv">对照 CSV</a>。</p></div></div>'
        '<div class="timeline"><div><time>2026-11-14</time><p><b>4卡 Zeus EP4 · Shared DP16 / FP8 transport 与全 batch M4（PR #730）</b><br>'
        '测量源码 fb154bdc，493,920 个时序 case，峰值 BS128（R=32）：1,385.5 tokens/s/card。'
        '<a href="versions/20261114-fb154bdc/data/benchmark.json">固定快照</a> · '
        '<a href="versions/20261114-fb154bdc/data/dp16-comparison.csv">对照 CSV</a>。</p></div></div>'
        '<div class="timeline"><div><time>2026-11-09</time><p><b>4卡 Zeus EP4 · 自动 PE 配置 / EP0 Shared（PR #674）</b><br>'
        '测量源码 0d68686a，493,920 个时序 case，峰值 BS128（R=32）：1,113.6 tokens/s/card。'
        '<a href="versions/20261109-0d68686a/data/benchmark.json">固定快照</a>。</p></div></div>'
    )

    page_data = dict(
        updated='2026-12-04',
        protocol=d['protocol'],
        h200=d['h200'],
        zeus_population=d['zeus_population'],
        zeus_ep4_matched21=ep4_21,
        zeus_ep8_21=dict(
            topology=ep8_21['topology'],
            cards=ep8_21['cards'],
            pairs=ep8_21['pairs'],
            cases=ep8_21['cases'],
            source_commit=ep8_21['source_commit'],
            rows=ep8_21['rows'],
        ),
        toolchain=d['toolchain'],
    )
    status = f'4卡 EP4 {f["cases"]:,} + 8卡 EP8 {ep8_21["cases"]:,} 个时序 case'
    kernel_intro = (ROOT / 'kernel-dp16.template').read_text(encoding='utf-8')
    # Guard template prose numbers against silent drift from measured JSON/CSV data.
    assert f'{r32_e4["stage_layer_us"]["routed"]:.2f}' in kernel_intro
    assert f'{r32_rtd_delta:+.1f}%' in kernel_intro
    assert f'{r32_e4["stage_layer_us"]["reduce"]:.2f}' in kernel_intro
    assert f'{r32_red_delta:+.1f}%' in kernel_intro
    assert max(abs(ep4_21_by_req[r['batch_size'] // 4]['tokens_s_card'] / r['tokens_s_card'] - 1.0) for r in kz) <= 0.0026
    replacements = dict(
        STYLE=(ROOT / 'assets/style.css').read_text(encoding='utf-8') + '\n' + load_shared_css(),
        POPULATION_CHART=population_chart + ep8_findings,
        EP4_EP8_TABLE=ep4_ep8_overview,
        POPULATION_TABLE=population_table,
        DISTRIBUTION_TABLE=distribution,
        SELECTION_TABLE=selection_table,
        EVIDENCE=evidence,
        KERNEL=kernel,
        UPDATED='2026-12-04',
        STATUS=status,
        ANALYSIS=analysis,
        EXCEPTIONS=str(exceptions),
        SOURCE=source,
        KERNEL_THROUGHPUT=throughput,
        SOURCE_SHORT=source[:12],
        DATA=json.dumps(page_data, ensure_ascii=False).replace('<', '\\u003c'),
        REVISION_TABLE='',
        HISTORY_TABLES=historical,
        LATEST_UPDATE=latest_update,
        CURRENT_HISTORY=current_history,
        KERNEL_INTRO=kernel_intro,
        ZEUS_METHOD=dp16_report.method(True),
        ZEUS_EP8_METHOD=dp16_report.method_ep8(),
        PR_URL=html.escape(d.get('publication', {}).get('pull_request_url',
                           'https://github.com/DarronTam/torch_zeus/pull/824'), quote=True),
        H200_BEST=f"{best_h['tokens_s_card']:,.1f}",
        H200_BEST_BS=str(best_h['batch_size']),
        H200_BEST_CARD=f"{best_h['batch_size'] // 4:g}",
        ZEUS_BEST=f"{best_z['tokens_s_card']:,.1f}",
        ZEUS_BEST_BS=str(best_z['batch_size']),
        ZEUS_BEST_CARD=f"{best_z['batch_size'] // 4:g}",
        EP8_BEST=f"{best_ep8['tokens_s_card']:,.1f}",
        EP8_BEST_BS=str(best_ep8['batch_size']),
        EP8_BEST_CARD=str(best_ep8['req_per_card']),
        EP8_BEST_RATIO=f"{best_ep8['tokens_s_card'] / ep4_r_best8['tokens_s_card']:.3f}×",
        TOOLCHAIN=render_table(
            ['组件', '冻结版本 / SHA256'],
            [[k, '<code>' + v + '</code>'] for k, v in d['toolchain'].items()]
            + [['ep8_eval_source', '<code>' + ep8_21['source_commit'] + '</code>']],
            '行：工具链或 kernel 组件；列：冻结 commit 或文件指纹。EP4 与 EP8 复用完全一致的编译器与 CycleSim 工具链。',
        ),
    )

    page = (ROOT / 'page.template').read_text(encoding='utf-8')
    for key, value in replacements.items():
        assert '{{' + key + '}}' in page, key
        page = page.replace('{{' + key + '}}', value)
    assert '{{' not in page
    page = page.replace(
        '</body>',
        '<script>' + load_shared_js() + '\n' + (ROOT / 'assets/navigation.js').read_text(encoding='utf-8') + '</script></body>',
    )
    write_article(REPO, 'glm53-flash-moe-throughput', page, ROOT / 'index.html')
    print(status)


if __name__ == '__main__':
    build()
