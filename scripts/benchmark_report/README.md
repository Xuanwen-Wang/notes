# 共享性能报告脚本库（`scripts/benchmark_report`）

本目录沉淀 Notes 仓库中**可跨模型、跨拓扑、跨会话复用**的交互图表、表格与静态图构建脚本，避免后续频繁迭代 HTML 报告（如新增 EP8/EP16 拓扑、调整横轴为 `req/card`、增加优化轮次对比曲线）时重复复制 `build.py` / `charts.js` / `charts.css`。

## 1. 目录结构

```text
scripts/benchmark_report/
├── __init__.py                     # 统一公共 API 导出与共享资产读取
├── charts.py                       # 静态 Matplotlib PNG/SVG + 交互 SVG JSON 载荷生成
├── tables.py                       # 表格 HTML 渲染、CSV 导出、百分比格式化、安全 JSON 转义
├── assets/
│   ├── interactive_charts.js       # 无第三方依赖的交互 SVG 渲染器（含横轴映射、分界线、比值子图）
│   └── interactive_charts.css      # 统一的图表、读数卡、表格与打印样式
├── test_benchmark_report.py        # 单元测试（纯标准库测试在 CI 中始终运行；Matplotlib 测试本地自动启用）
└── README.md                       # 本说明文档
```

## 2. 边界约定（共享层 vs 模型层）

- **共享层（本目录）**只依赖 Python 标准库对外导入（`matplotlib` 在调用 `render_interactive_chart` 时按需懒加载），因此不会破坏 `.github/workflows/pages.yml` 的纯标准库 CI 检查。
- **模型层**（如 `models/glm53-flash/scripts/build.py`）只负责读取本模型公开数据（`data/*.json`、`data/*.csv`）、准备曲线序列和文字结论，再调用本库生成图表与表格，最后用 `scripts/site_utils.py` 的 `write_article(...)` 写入 `articles/`。
- **禁止直接手改 `articles/` 下的生成产物**：改数据或模板后重新运行对应模型的 `build.py` 与根目录 `scripts/build_site.py`。

## 3. 快速复用示例

```python
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from scripts.benchmark_report import (
    load_shared_css,
    load_shared_js,
    render_interactive_chart,
    render_table,
)

reqs = list(range(4, 33, 2))
fig_html = render_interactive_chart(
    name="ep4-vs-ep8-throughput",
    lines=[
        ("zeus_ep4", "4× Zeus EP4 (DP16 v4)", reqs, ep4_toks),
        ("zeus_ep8", "8× Zeus EP8 (DP32 基线)", reqs, ep8_toks),
        ("h200", "4× H200 EP4 (参考)", reqs, h200_toks),
    ],
    ylabel="tokens/s/card",
    title="同 req/card 下 EP4 与 EP8 计算吞吐对比",
    assets_dir=MODEL_ROOT / "assets",
    kicker="EP4 (4 CARD) VS EP8 (8 CARD) · COMPUTE-ONLY",
    footer_html="横轴：req/card（4–32，步长 2）",
    x_axis=dict(
        label="req/card（每卡请求数）",
        selectLabel="req/card ",
        readoutPrefix="req/card ",
        secondaryMeta=[
            dict(label="4卡 BS", scale=4),
            dict(label="8卡 BS", scale=8),
            dict(label="EP8 数据", byX={str(r): ("冻结 BS128" if r <= 16 else "B1 拼接 BS256") for r in reqs}),
        ],
    ),
    regime_split=dict(x=17, leftLabel="R≤16：原冻结 BS128", rightLabel="R≥18：EP8 B1 拼接 BS256"),
    ratio=dict(
        numerator="zeus_ep8",
        denominator="zeus_ep4",
        label="8× Zeus EP8 / 4× Zeus EP4",
        compareSubject="4× Zeus EP4",
    ),
    labels=True,
    initial_x=20,
)
```

### 支持的关键配置项

| 参数 | 作用 |
| --- | --- |
| `x_axis` | 配置主横轴标签（如 `req/card`）、下拉框前缀、读数卡副行（按倍乘 `scale` 展示 `4卡 BS`/`8卡 BS`，或按 `byX` 展示数据口径标签）。 |
| `top_axis` | 可选的 Matplotlib 顶部辅助坐标轴（仅用于静态导出 PNG/SVG）。 |
| `regime_split` | 可选纵向分界线 + 右侧淡色背景区（如 `x=17` 标示 `R≤16` 冻结数据与 `R≥18` B1 拼接数据的边界），在静态图和交互 SVG 中同步绘制。 |
| `ratio` | 可选底部比值柱图（如 `EP8 / EP4` 或 `Zeus / H200`），始终基于全精度源序列相除，不因隐藏折线而失真。 |
| `initial_visible` | 指定页面打开时默认勾选的曲线 key；未勾选曲线仍保留在图例中，随时可一键开启对照。 |
| `zero_baseline` | `False` 时默认自动收紧纵轴范围并显式提示“非零起点”，用户可在页面勾选恢复从 0 开始。 |
| `linear_ref` | 可选线性增长参考虚线（如 `dict(label='线性参考 R / 4', base=4)`）。 |

## 4. 后续迭代常见改动指南

1. **在 GLM-5.3 页面新增一条优化曲线**（例如 `8× Zeus EP8 optimized-v5` 或 `8× H200 EP8`）：
   - 将审计后的公开 JSON/CSV 放到 `models/glm53-flash/data/`；
   - 在 `models/glm53-flash/scripts/build.py` 的 `lines` 中追加一条 `(key, label, reqs, ys)`（或在 `PALETTE` / `palette=` 指定颜色）；
   - 运行重建与校验命令即可同时刷新 PNG、SVG、交互 HTML 与站点首页。
2. **给新模型新建同类性能页面**：
   - 在 `models/<model>/scripts/build.py` 中直接 `from scripts.benchmark_report import ...`；
   - 在模板中内嵌 `load_shared_css()` 和 `load_shared_js()`（保持离线可读、零 CDN 依赖）；
   - 在根目录 `catalog.json` 注册文章 ID 与 `resources`。

## 5. 本地验证命令

```bash
# 1. 运行共享库与站点脚本测试（含标准库 + 本地 Matplotlib 测试）
python3 -m unittest discover -s scripts -p 'test_*.py' -v

# 2. 运行模型脚本测试并重建 GLM-5.3 页面（TASK_TMP 指向本地临时目录）
python3 -m unittest discover -s models/glm53-flash/scripts -p 'test_*.py' -v
MPLCONFIGDIR="$TASK_TMP/matplotlib" python3 models/glm53-flash/scripts/build.py

# 3. 同步首页、校验全部内链与锚点并构建 dist/
python3 scripts/build_site.py
git diff --check
```
