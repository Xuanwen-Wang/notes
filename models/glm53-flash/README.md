# GLM-5.3-Flash AF分离最大MOE FFN吞吐评估

正式页面：[2026-11-02-moe-ffn-throughput.html](../../articles/deployment/glm53-flash/2026-11-02-moe-ffn-throughput.html)。
原固定地址 https://xuanwen-wang.github.io/notes/models/glm53-flash/ 由发布流程生成兼容跳转。

算法侧测评说明源文件为 `methodology.template.md`，运行 `python3 models/glm53-flash/scripts/build_methodology.py`
生成同目录 `methodology.md` 与
`articles/deployment/glm53-flash/2026-11-05-moe-benchmark-methodology.html`（依赖 `markdown-it-py`）。其基线表固定读取
`versions/20261104-1648b5c5/data/benchmark.json`，不随主页的新测量自动覆盖。
说明正文、源码/工具链身份或链接变化后重建 HTML 与根目录索引；服务器路径索引留在 PR 描述与 91 shared 归档。

`page.template` 和 `assets/style.css` 维护正文与统一样式；`scripts/import_timing.py`
从私有实验归档审计原始结果，再调用 `scripts/sampling_policy.py` 应用统一采样口径。
`scripts/build.py` 使用 Matplotlib 生成 PNG/SVG 和可离线阅读的 HTML。
不直接修改生成的正式 HTML。生成器按 catalog 中的稳定 ID 写入 `articles/`，并重定位资源与文章链接。
Python 构建依赖见根目录 `requirements-models.txt`，另需 Noto Sans CJK 字体。

页面按「49 点总体吞吐 → Kernel 组成（先介绍，再吞吐率、耗时与增长图）→ 采样协议 → 验证 → 历史」组织。
删除单点性能区和重复的 H200 单独曲线；原始数据与历史导出图继续归档。
桌面侧边目录由 `assets/navigation.js` 跟随阅读位置高亮，手机改为顶部横向导航。
明细表默认折叠，caption 说明行、列、单位与统计范围；每张图同时标明 X/Y 轴和 49 点范围。

全部五张图共用 `assets/charts.js` 和 `assets/charts.css`。生成器把每张图的真实序列以
JSON 内嵌到 HTML；交互图和 Matplotlib 下载图使用相同序列，不平滑、不改写数据。
支持逐曲线显示、只看一条、显示全部、点值、batch选择、鼠标/触摸与方向键查看精确数值。
阶段吞吐图默认同时收紧纵轴上下限，突出所选曲线的变化；显式标明实际范围与非零起点。
勾选“纵轴从 0 开始”可恢复绝对比例视图，其他图默认仍从零开始。
关闭“随筛选缩放纵轴”可固定为全部曲线的范围；两种视图均保留真实数值与线性刻度。
吞吐主图默认显示点值，P10/P90 分布放入明细表。图例放在图外；PNG/SVG 下载始终包含完整曲线。
吞吐主图下方附 `Zeus / H200` 比值柱图，共用 batch 横轴、悬停、键盘与选点状态。
比值使用同档两条完整精度的汇总吞吐相除，不是逐采样点比值的均值；1× 为持平线。
蓝柱表示 Zeus 较高或持平，绿柱表示 H200 较高。曲线筛选与纵轴选项仅影响上图，
下图和读数卡始终保留双方数值及比值。`chart(..., ratio=('zeus', 'h200'))` 同步生成双面板 PNG/SVG。
脚本与样式内嵌，无 CDN 依赖；禁用 JavaScript 时保留静态 SVG，仍可离线阅读和打印。

阶段吞吐图使用 `总 BS × 频率 ÷ 该阶段 42 层平均 cycles ÷ 4`，按模型输入 token 计数，
不乘 Top-K 或层数。原始周期先对 49 点汇总，再求吞吐；不平均各样本的吞吐。
它只计单个阶段的时间，不是端到端或流水线吞吐。图中可见曲线由 `initialVisible` 指定，
旧 EP0 布局默认显示 Routed / Shared / Reduce；Router 可勾选。DP16 版本默认显示
融合 Router+Shared、Routed、Reduce 三项；无法从一次融合 launch 拆出独立 Router/Shared 时间。
`build.py` 同步生成 `data/kernel-throughput.csv`、峰值/回落表与相邻档变化；图表、表格和 CSV 共用一份计算结果。

