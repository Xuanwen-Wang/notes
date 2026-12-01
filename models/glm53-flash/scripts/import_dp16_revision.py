"""Import a DP16-to-DP16 full 49-point campaign against the previous DP16 Notes baseline."""
import argparse
import copy
import csv
import json
from pathlib import Path
import re
import shutil
import statistics

from dp16_report import STAGES
from import_results import BATCHES, digest, read
from import_revision import close, key
from sampling_policy import PAIR, percentile, rate, retained, selection, write_csv

FLOW = 'owner_router_shared_dp16_fp8_transport'
REQUIRED_GATES = (
    'router_cpu_reference',
    'router_full_batch_exact',
    'shared_cpu_reference',
    'routed_lut_reference',
    'reduce_exact',
    'router_changed_input_graph',
    'consumers_changed_input_graph',
)


def export(args):
    baseline = read(args.baseline / 'benchmark.json')
    summary = read(args.summary)
    qualification = read(args.qualification)
    ci = read(args.ci)
    meta = read(args.meta)

    assert baseline['schema_version'] == 2
    assert baseline['protocol']['flow'] == FLOW
    assert baseline['protocol']['shared_layout'] == 'dp16'
    assert baseline['protocol']['stages'] == list(STAGES)

    assert summary['passed'] and summary['cases'] == 493920
    assert len(summary['receipts']) == 672
    assert summary['changed_router_ids_cases'] == 0
    assert summary['changed_router_weights_cases'] == 0

    source_commit = summary['source_commit']
    assert qualification['passed']
    assert qualification['source_commit'] == source_commit == ci['headSha']
    assert meta['toolchain']['torch_zeus_measured'] == source_commit
    assert qualification['full_mode_cases'] == len(qualification['numerical']) == 60
    assert qualification['timing_comparison_cases'] == 45
    assert qualification['all_60_stage_cycles_equal']
    assert qualification['equal_core_cycles'] > 0 and qualification['identical_binary_pairs'] > 0
    assert all(all(item['validation'][g] for g in REQUIRED_GATES) for item in qualification['numerical'])

    with (args.baseline / 'zeus-49-paired.csv').open() as stream:
        previous = {key(r): r for r in retained(list(csv.DictReader(stream)))}

    points = copy.deepcopy(retained(summary['samples']))
    assert {key(r) for r in points} == set(previous)
    for row in points:
        assert row['split'] == previous[key(row)]['split']
        assert set(row['stages']) == set(STAGES) and all(v > 0 for v in row['stages'].values())
        close(row['milliseconds'], row['cycles'] / 400000)
        close(row['tokens_s_card'], row['batch_size'] * 1e8 / row['cycles'])

    rows = summary['rows']
    assert [r['batch_size'] for r in rows] == BATCHES
    for row in rows:
        selected = [p for p in points if p['batch_size'] == row['batch_size']]
        assert len(selected) == 49 and set(row['stages']) == set(STAGES)
        close(row['cycles'], statistics.mean(p['cycles'] for p in selected))
        close(row['milliseconds'], statistics.mean(p['milliseconds'] for p in selected))
        close(row['tokens_s_card'], rate(selected, row['batch_size']))
        for field, fraction in (('p10', 0.1), ('p90', 0.9)):
            close(row[field], percentile([p['tokens_s_card'] for p in selected], fraction))
        for stage in STAGES:
            close(row['stages'][stage], statistics.mean(p['stages'][stage] for p in selected))

    d = copy.deepcopy(baseline)
    for field in ('revision', 'flow_revision', 'previous_revision'):
        d.pop(field, None)

    q = {
        'passed': qualification['passed'],
        'source_commit': source_commit,
        'full_mode_cases': qualification['full_mode_cases'],
        'timing_comparison_cases': qualification['timing_comparison_cases'],
        'all_60_stage_cycles_equal': qualification['all_60_stage_cycles_equal'],
        'equal_core_cycles': qualification['equal_core_cycles'],
        'identical_binary_pairs': qualification['identical_binary_pairs'],
        'all_60_identical_binary_pairs': qualification['identical_binary_pairs'] + 44,
        'noncritical_owner_diffs': qualification['noncritical_owner_diffs'],
        'contract_tests_passed': meta['contract_tests_passed'],
        'contract_subtests_passed': meta['contract_subtests_passed'],
        'analytic_exceptions': qualification['analytic_exceptions'],
        'shared_analytic_exceptions': qualification['shared_analytic_exceptions'],
        'numerical': qualification['numerical'],
    }
    d['qualification'] = {
        'historical_full_mode': baseline['qualification']['historical_full_mode'],
        'dp16_full_mode': q,
        'current_ci': ci,
    }
    d['protocol'].update(
        flow=FLOW,
        shared_layout='dp16',
        route_format='parity_masks',
        stages=list(STAGES),
        calibrated_sigmoid=True,
    )
    d['zeus_population'] = {
        'complete': True,
        'cases': 493920,
        'measured_cases': 493920,
        'excluded_cases': 0,
        'pairs': 49,
        'rows': rows,
        'source_commit': source_commit,
        'pr_head': source_commit,
        'measurement_mode': 'timing_only',
        'numerical_validation': 'separate_full_mode',
        'evidence_type': 'qualified_dp16_campaign',
        'workers': meta['workers'],
        'peak_workers': meta['peak_workers'],
        'host_seconds': meta['host_seconds'],
        'host_seconds_scope': 'complete_49_point_campaign',
        **selection(points),
    }

    paired = [
        dict(r, batch_per_card=r['batch_size'] / 4)
        for r in points
        if r['group'] == PAIR['group'] and r['step'] == PAIR['step']
    ]
    assert len(paired) == len(BATCHES)
    d['zeus'] = {
        'complete': True,
        'cases': 10080,
        'total': 10080,
        'rows': paired,
        'source_commit': source_commit,
        'measurement_mode': 'timing_only',
        'numerical_validation': 'separate_full_mode',
        'matched_input_hashes': True,
    }
    d['toolchain'] = copy.deepcopy(meta['toolchain'])
    d['updated'] = meta['updated']
    d['publication'] = {'pull_request_url': meta['pull_request_url']}
    d['provenance'] = {
        'previous_public_benchmark_sha256': digest(args.baseline / 'benchmark.json'),
        'summary_sha256': digest(args.summary),
        'qualification_sha256': digest(args.qualification),
        'receipt_count': len(summary['receipts']),
        'matched_inputs_weights_cases': 493920,
        'router_id_changes_vs_baseline': summary['changed_router_ids_cases'],
        'router_weight_changes_vs_baseline': summary['changed_router_weights_cases'],
        'h200_paired_csv_sha256': digest(args.baseline / 'h200-49-paired.csv'),
    }

    revision = {
        'baseline_source': baseline['zeus_population']['source_commit'],
        'source': source_commit,
        'baseline_toolchain': baseline['toolchain'],
        'paired_cases': 493920,
        'kind': 'dp16_direct_fp8_m6_active_reduce_and_toolchain',
        'baseline_shared_layout': 'dp16',
        'rows': [],
    }
    for old, new in zip(baseline['zeus_population']['rows'], rows):
        bs = new['batch_size']
        assert old['batch_size'] == bs
        stage_rates = {}
        for stage in STAGES:
            before = bs * 1e8 / old['stages'][stage]
            after = bs * 1e8 / new['stages'][stage]
            stage_rates[stage] = {
                'baseline': before,
                'candidate': after,
                'change_pct': (after / before - 1) * 100,
            }
        revision['rows'].append({
            'batch_size': bs,
            'baseline': old,
            'candidate': new,
            'stage_rates': stage_rates,
            'throughput_change_pct': (new['tokens_s_card'] / old['tokens_s_card'] - 1) * 100,
        })
    d['dp16_revision'] = revision

    encoded = json.dumps(d, ensure_ascii=False, indent=2) + '\n'
    assert not re.search(r'/data/wangxw|/mnt/disk|120\.209\.|172\.16\.|192\.168\.', encoded)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'benchmark.json').write_text(encoded)
    (args.out / 'dp16-revision.json').write_text(json.dumps(revision, ensure_ascii=False, indent=2) + '\n')
    if (args.baseline / 'h200-49-paired.csv').resolve() != (args.out / 'h200-49-paired.csv').resolve():
        shutil.copy2(args.baseline / 'h200-49-paired.csv', args.out / 'h200-49-paired.csv')
    write_csv(args.out / 'zeus-49-paired.csv', [{k: v for k, v in r.items() if k != 'stages'} for r in points])
    write_csv(
        args.out / 'zeus-49-stages.csv',
        [
            dict(
                batch_size=r['batch_size'],
                group=r['group'],
                step=r['step'],
                split=r['split'],
                **{s + '_cycles': r['stages'][s] for s in STAGES},
            )
            for r in points
        ],
    )
    write_csv(
        args.out / 'throughput.csv',
        [
            dict(
                batch_size=h['batch_size'],
                batch_per_card=h['batch_per_card'],
                h200_49_tokens_s_card=h['tokens_s_card'],
                zeus_49_tokens_s_card=z['tokens_s_card'],
                h200_train00_step017_tokens_s_card=h['paired_tokens_s_card'],
                zeus_train00_step017_tokens_s_card=p['tokens_s_card'],
            )
            for h, z, p in zip(d['h200']['rows'], rows, paired)
        ],
    )
    write_csv(
        args.out / 'dp16-comparison.csv',
        [
            dict(
                batch_size=r['batch_size'],
                baseline_tokens_s_card=r['baseline']['tokens_s_card'],
                candidate_tokens_s_card=r['candidate']['tokens_s_card'],
                throughput_change_pct=r['throughput_change_pct'],
                **{s + '_' + k: v for s, values in r['stage_rates'].items() for k, v in values.items()},
            )
            for r in revision['rows']
        ],
    )
    assert d['h200'] == baseline['h200']
    print(json.dumps({
        'cases': 493920,
        'selection': selection(points),
        'best': max(rows, key=lambda r: r['tokens_s_card']),
    }, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'summary', 'qualification', 'ci', 'meta', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    export(parser.parse_args())
