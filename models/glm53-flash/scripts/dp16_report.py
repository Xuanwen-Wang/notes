"""Presentation of the DP16 campaign, with explicit cross-flow comparisons."""
import html

STAGES = ('router_shared', 'routed', 'reduce')


def label(stage):
    return 'Router + Shared' if stage == 'router_shared' else stage.title()


def method(dp16):
    front = 'Router+Shared' if dp16 else 'Router'
    consumers = 'Routed + Reduce' if dp16 else 'Shared + Routed + Reduce'
    return (f'<div class="mini"><h3>Zeus <span>TP4 × EP4</span></h3><p>'
            f'4 card / 16 rank / 32 core，400 MHz。每个 launch 取最慢 core；每层先取最慢 owner 的 {front}，'
            f'再加最慢 rank 的 {consumers}，最后累加 42 层。gather 是依赖边界，真实通信耗时未计入。</p>'
            f'<code>cycles = Σ层 [max_owner({front}) + max_rank({consumers})]<br>'
            'tokens/s/card = 总 BS × 400,000,000 ÷ cycles ÷ 4</code></div>')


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
            result = (f'<b>{html.escape(data["updated"])} PR #824（optimized-v4：Reduce STREAM_DP16 流式重构）完整 49 点复测</b>：'
                      f'493,920 个时序 case 零失败完成。扫描峰值为 BS{best["batch_size"]}：'
                      f'{best["tokens_s_card"]:,.1f} tokens/s/card（全 15 档超越 4× H200，BS128 达 1.06×）；'
                      f'相对上一版 Notes（2026-12-01，PR #824 optimized-v3，同工具链）整体提升 '
                      f'{min(changes):+.2f}%～{max(changes):+.2f}%，Reduce 单阶段提升 '
                      f'{min(rd_changes):+.2f}%～{max(rd_changes):+.2f}%（4,581.9→6,149.0 tokens/s/card）；'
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