```bash
python3 models/glm53-flash/scripts/import_timing.py --h200 H200_ARCHIVE --baseline FULL_CAMPAIGN --timing TIMING_CAMPAIGN --out NEW_EXPORT
# Copy benchmark.json, throughput.csv, h200-49-paired.csv, zeus-49-paired.csv,
# and zeus-49-stages.csv from NEW_EXPORT into models/glm53-flash/data.
MPLCONFIGDIR="$TASK_TMP/matplotlib" python3 models/glm53-flash/scripts/build.py
python3 scripts/build_index.py
git diff --check
```

`TASK_TMP` 应由执行环境指定为有足够空间的任务临时目录。
导入器只允许完整 42 层 × 16 rank 的 batch 进入 Zeus 曲线；同组 H200/Zeus hidden hash
必须一致，源码版本不得混用，原实现参考与 Graph 门禁不得失败。未完成档位保留空值。
解析数学预算超限与原实现参考分开记录，不能通过过滤 case 隐藏。

2026-11-03 按维护者明确要求修订口径：排除所有 `step001`；保留 17、33、49、65、81、97、113。
每档 49 点 = 7 批请求 × 7 个 decode 索引；当前页面只以 49 点总体统计展示性能。
此调整发生在查看原始路由分布之后，作为公开的协议版本变化记录；不推断旧采集损坏。
H200、Zeus、各 batch、train/validation/test 和全部 kernel 曲线使用同一过滤规则。
新采集由 PR #643 的 `prepare.py` 默认使用七步并拒绝 step001；旧冻结包不改写。

`import_timing.py` 是原始 56 点冻结活动的审计适配器：仍核验 564,480 个回执及历史
step001 完整数值基线，再强制应用采样策略，输出当前 493,920 case 的 49 点性能报告。
新增的 `audited-timing-samples.json` 保留每个点的 stage 周期，便于重算；私有归档留存该文件。
`sampling_policy.py` 既接受完整 56 点，也接受已过滤的 49 点，拒绝残缺矩阵、重复点及未知 step。
新活动需先由适配器完成身份、输入和数值资格审计，再复用此统计策略；不要伪造旧活动的完成回执。
`build.py` 只接受带排除策略的 schema v2，阻止旧导入器意外重新发布 step001。
原 `import_results.py` 仅用作历史数值基线导出，不直接发布；其单点数值资格不可移植到 step017。
保留总 token / 总时间公式及 train/validation/test 选择，不直接平均吞吐，不混用 H200 EP1 结果。

新轮次发布前，将本轮 JSON、CSV 和图表放入独立版本子目录，增加版本记录，保留固定入口。
公开数据禁止携带原始 prompt、凭据、内部地址或个人服务器路径。更新根目录 catalog.json，
检查桌面、键盘、无 JS 和打印；按维护者要求不再检查手机端。Pages 构建成功后核对线上 HTML 与本地 SHA256。

新版 Routed 的 49 点重测使用 `scripts/import_revision.py`：输入已有发布数据与私有活动中
经过原始记录/hash 校验的 `comparison.json`、`identity.json`、`complete.json`、`qualification.json`。
脚本验证完整矩阵、源码/模拟器/worker/资格绑定、旧统计一致性及非 Routed 阶段不变，复用
现有 pooled-throughput、分位数和 train/holdout 统计。可用 `--ci` 传入对应 SHA 的完整 CI 回执。
它不替代私有原始记录审计；不得只手工生成这四个 JSON 来绕过资格和输入校验。
公开导出只包含数值统计与 hash，不复制含私有路径的 identity 原文。

```bash
PYTHONDONTWRITEBYTECODE=1 python3 models/glm53-flash/scripts/import_revision.py \
  --baseline PREVIOUS_PUBLIC_DATA --evidence AUDITED_CAMPAIGN_EXPORT --ci CI_RECEIPT --out NEW_EXPORT
```

`versions/20261103-e93a57a7/` 保留旧版 49 点数据和四张图，
`versions/20261103-b6148f98/` 保存新 Routed 的数据和四张图。固定页面入口展示新版本。

2026-11-04 的统一本地 Router → raw-word gather → direct transport 测量使用
`scripts/import_flow.py` 导入。当前版本目录为 `versions/20261104-1648b5c5/`；
49 点 × 15 档 × 42 层 × 16 rank 的 493,920 个时序 case 已全部完成。
测量源码保持 `1648b5c5`，整理后的 PR head 为代码等价的 `f4ce26ea`，不能重标旧回执。

