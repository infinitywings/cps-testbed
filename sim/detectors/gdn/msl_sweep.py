"""Seed sweep on a dataset dir (default: the MSL demo) on several devices, plus a forward-parity check
(one trained model scored on CPU and on CUDA). Produces the numbers in README "Results".

    python msl_sweep.py --data-dir C:\\cps-envs\\src\\GDN\\data\\msl --out C:\\cps-envs\\runs\\gdn\\sweep \\
        --seeds 0,1,2,3,4,5 --devices cuda,cpu
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402
import torch  # noqa: E402
import adapter as gdn  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data-dir', required=True)
    ap.add_argument('--out', required=True, help='output prefix (<out>.json, <out>.model.pt)')
    ap.add_argument('--seeds', default='0,1,2,3,4,5')
    ap.add_argument('--devices', default='cuda,cpu')
    ap.add_argument('--nondeterministic', action='store_true', help='upstream default (no deterministic algorithms)')
    a = ap.parse_args()

    train_df, test_df, feats = gdn.load_dataset_dir(a.data_dir)
    seeds = [int(s) for s in a.seeds.split(',')]
    devices = a.devices.split(',')
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    rows = []
    for dev in devices:
        for seed in seeds:
            t0 = time.time()
            det = gdn.fit(train_df, feats, seed=seed, device=dev, deterministic=not a.nondeterministic)
            r = {'device': dev, 'seed': seed, 'epochs': det.history['epochs_run'],
                 'train_s': det.history['train_time_s'], 'peak_mb': det.history['peak_gpu_mem_mb']}
            for norm in ('upstream', 'val'):
                m = gdn.evaluate(det, test_df, normalize=norm)
                for k in ('best', 'val'):
                    for q in ('f1', 'precision', 'recall', 'auc'):
                        r[f'{norm}.{k}.{q}'] = m[k][q]
            r['wall_s'] = round(time.time() - t0, 2)
            rows.append(r)
            print(json.dumps(r), flush=True)
            if not os.path.exists(a.out + '.model.pt'):
                gdn.save(det, a.out + '.model.pt')

    if torch.cuda.is_available():
        cpu, gpu = gdn.load(a.out + '.model.pt', device='cpu'), gdn.load(a.out + '.model.pt', device='cuda')
        pc, pg = gdn.score_per_feature(cpu, test_df), gdn.score_per_feature(gpu, test_df)
        par = {'max_abs_perfeature_score_diff': float(np.nanmax(np.abs(pc.to_numpy() - pg.to_numpy()))),
               'cpu': gdn.evaluate(cpu, test_df), 'cuda': gdn.evaluate(gpu, test_df)}
        print('PARITY', json.dumps(par), flush=True)
        rows.append({'parity': par})

    print('\nmean +- std over seeds')
    keys = [k for k in rows[0] if '.' in k] + ['epochs', 'train_s']
    for dev in devices:
        R = [r for r in rows if r.get('device') == dev]
        print(dev)
        for k in keys:
            v = np.array([r[k] for r in R], float)
            print(f'  {k:26s} {v.mean():.4f} +- {v.std():.4f}')
    with open(a.out + '.json', 'w') as f:
        json.dump(rows, f, indent=1)


if __name__ == '__main__':
    main()
