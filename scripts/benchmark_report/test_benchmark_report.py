"""Unit tests for the shared scripts.benchmark_report package."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.benchmark_report import (  # noqa: E402
    build_chart_config,
    compute_ratio_series,
    escape_json_for_script,
    format_pct,
    load_shared_css,
    load_shared_js,
    namespace_svg_ids,
    normalize_series,
    render_interactive_chart,
    render_table,
    write_csv_rows,
)

HAS_MATPLOTLIB = importlib.util.find_spec('matplotlib') is not None


class SharedReportStdlibTest(unittest.TestCase):
    def test_render_table_and_format_pct(self):
        html_out = render_table(['R/card', 'Delta'], [[4, format_pct(-10.42)], [6, format_pct(None)]], 'Caption')
        self.assertIn('<caption>Caption</caption>', html_out)
        self.assertIn('<th scope="col">R/card</th>', html_out)
        self.assertIn('<td>-10.42%</td>', html_out)
        self.assertIn('<td>—</td>', html_out)

    def test_normalize_and_ratio_series(self):
        series = normalize_series([
            ('zeus_ep4', '4× Zeus EP4', [4, 8, 16], [855.1, 1166.3, 1502.3]),
            dict(key='zeus_ep8', label='8× Zeus EP8', x=[4, 8, 16], y=[766.1, 1027.3, 1226.5], dashed=True),
            dict(key='previous', label='Prev', x=[4, 8, 16], y=[800.0, 1100.0, 1400.0], dashed=True),
        ])
        self.assertTrue(series[0]['labelPoints'])
        self.assertTrue(series[1]['labelPoints'])
        self.assertFalse(series[2]['labelPoints'])
        cfg, xs, ratios = compute_ratio_series(series, dict(
            numerator='zeus_ep8', denominator='zeus_ep4', label='EP8 / EP4',
        ))
        self.assertEqual(xs, [4, 8, 16])
        self.assertAlmostEqual(ratios[0], 766.1 / 855.1, places=9)
        self.assertEqual(cfg['label'], 'EP8 / EP4')

    def test_public_docs_have_no_private_paths(self):
        import re
        repo = Path(__file__).resolve().parents[2]
        pattern = re.compile(r'(?<![\w.-])/(?:data|mnt|home)/')
        for rel in (
            'scripts/benchmark_report/README.md',
            'models/glm53-flash/README.md',
            'models/glm53-flash/data/ep8-b1-21-summary.json',
        ):
            text = (repo / rel).read_text(encoding='utf-8')
            self.assertIsNone(pattern.search(text), f'{rel} leaked an absolute host path')

    def test_chart_config_and_script_escaping(self):
        series = normalize_series([('zeus_ep8', '8× Zeus EP8', [4, 16, 32], [766.1, 1226.5, 1208.2])])
        cfg = build_chart_config(
            series,
            title='A </script> Title',
            ylabel='tokens/s/card',
            initial_x=16,
            zero_baseline=False,
            x_axis=dict(label='req/card', readoutPrefix='req/card '),
            regime_split=dict(x=17, leftLabel='BS128', rightLabel='B1 BS256'),
        )
        encoded = escape_json_for_script(cfg)
        self.assertNotIn('</script>', encoded)
        parsed = json.loads(encoded)
        self.assertEqual(parsed['initialX'], 16)
        self.assertFalse(parsed['zeroBaseline'])
        self.assertEqual(parsed['regimeSplit']['x'], 17)

    def test_namespace_svg_ids_isolates_collisions(self):
        raw = '<?xml?><svg width="10"><defs><clipPath id="p0"/></defs><g clip-path="url(#p0)"><use xlink:href="#p0"/></g></svg>'
        scoped = namespace_svg_ids(raw, 'figA', 'Demo <Chart>')
        self.assertTrue(scoped.startswith('<svg role="img" aria-label="Demo &lt;Chart&gt;" '))
        self.assertIn('id="figA-p0"', scoped)
        self.assertIn('url(#figA-p0)', scoped)
        self.assertIn('xlink:href="#figA-p0"', scoped)

    def test_shared_assets_and_csv_writer(self):
        self.assertIn('interactive-chart', load_shared_css())
        self.assertIn('regimeSplit', load_shared_js())
        self.assertNotIn('visible.length', load_shared_js())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'out.csv'
            write_csv_rows(path, [dict(req=4, val=1.5), dict(req=6, val=2.5)])
            lines = path.read_text(encoding='utf-8').splitlines()
            self.assertEqual(lines, ['req,val', '4,1.5', '6,2.5'])

    @unittest.skipUnless(HAS_MATPLOTLIB, 'matplotlib not installed')
    def test_render_interactive_chart_generates_png_svg_and_figure(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / 'assets'
            fig = render_interactive_chart(
                'demo-ep4-ep8',
                [
                    ('zeus_ep4', '4× Zeus EP4', [4, 16, 32], [855.1, 1502.3, 1716.7]),
                    ('zeus_ep8', '8× Zeus EP8', [4, 16, 32], [766.1, 1226.5, 1208.2]),
                ],
                'tokens/s/card',
                'EP4 vs EP8 Demo',
                assets_dir=assets,
                kicker='EP4 VS EP8',
                footer_html='demo footer',
                x_axis=dict(label='req/card', selectLabel='req/card ', readoutPrefix='req/card '),
                ratio=dict(numerator='zeus_ep8', denominator='zeus_ep4', label='EP8 / EP4'),
                regime_split=dict(x=17, leftLabel='R≤16 冻结 BS128', rightLabel='R≥18 B1 BS256'),
                labels=True,
                initial_x=16,
            )
            self.assertTrue((assets / 'demo-ep4-ep8.png').is_file())
            self.assertTrue((assets / 'demo-ep4-ep8.svg').is_file())
            self.assertIn('id="chart-demo-ep4-ep8"', fig)
            self.assertIn('"regimeSplit"', fig)
            self.assertIn('"ratio"', fig)


if __name__ == '__main__':
    unittest.main()
