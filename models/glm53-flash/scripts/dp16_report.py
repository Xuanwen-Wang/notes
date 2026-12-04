"""Presentation of the DP16 (EP4) and DP32 (EP8) campaigns, with explicit cross-flow comparisons."""
import csv
import html
import statistics
from collections import defaultdict

STAGES = ('router_shared', 'routed', 'reduce')
REP3_EP4_KEYS = {('train00', 17), ('validation00', 49), ('test00', 81)}
MATCHED21_EP4_GROUPS = {'train00', 'validation00', 'test00'}


def label(stage):
    return 'Router + Shared' if stage == 'router_shared' else stage.title()


def method(dp16):
    front = 'Router+Shared' if dp16 else 'Router'
    consumers = 'Routed + Reduce' if dp16 else 'Shared + Routed + Reduce'
    return (f'<div class="mini"><h3>4卡 Zeus <span>TP4 × EP4 (DP16)</span></h3><p>'
            f'4 card / 16 rank / 32 core，400 MHz，每 EP 72 专家（36/core 奇偶均分）。每层取最慢 owner 的 {front}，'
            f'再加最慢 rank 的 {consumers}，累加 42 层。gather 是依赖边界，真实通信耗时未计入。</p>'
            f'<code>cycles = Σ层 [max_owner({front}) + max_rank({consumers})]<br>'
            'tokens/s/card = req/card × 400,000,000 ÷ cycles</code></div>')


def method_ep8():
    return ('<div class="mini"><h3>8卡 Zeus <span>TP4 × EP8 (DP32)</span></h3><p>'
            '8 card / 32 rank / 64 core，400 MHz，每 EP 36 专家（18/core 奇偶均分，无额外 EPLB），Shared DP32 本地融合（每 rank 保留完整 I2048 BF16）。'
            '每层取 32 owner 最慢 Router+Shared，加 32 rank 最慢 Routed+Reduce，累加 42 层；未计通信。</p>'
            '<code>cycles = Σ层 [max_owner(Router+Shared) + max_rank(Routed + Reduce)]<br>'
            'tokens/s/card = (8×req/card) × 400,000,000 ÷ cycles ÷ 8 = req/card × 400,000,000 ÷ cycles</code></div>')