导入器核验 `summary/identity/complete` 与数值资格、逐模式比较、回归回执、
源码记录和工具链文件的 hash 绑定；重算各档均值、分位数及 train/holdout 选择，
并保留 H200 数据原样。私有原始日志审计由本轮 `export.py` 完成，公开导入器不代替它。
导出数据只保留公开字段和 hash，不复制服务器路径。当前 CI 可以尚在执行，页面
如实展示其发布时快照；数值、时序、CI 是独立证据。

```bash
PYTHONDONTWRITEBYTECODE=1 python3 models/glm53-flash/scripts/import_flow.py \
  --baseline PREVIOUS_PUBLIC_DATA --evidence AUDITED_CAMPAIGN_EXPORT \
  --qualification NUMERIC_QUALIFICATION --numerical MODE_COMPARISON \
  --regression REGRESSION_RECEIPT --source COMMITTED_SOURCE \
  --equivalence SOURCE_EQUIVALENCE --toolchain TOOLCHAIN_MANIFEST \
  --ci CURRENT_PR_CI --out NEW_EXPORT
```

将导出的 JSON / CSV 同步到 `data/` 后，重建五张图、HTML 与目录首页，并将这一轮
导出和图表复制到独立版本目录。`flow-revision.json` / `flow-comparison.csv` 是完整方案
对照；流程、sigmoid 和编译器同时变化，Router IDs 不保证相同，不能标成 Routed 单独
优化 A/B。历史 `routed-revision.json` 与历史五档表保留原值，且只在版本记录中引用。
上述历史 EP0 临界路径为 `sum_layer(max_owner(Router) + max_rank(Shared + Routed + Reduce))`；
阶段表仍逐阶段独立取最大 rank，用于诊断，不可相加代替完整 MoE 时间。

2026-11-09 自动 PE 配置复测使用 `versions/20261109-0d68686a/`。四阶段曲线、
kernel 表及 CSV 使用同一份全量汇总，H200 原始记录保持不变。`import_flow.py`
新增 `--router-reuse`，校验 compact Router 的270项配对抽样、45项数值集成、
consumer源码与工具链hash；`--equivalence` 对应最终源码身份回执。这种复用
明确记录为 `compact_router_sampled_equivalence`，不是源码完全等价或compact全量复测。
`--previous-baseline` 可另传上一版公开数据：固定 PR643 对照保存在 `flow-comparison.csv`，
上一版 PR674 对照保存在 `previous-revision-comparison.csv`，两者不混用。
本轮可选 SGLang parameter-wrapper 回归未覆盖；CI状态仍单独按发布时快照展示。
五图拼接对比按维护者要求单独交付，图片不纳入 notes 页面或版本目录。

四阶段集成版复用 `import_flow.py --kernel-revision --pr-url PR_URL`。旧数据固定读取
`versions/20261104-1648b5c5/data`；按维护者要求，不在新编译器上重测旧 kernel。
导入器额外要求全矩阵 Router IDs 和路由权重 hashes 与 PR #643 一致，并核验新的回归节点集合。
吞吐差异标注为 kernel + 编译器整体方案变化；H200 原测量和算法侧固定基线保持可追溯。
页面的当前说明、解析预算异常列表与新版本记录由本轮数据生成，避免沿用旧数值文本。

Shared DP16 / FP8 transport / parity_masks 活动使用 `scripts/import_dp16.py`。
它要求私有逐 case 审计的 `summary.json`、`identity.json`、`complete.json`、`qualification.json`，
验证完整 493,920 case、72 对数值/时序资格与身份绑定，再重算 49 点 pooled-throughput、
分位数及 train/holdout。原始输入和 checkpoint 权重对照上一版 Notes 的私有原始回执；
新增每 rank Shared 权重对照旧 EP0 权重，不把布局变化误判为 checkpoint 变化。

新版临界路径为 `sum_layer(max_owner(Router+Shared) + max_rank(Routed + Reduce))`。
H200 对照与原样 CSV 保持不变；主图可切换旧 Notes 虚线。
`dp16-comparison.csv` / `dp16-revision.json` 保存整体与三个阶段的旧新对照。
其中融合阶段的旧值是 Router 和 Shared 的独立阶段成本之和，只用于组件成本对照；
不是实测旧融合 kernel，也不是旧版 MoE 的临界路径。
全流程、kernel、compiler 和 CycleSim 同时变化，不能把全部差值归因于某一个优化。

```bash
python3 models/glm53-flash/scripts/import_dp16.py \
  --baseline PREVIOUS_PUBLIC_DATA --evidence AUDITED_DP16_EXPORT \
  --ci MEASURED_SHA_CI --out NEW_EXPORT
```

