"""GDN command line for benchmark datasets in upstream layout.

Train on <data-dir>/train.csv, score <data-dir>/test.csv, write model + scores + metrics:

    python cli.py fit-eval --data-dir C:\\cps-envs\\src\\GDN\\data\\msl --out C:\\cps-envs\\runs\\gdn\\msl

Score another CSV with a saved model (metrics are added if it has an 'attack' column):

    python cli.py score --model C:\\cps-envs\\runs\\gdn\\msl\\model.pt --csv some.csv --out scores.csv

Hyperparameters default to upstream run.sh; override with e.g. --epoch 50 --topk 10 --scale minmax.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import adapter as gdn  # noqa: E402

_TYPES = dict(batch=int, epoch=int, slide_win=int, slide_stride=int, dim=int, out_layer_num=int,
              out_layer_inter_dim=int, decay=float, val_ratio=float, topk=int, seed=int, device=str)


def _add_hparams(ap):
    g = ap.add_argument_group('hyperparameters (defaults = upstream run.sh)')
    for k, t in _TYPES.items():
        g.add_argument('--' + k.replace('_', '-'), dest=k, type=t, default=gdn.DEFAULT_HPARAMS[k])
    g.add_argument('--deterministic', action='store_true', help='bitwise-repeatable (torch deterministic algorithms)')
    g.add_argument('--scale', choices=['minmax'], default=None,
                   help='min-max scale features with train statistics (use for raw-unit data; MSL is pre-scaled)')


def _write_scores(det, df, out_csv, normalize, per_feature):
    s = gdn.score_per_feature(det, df, normalize)
    table = s.max(axis=1, skipna=False).rename('gdn_score').to_frame()
    table['gdn_alarm'] = (table['gdn_score'] > det.threshold).astype(int)
    if 'attack' in df.columns:
        table['attack'] = df['attack']
    if per_feature:
        table = table.join(s.add_prefix('err_'))
    table.to_csv(out_csv)
    return table


def _print_metrics(tag, m):
    for k in ('best', 'val'):
        v = m[k]
        print(f"[{tag:8s} {k:4s}] F1={v['f1']:.4f} precision={v['precision']:.4f} recall={v['recall']:.4f} "
              f"AUC={v['auc']:.4f} threshold={v['threshold']:.4f}")


def cmd_fit_eval(a):
    train_df, test_df, features = gdn.load_dataset_dir(a.data_dir)
    hp = {k: getattr(a, k) for k in _TYPES}
    hp.update(deterministic=a.deterministic, scale=a.scale)
    os.makedirs(a.out, exist_ok=True)
    print(f'{len(features)} features, train {train_df.shape}, test {None if test_df is None else test_df.shape}')
    t0 = time.time()
    det = gdn.fit(train_df, features, **hp)
    h = det.history
    print(f"fit: {h['epochs_run']}/{hp['epoch']} epochs in {h['train_time_s']:.1f}s on {det.device}, "
          f"peak GPU mem {h['peak_gpu_mem_mb']} MB, val threshold {det.threshold:.4f}")
    gdn.save(det, os.path.join(a.out, 'model.pt'))
    summary = {'data_dir': os.path.abspath(a.data_dir), 'n_features': len(features), 'hparams': det.hparams,
               'threshold': det.threshold, **{k: v for k, v in h.items() if k != 'train_loss'}}
    if test_df is not None:
        _write_scores(det, test_df, os.path.join(a.out, 'scores.csv'), a.normalize, a.per_feature)
        if 'attack' in test_df.columns:
            summary['metrics'] = {}
            for norm in ('upstream', 'val'):
                m = gdn.evaluate(det, test_df, normalize=norm)
                summary['metrics'][norm] = m
                _print_metrics(norm, m)
            m = summary['metrics']['upstream']
            print(f"test attack fraction {m['attack_fraction']:.3f} -> trivial all-positive F1 {m['all_positive_f1']:.4f}")
    summary['total_time_s'] = round(time.time() - t0, 2)
    with open(os.path.join(a.out, 'metrics.json'), 'w') as f:
        json.dump(summary, f, indent=2)
    print(f'wrote {a.out}')


def cmd_score(a):
    import pandas as pd
    det = gdn.load(a.model, device=a.device)
    df = pd.read_csv(a.csv, sep=',', index_col=0)
    _write_scores(det, df, a.out, a.normalize, a.per_feature)
    print(f'scored {len(df)} rows on {det.device} -> {a.out}')
    if 'attack' in df.columns:
        _print_metrics(a.normalize, gdn.evaluate(det, df, normalize=a.normalize))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('fit-eval', help='train on train.csv, score test.csv')
    p.add_argument('--data-dir', required=True, help='folder with list.txt, train.csv, test.csv')
    p.add_argument('--out', required=True, help='output folder (model.pt, scores.csv, metrics.json)')
    _add_hparams(p)

    p2 = sub.add_parser('score', help='score a CSV with a saved model')
    p2.add_argument('--model', required=True)
    p2.add_argument('--csv', required=True)
    p2.add_argument('--out', required=True, help='output CSV')
    p2.add_argument('--device', default=None)

    for q in (p, p2):
        q.add_argument('--normalize', choices=['upstream', 'val'], default='upstream',
                       help="error normalisation for scores.csv: 'upstream' = stats of the scored data "
                            "(as the paper code), 'val' = validation stats (causal)")
        q.add_argument('--per-feature', action='store_true', help='also write per-feature error scores')

    a = ap.parse_args(argv)
    return {'fit-eval': cmd_fit_eval, 'score': cmd_score}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