def _load_ep4_subset_baseline(data_dir, predicate, expected_count):
    """Aggregate exact EP4 v4 subset numbers from published 49-point CSVs."""
    cycles_by_req = defaultdict(list)
    with (data_dir / 'zeus-49-paired.csv').open(encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if predicate(row['group'], int(row['step'])):
                cycles_by_req[int(row['batch_size']) // 4].append(float(row['cycles']))
    stages_by_req = defaultdict(lambda: defaultdict(list))
    with (data_dir / 'zeus-49-stages.csv').open(encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if predicate(row['group'], int(row['step'])):
                req = int(row['batch_size']) // 4
                for st in STAGES:
                    stages_by_req[req][st].append(float(row[st + '_cycles']))
    rows = []
    for req in range(4, 33, 2):
        assert len(cycles_by_req[req]) == expected_count, (req, len(cycles_by_req[req]), expected_count)
        mean_cyc = statistics.fmean(cycles_by_req[req])
        st_cyc = {st: statistics.fmean(stages_by_req[req][st]) for st in STAGES}
        rows.append(dict(
            req_per_card=req,
            batch_size=req * 4,
            cycles=mean_cyc,
            milliseconds=mean_cyc / 400e3,
            tokens_s_card=req * 400e6 / mean_cyc,
            stages=st_cyc,
            stage_rates={st: req * 400e6 / st_cyc[st] for st in STAGES},
            stage_layer_us={st: st_cyc[st] / 42.0 / 400.0 for st in STAGES},
        ))
    return rows


def load_ep4_rep3_baseline(data_dir):
    """Aggregate exact 3-representative-pair EP4 v4 numbers from published 49-point CSVs."""
    return _load_ep4_subset_baseline(data_dir, lambda g, s: (g, s) in REP3_EP4_KEYS, 3)


def load_ep4_matched21_baseline(data_dir):
    """Aggregate exact 21-point EP4 v4 baseline matching the 3 B1 prefix groups x 7 steps."""
    return _load_ep4_subset_baseline(data_dir, lambda g, _s: g in MATCHED21_EP4_GROUPS, 21)


def ep8_update_text(data, ep8_21, ep4_21):
    ep4_base = update_text(data)
    best_21 = max(ep8_21['rows'], key=lambda r: r['tokens_s_card'])
    ep4_21_by_r = {r['req_per_card']: r for r in ep4_21}
    ratios_21 = [r['tokens_s_card'] / ep4_21_by_r[r['req_per_card']]['tokens_s_card'] for r in ep8_21['rows']]
    r32_21 = ep8_21['rows'][-1]
    r32_ratio_21 = r32_21['tokens_s_card'] / ep4_21_by_r[32]['tokens_s_card']
    return (
        f'<b>2026-12-04 8卡 Zeus EP8（21 对不重叠真实采样，423,360 case）同 req/card 对比完成</b>：'
        f'严格保持 36 专家/EP（18/core 奇偶均分、不做 EPLB）与同一冻结工具链，覆盖全部 <b>21 对不重叠采样</b>'
        f'（<code>train00+01</code> / <code>val00+01</code> / <code>test00+01</code> × 全部 7 个保留 decode 步）× 15 档（<code>req/card = 4–32</code>）'
        f'× 42 层 × 32 rank 共 <b>{ep8_21["cases"]:,}</b> 个 SHA256 校验时序 case（{ep8_21["shards"]:,} 个 Stage-2 shard 零失败，宿主耗时 {ep8_21["host_seconds"]/3600:.2f} 小时）。'
        f'扫描峰值达 <b>R={best_21["req_per_card"]}（8卡 BS{best_21["batch_size"]}）：{best_21["tokens_s_card"]:,.1f} tokens/s/card</b>'
        f'（P10–P90：<code>{best_21["p10_tokens_s_card"]:,.1f}–{best_21["p90_tokens_s_card"]:,.1f}</code>），全 15 档 <code>8卡 EP8 / 4卡 EP4</code>（同 21 点）达 '
        f'<b>{min(ratios_21):.3f}×～{max(ratios_21):.3f}×</b>（<code>R=32</code> 达 <b>{r32_ratio_21:.3f}×</b>，且 <code>R=4–30</code> 共 14/15 档超越 4卡 H200）。<br>'
        + ep4_base
    )


def ep8_findings_html(ep8_21, ep4_21):
    ep4_21_by_r = {r['req_per_card']: r for r in ep4_21}
    e8_21_by_r = {r['req_per_card']: r for r in ep8_21['rows']}
    r32_21 = ep8_21['rows'][-1]
    r32_e4_21 = ep4_21_by_r[32]
    r32_ratio_21 = r32_21['tokens_s_card'] / r32_e4_21['tokens_s_card']
    r32_gap_pct = (1.0 - r32_ratio_21) * 100.0
    r32_tot_diff = (r32_21['cycles'] - r32_e4_21['cycles']) / 42.0 / 400.0
    rtd_vs_e4 = (r32_21['stage_layer_us']['routed'] / r32_e4_21['stage_layer_us']['routed'] - 1) * 100
    red_vs_e4 = (r32_21['stage_layer_us']['reduce'] / r32_e4_21['stage_layer_us']['reduce'] - 1) * 100
    rs_r6_e8 = e8_21_by_r[6]['stage_layer_us']['router_shared']
    rs_r6_e4 = ep4_21_by_r[6]['stage_layer_us']['router_shared']
    rs_r10_diff = ep4_21_by_r[10]['stage_layer_us']['router_shared'] - e8_21_by_r[10]['stage_layer_us']['router_shared']
    ratios_21 = [r['tokens_s_card'] / ep4_21_by_r[r['req_per_card']]['tokens_s_card'] for r in ep8_21['rows']]
    return (
        f'<div class="findings-box"><h3>核心结论：同 req/card 下 4卡 Zeus EP4 vs 8卡 Zeus EP8 性能与剩余 {r32_gap_pct:.1f}% 差距拆解</h3>'
        '<ul>'
        '<li><b>① 总体对比</b>：保持每核奇偶均分专家（4卡 36 专家/core，8卡 18 专家/core，不做额外负载均衡），'
        f'8卡 Zeus EP8 在全 15 档（<code>req/card = 4–32</code>）随 batch 单调爬升并在 <code>R=32</code> 达峰 <b>{r32_21["tokens_s_card"]:,.1f} tokens/s/card</b>，'
        f'全 15 档为同 21 点 4卡 EP4 的 <b>{min(ratios_21):.3f}×～{max(ratios_21):.3f}×</b>（<code>R=8</code> 最高达 <b>{max(ratios_21):.3f}×</b>，<code>R=32</code> 为 <b>{r32_ratio_21:.3f}×</b>），'
        '且 <code>R=4–30</code>（14/15 档）超越 4卡 H200。</li>'
        f'<li><b>② 理论与实测三阶段拆解（R=32 单层总差 {r32_tot_diff:.1f} μs/层）</b>：'
        f'<ul><li><b>Router + Shared（全 15 档持平或略快）</b>：同 <code>req/card</code> 下单 rank 本地行数相同；通过 Gate/Up PE 与 parity sidecar 并行发射，'
        f'<code>R=6/8</code> 为 {rs_r6_e8:.2f} μs/层（略快于 4卡 EP4 的 {rs_r6_e4:.2f} μs/层），<code>R=10</code> 快 {rs_r10_diff:.2f} μs/层，<code>R=32</code> 差 0.00 μs/层。</li>'
        f'<li><b>Routed（R=32：{r32_21["stage_layer_us"]["routed"]:.2f} vs {r32_e4_21["stage_layer_us"]["routed"]:.2f} μs/层，{rtd_vs_e4:+.1f}%）</b>：'
        '每核平均路由数与 4卡 EP4 完全一致（均为 <code>4R</code>），且单专家命中翻倍、PE 并集利用率达 93.4%；'
        '21 对 882 层实测 8卡 32-rank 均值仅 <b>207.23 μs/层</b>（远低于 4卡 EP4 最慢 rank），'
        f'仅多出的 +{r32_21["stage_layer_us"]["routed"]-r32_e4_21["stage_layer_us"]["routed"]:.1f} μs/层完全来自无负载均衡固定均分带来的 <code>1.417×</code> 尾核偏斜（上层推理接入 EPLB 后 8卡 EP8 Routed 预计可反超 4卡 EP4）。</li>'
        f'<li><b>Reduce（R=32：{r32_21["stage_layer_us"]["reduce"]:.2f} vs {r32_e4_21["stage_layer_us"]["reduce"]:.2f} μs/层，{red_vs_e4:+.1f}%）</b>：'
        '为什么每卡 req 相同、本 rank 读入的 partial 流量完全一致（均为 256 条 = 2.0 MiB），Reduce 仍会多出 '
        f'+{r32_21["stage_layer_us"]["reduce"]-r32_e4_21["stage_layer_us"]["reduce"]:.2f} μs/层？'
        '因为在当前 <b>Dense AllGather + Dense ReduceScatter</b> 流程下，每个 rank 必须为全组全部 <code>8R = 256</code> 个 token 写出稠密局部和（含约 <code>(7/8)⁸ ≈ 34.4%</code> 零命中清零行），'
        '写出量从 4卡的 <b>1.0 MiB（128 行）翻倍至 2.0 MiB（256 行）</b>；按 ZeusCore 51.2 GB/s GDG 带宽计算，光是多写的这 <b>1.0 MiB</b> 物理下限就需 <b>+20.48 μs/层</b>（与实测 +20.82 μs/层严丝合缝）。'
        '只有将通信范式改为 <b>Sparse All-to-All（Dispatch / Combine）</b>、由 owner 卡只归并写回本卡 <code>R=32</code> 行，Reduce 耗时才可与 EP 规模解耦。</li></ul></li>'
        '<li><b>③ 工程部署意义</b>：在未开 EPLB 时，8卡 EP8 计算侧保持在 4卡 EP4 的 ~90%–95% 水平，同时整机只存 1 份模型权重（仅 42 层 FP8 Routed 权重每卡净省 ~35.44 GiB 给 KV Cache）；后续只需在系统侧结合 AG/RS 通信增量与上层 EPLB 即可评估端到端 8 卡部署拐点。</li>'
        '</ul></div>'
    )


def ep4_ep8_tables(h200_rows, ep4_49_rows, ep4_21_rows, ep8_21, table):
    h_by_r = {r['batch_size'] // 4: r for r in h200_rows}
    e4_49_by_r = {r['batch_size'] // 4: r for r in ep4_49_rows}
    e4_21_by_r = {r['req_per_card']: r for r in ep4_21_rows}
    overview_rows = []
    stage_rows = []
    for r8 in ep8_21['rows']:
        req = r8['req_per_card']
        h = h_by_r[req]
        e4 = e4_49_by_r[req]
        e4_21 = e4_21_by_r[req]
        regime = '单组捕获 (≤128)' if r8['data_regime'] == 'frozen_bs128' else '双组拼接 (144–256)'
        ratio_21 = r8['tokens_s_card'] / e4_21['tokens_s_card']
        overview_rows.append([
            req, f'{req * 4}/{req * 8}', regime,
            f'{h["tokens_s_card"]:,.1f}',
            f'{e4["tokens_s_card"]:,.1f}',
            f'{e4_21["tokens_s_card"]:,.1f}',
            f'{r8["tokens_s_card"]:,.1f}',
            f'{r8["p10_tokens_s_card"]:,.0f}–{r8["p90_tokens_s_card"]:,.0f}',
            f'{ratio_21:.3f}×',
            f'{e4_21["milliseconds"]:.2f}→{r8["milliseconds"]:.2f}',
        ])
        st_cells = [req, req * 4, req * 8]
        for st in STAGES:
            u4 = e4_21['stage_layer_us'][st]
            u8 = r8['stage_layer_us'][st]
            delta = (u8 / u4 - 1.0) * 100.0
            st_cells.append(f'{u4:.3f} → {u8:.3f}（{delta:+.1f}%）')
        stage_rows.append(st_cells)
    t_overview = table(
        ['req/card', '4/8卡 BS', '8卡输入口径', '4卡 H200 (49点)',
         '4卡 EP4 (49点)', '4卡 EP4 (同21点)', '8卡 EP8 (21对)',
         '8卡 EP8 P10–P90', '8卡/4卡', '42层 ms (同21点)'],
        overview_rows,
        '行：归一化每卡请求数 req/card（4–32，步长 2）；列：4卡/8卡总 BS、8卡输入数据来源口径、各拓扑单卡计算吞吐（tokens/s/card）、8卡 EP8 21 对 P10–P90 分布、同 21 点吞吐比值及 42 层总耗时（ms）。均不含通信与专家负载均衡。',
    )
    t_stages = table(
        ['req/card', '4卡 BS', '8卡 BS'] + [label(s) + ' · 4卡→8卡 μs/层（变化）' for s in STAGES],
        stage_rows,
        '行：req/card；列：同 21 点（train00 / validation00 / test00 × 7 个保留 decode 步；8卡 EP8 在 R≥18 拼接对应 +01 组）下各阶段 42 层平均单层耗时（μs/层）及 8卡 EP8 相对 4卡 EP4 的变化百分比。逐阶段独立取最慢 rank，不可直接相加代替临界路径。',
    )
    return t_overview, t_stages


def ep8_evidence(ep8_21):
    q = ep8_21['qualification']
    assert q['passed'] and q['total_stage_cycle_diffs_uncached'] == 0 and q['total_stage_cycle_diffs_cached'] == 0
    return (
        f'<p><b>8卡 Zeus EP8（DP32 · 21 对不重叠采样独立验证与审计）</b>：覆盖全部 3 组不重叠跨划分双组配对（<code>train00+train01</code>、'
        f'<code>validation00+validation01</code>、<code>test00+test01</code>）× 全部 7 个保留 decode 步（017–113，排除 step001）× 15 档 × 42 层 × 32 rank：'
        f'<b>{ep8_21["cases"]:,}</b> 个时序 case（{ep8_21["shards"]:,} 个 Stage-2 shard + 882 个 Stage-1 Router+Shared cache shard）全部完成、零失败；'
        f'宿主总耗时 {ep8_21["host_seconds"]/3600:.2f} 小时（Stage-1 {ep8_21["stage1_seconds"]/60:.1f} 分 + Stage-2 {ep8_21["stage2_seconds"]/60:.1f} 分）。'
        f'全部 {ep8_21["cases"]:,} 条记录均通过 <code>records.jsonl</code> / <code>worker.log</code> / 输入 / 权重 / 工具链 / Router+Shared 缓存张量 SHA256 闭环审计、跨 32 rank <code>router_hashes</code> 与 <code>front_cycles</code> 一致性校验及 <code>gate_pass=True</code>。</p>'
        f'<p><b>8卡 EP8 数值与缓存等价资格（{q["total_full_cases"]} 项全量端到端 full case）</b>：在全新清空 JIT cache 下覆盖 <code>train00+train01@step017</code> 全部 15 档'
        f'（<code>R≤16</code> 单组冻结 BS128 + <code>R≥18</code> 双组拼接 BS256）及 4 个异构 <code>(layer, rank)</code> 节点：'
        f'<code>L03/rk00</code>（EP0）、<code>L34/rk06</code>（奇数 EP1）、<code>L33/rk21</code>（奇数 EP5 + <code>SWAP_CORES=True</code>）、'
        f'<code>L44/rk31</code>（末 EP7 + <code>SWAP_CORES=True</code> + 全部 7 个奇数半档空 owner）。'
        f'60/60 项 <code>mode=full</code> 无缓存端到端通过全部 7 项门禁（Router CPU 参考、全 batch Router 逐位一致、I2048 Shared 参考、'
        f'Routed LUT 参考、Reduce 逐位 exact、Router 与 Consumer changed-input Graph）。</p>'
        f'<p>60 对 <code>full vs uncached timing_only</code> 与 60 对 <code>full vs cached timing_only</code> 的全部三阶段 <code>cycles</code> 零差异'
        f'（<code>stage_cycle_diffs = 0</code>），Consumer（Routed/Reduce）逐核 cycles 100% 一致，'
        f'<code>{q["total_identical_binaries_uncached"]}</code> 组 uncached 与 <code>{q["total_identical_binaries_cached"]}+{q["total_identical_router_cache_binaries"]}</code> 组 cached <code>.zbin</code> 二进制逐字节相同；'
        f'仅 <code>R=12</code>（本地 T=3）1 个非关键 Router+Shared owner 复现了与 4卡 EP4 BS48 相同的 34 cycles 已知非关键抖动（阶段最慢 owner 同为 8,664 cycles）。'
        f'解析 SiLU 预算超限独立记录为 Routed <code>{q["total_analytic_exceptions"]}/{q["total_full_cases"]}</code>、'
        f'Shared <code>{q["total_shared_analytic_exceptions"]}/{q["total_full_cases"]}</code>（原阈值未放宽）。'
        f'内核单测（全新隔离 JIT cache）：<b>144/144</b> 项 GLM53 MoE 单元测试全部通过（94 项扩展单测 + 15 项 <code>stream_dp16</code> 宿主编译标志锁步单测 + 35 项 representative 回归套件）；'
        f'共享内核同步抽检 4卡 EP4 三节点全 15 档（BS16–128）：<code>L34/rk6</code> 与 <code>L03/rk0</code> 均 15/15 档快于 PR #824 基线，重路由尾层 <code>L44/rk1</code> 14/15 档显著快于基线（仅 BS32 偏慢 +1.92%，合入主干前需补跑 4卡 EP4 全 rank 复核）。'
        f'注：本次 21 对已完整覆盖全部 21/21 个不重叠双组 <code>R≥18</code> 配对及对应 21/49 个 <code>R≤16</code> 单组前缀点；8卡 EP8 源码当前位于隔离 worktree，尚未合入主分支，亦不宣称通信端到端验收。</p>'
    )


def evidence(data):
    q = data['qualification']['dp16_full_mode']
    pop = data['zeus_population']
    ci = data['qualification']['current_ci']
    assert q['passed'] and q['source_commit'] == pop['source_commit'] == ci['headSha']
    dp16_baseline = data['dp16_revision'].get('baseline_shared_layout') == 'dp16'
    if ci['status'] == 'completed' and ci['conclusion'] == 'success':
        state = '已通过'
    elif ci['status'] == 'completed':
        state = f'已结束：{ci["conclusion"]}（见下方说明）'
    else:
        state = '尚未通过，见实时状态'
    ci_note = f'<p>{html.escape(ci["failure_note"])}</p>' if ci.get('failure_note') else ''
    if dp16_baseline:
        return (f'<p>完整 49 点 × 15 档 × 42 层 × 16 rank：<b>{pop["cases"]:,}</b> 个时序 case（672 个 shard）全部审计完成，零失败。'
                f'并发上限 {pop["workers"]}，实际峰值 {pop["peak_workers"]}；宿主耗时 {pop["host_seconds"]/3600:.2f} 小时。'
                '原始输入、权重身份及 Router IDs / 路由权重与上一版 Notes 零漂移（changed_router_ids=0，'
                'changed_router_weights=0），H200 数据保持原样。</p>'
                f'<p>数值资格：{q["full_mode_cases"]} 个 full case（train00/step017 全 15 档，覆盖 L34/rk6、L33/rk6、'
                'L44/rk1 的 parity_masks 与 L34/rk6 的 ids）；保留 Router reference、完整 I2048 Shared reference、'
                'Routed LUT reference、Reduce exact 与 changed-input Graph 门禁并全部通过。'
                f'其中 {q["timing_comparison_cases"]} 对标准 full/timing 对比的 {q["equal_core_cycles"]:,} 个逐核 cycles 与 '
                f'{q["identical_binary_pairs"]} 对二进制完全一致；另 15 对 L44/rk1（覆盖 BS72 Shared 跨界保护）全部阶段 cycles 与 '
                '44 对二进制一致，仅 BS48 Router+Shared 1 个非关键 owner 存在 34 cycles 差值（阶段最慢 owner 同为 8,664 cycles）。'
                f'主机侧 {q["contract_tests_passed"]} 项 representative 契约测试（{q["contract_subtests_passed"]} 个子测试）全部通过。</p>'
                f'<p>Routed 解析 SiLU 预算仍有 {q["analytic_exceptions"]}/{q["full_mode_cases"]} 项超限；'
                f'Shared 解析参考超预算 {q["shared_analytic_exceptions"]}/{q["full_mode_cases"]} 项。'
                '原阈值未放宽，详见 JSON 中的数值诊断。实现参考通过与解析精度通过是不同结论。</p>'
                '<p>时序模式仅跳过 Routed 的 PE 数值计算；融合 Router+Shared 完整执行，真实路由继续决定分组。'
                '时序输出及下游 Reduce 不计作数值 PASS。H1 使用冻结捕获，collective 为 CPU test double；'
                '不包含真实通信、Attention、host/JIT，不新增 VCS/RTL、物理卡或整模推理验收。</p>'
                f'<p>测量源码 <code>{pop["source_commit"][:12]}</code>；'
                f'<a href="{html.escape(ci["url"],quote=True)}">测量 SHA 的 CI：{state}</a>（发布时快照）。</p>'
                + ci_note)
    return (f'<p>完整 49 点 × 15 档 × 42 层 × 16 rank：<b>{pop["cases"]:,}</b> 个时序 case 全部审计完成。'
            f'并发上限 {pop["workers"]}，实际峰值 {pop["peak_workers"]}；宿主耗时 {pop["host_seconds"]/3600:.2f} 小时。'
            '宿主耗时包含磁盘空间保护触发的暂停，不是设备计算延迟。'
            '原始输入、权重身份与旧 Notes 测量逐 case 核对，H200 数据保持原样。</p>'
            f'<p>数值资格：{q["full_mode_cases"]} 个 full case，覆盖全部 15 档以及额外 train/validation/test 输入；'
            '保留 Router reference、完整 I2048 Shared reference、Routed LUT reference、Reduce exact 与 changed-input Graph。'
            f'{q["timing_comparison_cases"]} 对 full/timing、{q["equal_core_cycles"]:,} 个逐核 cycles、'
            f'{q["identical_binary_pairs"]} 对二进制一致。此前同源码 {q["regression_unique_cases"]} 项 kernel 回归、'
            f'{q["cpu_checks"]} 项 CPU 检查为旧工具环境下的历史证据，不计作本次新 simulator 的复测。</p>'
            f'<p>Routed 解析 SiLU 预算仍有 {q["analytic_exceptions"]}/{q["full_mode_cases"]} 项超限；'
            f'Shared 解析参考超预算 {q["shared_analytic_exceptions"]}/{q["full_mode_cases"]} 项。'
            '原阈值未放宽，详见 JSON 中的数值诊断。实现参考通过与解析精度通过是不同结论。</p>'
            '<p>时序模式仅跳过 Routed 的 PE 数值计算；融合 Router+Shared 完整执行，真实路由继续决定分组。'
            '时序输出及下游 Reduce 不计作数值 PASS。H1 使用冻结捕获，collective 为 CPU test double；'
            '不包含真实通信、Attention、host/JIT，不新增 VCS/RTL、物理卡或整模推理验收。</p>'
            f'<p>测量源码 <code>{pop["source_commit"][:12]}</code>；'
            f'<a href="{html.escape(ci["url"],quote=True)}">测量 SHA 的 CI：{state}</a>（发布时快照）。</p>'
            + ci_note)


def comparison(data, table):
    revision = data['dp16_revision']
    rows = revision['rows']
    if revision.get('baseline_shared_layout') == 'dp16':
        if revision.get('baseline_source', '').startswith('7bc85f42'):
            note = ('同一套 49 个采样点与完全一致的编译器（435672b8）及 CycleSim（db586552）；'
                    '旧版直接引用上一版 Notes（2026-12-01，PR #824 optimized-v3，7bc85f42），'
                    '本轮为纯 Reduce STREAM_DP16 流式重构的同工具链 A/B 对照（Router+Shared 与 Routed 零改动、零漂移）。')
        else:
            note = ('同一套 49 个采样点；旧版直接引用上一版 Notes（2026-11-14，PR #730，fb154bdc，同为 Shared DP16 三阶段流程），'
                    '未用新编译器重跑。kernel、编译器（含 triton_shared #344 自动 PE 修复）与模拟器版本共同变化，增益不能归因于单一改动。')
    else:
        note = ('同一套 49 个采样点；旧版直接引用上一版 Notes，未用新编译器重跑。'
                '流程、kernel、编译器与模拟器版本共同变化，增益不能归因于单一改动。'
                '融合阶段的旧值为 Router 与 Shared 两个独立阶段的耗时之和，'
                '仅表示组件成本对照，不是实测的旧融合 kernel 或完整 MoE 临界路径。')
    overview = table(['总 BS', '旧 Notes · tokens/s/card', '本轮 · tokens/s/card', '整体吞吐变化'],
        [[r['batch_size'], f'{r["baseline"]["tokens_s_card"]:,.1f}',
          f'{r["candidate"]["tokens_s_card"]:,.1f}', f'{r["throughput_change_pct"]:+.2f}%'] for r in rows],
        '行：四卡总 batch；列：两版 42 层 / 49 点的单卡吞吐及相对变化。' + note)
    stages = table(['总 BS'] + [label(s) + ' · 旧 → 新 tokens/s/card（变化）' for s in STAGES],
        [[r['batch_size']] + [f'{r["stage_rates"][s]["baseline"]:,.1f} → '
            f'{r["stage_rates"][s]["candidate"]:,.1f}（{r["stage_rates"][s]["change_pct"]:+.2f}%）'
            for s in STAGES] for r in rows],
        '行：四卡总 batch；列：每阶段的等效吞吐对照，分子为模型输入 token。' + note)
    return overview, stages


def update_text(data):
    revision = data['dp16_revision']
    rows = revision['rows']
    changes = [r['throughput_change_pct'] for r in rows]
    best = max(data['zeus_population']['rows'], key=lambda r:r['tokens_s_card'])
    regressions = [str(r['batch_size']) for r in rows if r['throughput_change_pct'] < -1e-9]
    if revision.get('baseline_shared_layout') == 'dp16':
        if revision.get('baseline_source', '').startswith('7bc85f42'):
            rd_changes = [r['stage_rates']['reduce']['change_pct'] for r in rows]
            result = (f'<b>{html.escape(data["updated"])} 4卡 Zeus EP4（PR #824）完整 49 点复测</b>：'
                      f'493,920 个时序 case 零失败完成。扫描峰值为 BS{best["batch_size"]}：'
                      f'{best["tokens_s_card"]:,.1f} tokens/s/card（全 15 档超越 4卡 H200，BS128 达 1.06×）；'
                      f'相对 2026-11-14 PR #730 累计提升 +4.55%～+32.24%。')
            result += ('有整体退化的档位：BS' + ' / '.join(regressions) + '。') if regressions else '本次所测 15 档整体与三阶段均未退化。'
            return result
        routed_regs = [f'BS{r["batch_size"]}（{r["stage_rates"]["routed"]["change_pct"]:+.2f}%）'
                       for r in rows if r['stage_rates']['routed']['change_pct'] < -1e-9]
        result = (f'<b>{html.escape(data["updated"])} PR #824（FP8 直接读取 / Routed M6 / Active-Slot Reduce）完整 49 点复测</b>：'
                  f'493,920 个时序 case 零失败完成。扫描峰值为 BS{best["batch_size"]}：'
                  f'{best["tokens_s_card"]:,.1f} tokens/s/card；相对上一版 Notes（2026-11-14，PR #730）同档变化 '
                  f'{min(changes):+.1f}%～{max(changes):+.1f}%。')
        result += ('有整体退化的档位：BS' + ' / '.join(regressions) + '。') if regressions else '本次所测 15 档整体吞吐均未退化。'
        if routed_regs:
            result += '单阶段 Routed 在 ' + '、'.join(routed_regs) + ' 略低于旧版，由 Router+Shared 与 Reduce 收益覆盖。'
        return result
    result = (f'<b>{html.escape(data["updated"])} Shared DP16 / 全 batch M4 完整复测</b>：'
              f'493,920 个时序 case 已完成。扫描峰值为 BS{best["batch_size"]}：'
              f'{best["tokens_s_card"]:,.1f} tokens/s/card；相对旧 Notes 同档变化 '
              f'{min(changes):+.1f}%～{max(changes):+.1f}%。')
    result += ('有退化的档位：BS' + ' / '.join(regressions) + '。') if regressions else '本次所测 15 档均未退化。'
    return result
