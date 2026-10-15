"""Cross-platform replacement for upstream run.sh (same defaults).

    python run.py cpu msl --data-dir C:\\cps-envs\\src\\GDN\\data\\msl
    python run.py 0   msl --data-dir C:\\cps-envs\\src\\GDN\\data\\msl     # GPU 0

Anything after the known options is passed through to main.py and overrides the defaults,
e.g. ``python run.py 0 msl -epoch 5``. Outputs go to ./pretrained/<dataset>/ and
./results/<dataset>/ next to this file (both gitignored), exactly like run.sh did relative to
the upstream repo root.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Defaults copied verbatim from upstream run.sh (commit 9853899).
RUN_SH_DEFAULTS = {
    '-random_seed': 5,
    '-batch': 32,
    '-slide_win': 5,
    '-dim': 64,
    '-out_layer_num': 1,
    '-slide_stride': 1,
    '-topk': 5,
    '-out_layer_inter_dim': 128,
    '-val_ratio': 0.2,
    '-decay': 0,
    '-epoch': 30,
    '-report': 'best',
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('gpu', help="GPU id (sets CUDA_VISIBLE_DEVICES) or 'cpu'")
    ap.add_argument('dataset', help='dataset name (used for output folders and the default data dir)')
    ap.add_argument('--data-dir', default='',
                    help='dataset dir with list.txt/train.csv/test.csv (default: ./data/<dataset>, '
                         'or $GDN_DATA_ROOT/<dataset> if that env var is set)')
    args, passthrough = ap.parse_known_args(argv)

    data_dir = args.data_dir
    if not data_dir and os.environ.get('GDN_DATA_ROOT'):
        data_dir = os.path.join(os.environ['GDN_DATA_ROOT'], args.dataset)
    if data_dir:
        data_dir = os.path.abspath(data_dir)

    opts = dict(RUN_SH_DEFAULTS)
    opts.update({'-dataset': args.dataset, '-save_path_pattern': args.dataset, '-comment': args.dataset})
    if data_dir:
        opts['-data_dir'] = data_dir

    env = dict(os.environ)
    if args.gpu == 'cpu':
        opts['-device'] = 'cpu'
    else:
        env['CUDA_VISIBLE_DEVICES'] = args.gpu
        opts['-device'] = 'cuda'

    cmd = [sys.executable, os.path.join(HERE, 'main.py')]
    for k, v in opts.items():
        cmd += [k, str(v)]
    cmd += passthrough  # later flags win in argparse
    print('+', ' '.join(cmd), flush=True)
    return subprocess.call(cmd, cwd=HERE, env=env)


if __name__ == '__main__':
    sys.exit(main())