`kernel-dp16.template` 与 `kernel-ep0.template` 分别维护新旧执行流程的说明，
`scripts/dp16_report.py` 负责新流程的对照表和证据文案。不会覆盖历史版本的图表。

2026-12-01 PR #824（`7bc85f429`：FP8 直接读取、Routed M6 合组、Active-Slot Reduce 与奇数行 Shared Down）
的 DP16 → DP16 49 点复测使用 `scripts/import_dp16_revision.py`，直接对照上一版公开 DP16 数据
`versions/20261114-fb154bdc/data`（PR #730），生成 `versions/20261201-7bc85f42/` 固定快照。
672 个 shard / 493,920 个时序 case 零失败完成，Router IDs 与路由权重与基线零漂移；
60 项 `mode=full` 数值资格与主机侧 34 项契约测试全部通过，测量 SHA 的 CI 快照如实记录于页面。

2026-12-02 PR #824（`f510d6d2a`，`optimized-v4`：新增 Reduce `STREAM_DP16` 流式重构、`SWAP_CORES`
Core 0 Shared 绑定、静态拆相与 `ring4` 3-token 预取，并完成 `origin/master` rebase）的 49 点复测使用
`scripts/import_dp16_revision.py`，同工具链直接对照 `versions/20261201-7bc85f42/data`（`optimized-v3`），
生成 `versions/20261202-f510d6d2/` 固定快照。672 个 shard / 493,920 个时序 case 零失败完成，
扫描峰值 BS128 达到 `1,738.5 tokens/s/card`（全 15 档超越 4× H200：`2.20× → 1.06×`），
Reduce 单阶段提升 `+16.97%～+30.70%`（`4,581.9 → 6,149.0 tokens/s/card`），60 项 `mode=full`
数值资格与 H200 隔离环境全部契约及 `STREAM_DP16` 单测均通过。

2026-12-04 原地升级为 **同 `req/card`（4–32，步长 2）4卡 Zeus EP4 vs 8卡 Zeus EP8 vs 4卡 H200 对比报告**，
并将通用交互图表、比值柱图、数据口径分界线、表格与静态 PNG/SVG 导出脚本抽离至共享库
[`scripts/benchmark_report/`](../../scripts/benchmark_report/README.md) 以便后续会话高频改动复用：

- 4卡 Zeus EP4（DP16，49 点，BS16–128）与 4卡 H200 EP4（49 点参考）保留原公开数据；
- 新增 8卡 Zeus EP8（DP32，36 专家/EP、18 专家/core 奇偶均分、无 EPLB）全部 **21 对不重叠跨划分采样**公开数据
  （`train00+01` / `validation00+01` / `test00+01` × 7 个保留 decode 步，共 **423,360** 个 SHA256 校验时序 case，5,376 Stage-2 shard 零失败），
  保存于 `data/ep8-b1-21-{summary.json,paired.csv,stages.csv}`：
  - `R ≤ 16`（8卡 BS32–128）100% 复用首组原冻结 BS128；`R ≥ 18`（8卡 BS144–256）采用同一 decode 步互不重叠双组真实捕获拼接；
  - 扫描峰值 R=32（8卡 BS256）达 **`1,586.5 tokens/s/card`**（P10–P90：`1,429.7–1,655.9`，全 15 档为同 21 点 4卡 EP4 的 `0.890×～0.951×`，R=32 达 `0.912×`，且 R=4–30 14/15 档超越 4卡 H200）；
  - 验证门禁：全新隔离 JIT cache 下完成 `144/144` 项 GLM53 MoE 单元测试、60 项 `mode=full` 端到端数值/Graph 资格（0 阶段差异，176 + 120+56 二进制一致）及 4卡 EP4 三节点全 15 档抽检（`L34/rk6`、`L03/rk0` 15/15 档提速；重路由 `L44/rk1` 14/15 档快于 PR #824，仅 BS32 `+1.92%`）。
- 重建流程（`TASK_TMP` 指向有足够空间的本地临时目录）：
  ```bash
  MPLCONFIGDIR="$TASK_TMP/matplotlib" python3 models/glm53-flash/scripts/build.py
  python3 scripts/build_index.py
  python3 -m unittest discover -s scripts -p 'test_*.py' -v
  python3 -m unittest discover -s models/glm53-flash/scripts -p 'test_*.py' -v
  python3 scripts/build_site.py
  git diff --check
  ```
