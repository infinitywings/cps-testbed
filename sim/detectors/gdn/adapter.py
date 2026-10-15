"""Benchmark adapter around the ported upstream GDN code.

    import adapter as gdn                       # (this folder on sys.path, or importlib by path)
    det = gdn.fit(train_df, feature_list, epoch=30, device='cuda')
    s   = gdn.score(det, test_df)               # pd.Series, one anomaly score per row of test_df
    y   = gdn.predict(det, test_df)             # 0/1 with the validation-max threshold
    m   = gdn.evaluate(det, test_df)            # upstream 'best' and 'val' P/R/F1 (needs 'attack')
    gdn.save(det, 'model.pt'); det = gdn.load('model.pt')

The model, training loop, error scores and metrics are the upstream functions (models/, train.py,
evaluate.py, util/); this module only wires them to DataFrames. With the same seed, the same data and
``deterministic=True`` it reproduces main.py's numbers exactly (see README).

Scoring follows upstream evaluate.get_err_scores: per feature, |prediction - truth| is robustly
normalised ((err - median) / (IQR + 1e-2)), smoothed over the current and 3 previous steps, and the
per-timestep score is the max over features (topk=1, as upstream main.py). Upstream takes median/IQR
from the data being scored (transductive). ``normalize='val'`` takes them from the validation split
instead, so a score at time t depends only on data up to t (needed for online / attacker-in-the-loop use).
The threshold is upstream's: the max smoothed score over the validation split.

The upstream modules use flat top-level imports (util, models, datasets, train, test), so this file
puts its own folder first on sys.path and checks that those names resolve here.
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
import time
from dataclasses import dataclass, field
from typing import Optional, Sequence

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
from torch.utils.data import DataLoader, Subset  # noqa: E402

import util.env as _env  # noqa: E402
from util.preprocess import build_loc_net, construct_data  # noqa: E402
from datasets.TimeDataset import TimeDataset  # noqa: E402
from models.GDN import GDN  # noqa: E402
import train as _train_mod  # noqa: E402
import test as _test_mod  # noqa: E402
from evaluate import get_err_scores, get_best_performance_data, get_val_performance_data  # noqa: E402

for _m in (_env, _train_mod, _test_mod):
    if not os.path.abspath(_m.__file__).startswith(HERE):
        raise ImportError(f'GDN adapter: module {_m.__name__!r} resolved to {_m.__file__}, not {HERE}; '
                          'another package with that name shadows the vendored GDN code')

FORMAT_VERSION = 1

# Defaults = upstream run.sh (commit 9853899). Model/training hyperparameters keep upstream names.
DEFAULT_HPARAMS = dict(
    batch=32, epoch=30, slide_win=5, slide_stride=1, dim=64, out_layer_num=1, out_layer_inter_dim=128,
    decay=0.0, val_ratio=0.2, topk=5, seed=5,
    device=None,          # None -> 'cuda' if available else 'cpu'
    deterministic=False,  # torch.use_deterministic_algorithms; needed for bitwise-repeatable runs
    scale=None,           # None (upstream: data already normalised) or 'minmax' (fit on train, like scripts/process_swat.py)
)


@dataclass
class GDNDetector:
    net: GDN
    feature_list: list
    hparams: dict
    edge_index: torch.Tensor
    val_pred: np.ndarray          # (n_val, F) predictions of the best model on the validation split
    val_gt: np.ndarray            # (n_val, F) ground truth of the validation split
    threshold: float              # upstream 'val' threshold: max smoothed score on validation
    scaler: Optional[dict] = None  # {'min': [...], 'scale': [...]} if scale='minmax'
    history: dict = field(default_factory=dict)

    @property
    def device(self):
        return next(self.net.parameters()).device

    @property
    def slide_win(self):
        return int(self.hparams['slide_win'])


# ----------------------------------------------------------------------------------------------- helpers

def _resolve_device(device):
    if device is None:
        return 'cuda' if torch.cuda.is_available() else 'cpu'
    return str(device)


def _seed_all(seed, deterministic):
    # same calls, same order as upstream main.py __main__
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    if deterministic:
        os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')
        torch.use_deterministic_algorithms(True)


def _fc_struc(feature_list):
    # = util.net_struct.get_fc_graph_struc, from a list instead of list.txt
    return {ft: [o for o in feature_list if o != ft] for ft in feature_list}


def _check_frame(df, feature_list, what):
    missing = [f for f in feature_list if f not in df.columns]
    if missing:
        raise KeyError(f'{what}: columns missing: {missing}')
    bad = df[feature_list].isna().any()
    if bad.any():
        raise ValueError(f'{what}: NaNs in {list(bad[bad].index)}')


def _apply_scaler(df, feature_list, scaler):
    if scaler is None:
        return df
    out = df.copy()
    lo = np.asarray(scaler['min'], dtype=np.float64)
    sc = np.asarray(scaler['scale'], dtype=np.float64)
    out[feature_list] = (df[feature_list].to_numpy(dtype=np.float64) - lo) / sc
    return out


def _fit_minmax(df, feature_list):
    x = df[feature_list].to_numpy(dtype=np.float64)
    lo, hi = x.min(axis=0), x.max(axis=0)
    rng = hi - lo
    rng[rng == 0] = 1.0  # sklearn MinMaxScaler convention for constant columns
    return {'min': lo.tolist(), 'scale': rng.tolist()}


def _get_loaders(train_dataset, batch, val_ratio):
    # identical to upstream main.Main.get_loaders (contiguous val block at a random start)
    dataset_len = int(len(train_dataset))
    train_use_len = int(dataset_len * (1 - val_ratio))
    val_use_len = int(dataset_len * val_ratio)
    val_start_index = random.randrange(train_use_len)
    indices = torch.arange(dataset_len)
    train_sub_indices = torch.cat([indices[:val_start_index], indices[val_start_index + val_use_len:]])
    val_sub_indices = indices[val_start_index:val_start_index + val_use_len]
    train_dl = DataLoader(Subset(train_dataset, train_sub_indices), batch_size=batch, shuffle=True)
    val_dl = DataLoader(Subset(train_dataset, val_sub_indices), batch_size=batch, shuffle=False)
    return train_dl, val_dl, (val_start_index, val_use_len)


@torch.no_grad()
def _predict(net, dataloader, device):
    """Same math as upstream test.test (eval mode, no grad), but returns numpy and concatenates once."""
    net.eval()
    preds, gts = [], []
    for x, y, _labels, edge_index in dataloader:
        x, edge_index = x.to(device).float(), edge_index.to(device).float()
        preds.append(net(x, edge_index).float().cpu())
        gts.append(y.float())
    return torch.cat(preds).numpy(), torch.cat(gts).numpy()


def _robust_scores(pred, gt, stats=None):
    """Per-feature smoothed error scores, shape (F, T). stats=None -> upstream (stats from this data)."""
    if stats is None:
        return np.vstack([get_err_scores((pred[:, i], gt[:, i]), (pred[:, i], gt[:, i]))
                          for i in range(pred.shape[1])])
    med, iqr = stats
    delta = np.abs(pred.astype(np.float64) - gt.astype(np.float64))      # (T, F)
    err = (delta - med) / (np.abs(iqr) + 1e-2)                            # epsilon as upstream
    sm = np.zeros_like(err)
    before_num = 3
    for t in range(before_num, len(err)):                                # same smoothing as upstream
        sm[t] = err[t - before_num:t + 1].mean(axis=0)
    return sm.T


def _val_stats(det):
    from scipy.stats import iqr as _iqr
    delta = np.abs(det.val_pred.astype(np.float64) - det.val_gt.astype(np.float64))
    return np.median(delta, axis=0), _iqr(delta, axis=0)


def _windows(det, df, labels=0):
    _check_frame(df, det.feature_list, 'score')
    df = _apply_scaler(df, det.feature_list, det.scaler)
    if len(df) <= det.slide_win:
        raise ValueError(f'need more than slide_win={det.slide_win} rows, got {len(df)}')
    indata = construct_data(df, list(det.feature_list), labels=labels)
    cfg = {'slide_win': det.slide_win, 'slide_stride': det.hparams['slide_stride']}
    ds = TimeDataset(indata, det.edge_index, mode='test', config=cfg)
    return DataLoader(ds, batch_size=int(det.hparams['batch']), shuffle=False, num_workers=0)


# ----------------------------------------------------------------------------------------------- API

def fit(train_df: pd.DataFrame, feature_list: Sequence[str], **hparams) -> GDNDetector:
    """Train GDN on normal data. ``train_df`` rows are time steps; an 'attack' column is ignored."""
    unknown = set(hparams) - set(DEFAULT_HPARAMS)
    if unknown:
        raise TypeError(f'unknown hyperparameters: {sorted(unknown)}')
    hp = {**DEFAULT_HPARAMS, **hparams}
    hp['device'] = _resolve_device(hp['device'])
    feature_list = [str(f) for f in feature_list]
    if len(set(feature_list)) != len(feature_list):
        raise ValueError('duplicate names in feature_list')
    if hp['topk'] >= len(feature_list):
        raise ValueError(f"topk={hp['topk']} must be < number of features ({len(feature_list)})")

    _seed_all(int(hp['seed']), bool(hp['deterministic']))
    _env.set_device(hp['device'])
    t0 = time.time()

    train = train_df.drop(columns=['attack']) if 'attack' in train_df.columns else train_df
    _check_frame(train, feature_list, 'fit')
    scaler = _fit_minmax(train, feature_list) if hp['scale'] == 'minmax' else None
    if hp['scale'] not in (None, 'minmax'):
        raise ValueError("scale must be None or 'minmax'")
    train = _apply_scaler(train, feature_list, scaler)

    feature_map = list(feature_list)
    edge_index = torch.tensor(build_loc_net(_fc_struc(feature_list), list(train.columns), feature_map=feature_map),
                              dtype=torch.long)
    cfg = {'slide_win': hp['slide_win'], 'slide_stride': hp['slide_stride']}
    train_ds = TimeDataset(construct_data(train, feature_map, labels=0), edge_index, mode='train', config=cfg)
    train_dl, val_dl, val_span = _get_loaders(train_ds, int(hp['batch']), float(hp['val_ratio']))

    net = GDN([edge_index], len(feature_map), dim=hp['dim'], input_dim=hp['slide_win'],
              out_layer_num=hp['out_layer_num'], out_layer_inter_dim=hp['out_layer_inter_dim'],
              topk=hp['topk']).to(hp['device'])

    if hp['device'].startswith('cuda'):
        torch.cuda.reset_peak_memory_stats()
    fd, ckpt = tempfile.mkstemp(suffix='.pt', prefix='gdn_best_')
    os.close(fd)
    try:
        cfg_train = {'seed': hp['seed'], 'epoch': hp['epoch'], 'decay': hp['decay']}
        losses = _train_mod.train(net, ckpt, config=cfg_train, train_dataloader=train_dl, val_dataloader=val_dl,
                                  feature_map=feature_map, test_dataloader=None, test_dataset=None,
                                  train_dataset=train_ds, dataset_name='')
        net.load_state_dict(torch.load(ckpt, map_location=hp['device'], weights_only=True))
    finally:
        os.remove(ckpt)
    train_time = time.time() - t0

    val_pred, val_gt = _predict(net, val_dl, hp['device'])
    det = GDNDetector(net=net, feature_list=feature_list, hparams=hp, edge_index=edge_index,
                      val_pred=val_pred, val_gt=val_gt, threshold=float('nan'), scaler=scaler)
    det.threshold = float(np.max(_robust_scores(val_pred, val_gt)))  # upstream: max(normal_scores)
    det.history = {
        'train_loss': losses,
        'epochs_run': len(losses) // max(len(train_dl), 1),
        'train_time_s': round(train_time, 2),
        'n_train_windows': len(train_dl.dataset), 'n_val_windows': len(val_dl.dataset),
        'val_start_window': val_span[0],
        'peak_gpu_mem_mb': (round(torch.cuda.max_memory_allocated() / 2**20, 1)
                            if hp['device'].startswith('cuda') else None),
    }
    return det


def score_per_feature(det: GDNDetector, df: pd.DataFrame, normalize: str = 'upstream') -> pd.DataFrame:
    """Smoothed per-feature error scores, indexed like ``df`` (first slide_win rows NaN)."""
    if normalize not in ('upstream', 'val'):
        raise ValueError("normalize must be 'upstream' or 'val'")
    _env.set_device(str(det.device))
    pred, gt = _predict(det.net, _windows(det, df), det.device)
    sc = _robust_scores(pred, gt, None if normalize == 'upstream' else _val_stats(det))  # (F, T)
    out = pd.DataFrame(np.nan, index=df.index, columns=det.feature_list)
    out.iloc[det.slide_win:, :] = sc.T
    return out


def score(det: GDNDetector, df: pd.DataFrame, normalize: str = 'upstream') -> pd.Series:
    """Per-timestep anomaly score (max over features, = upstream topk=1), indexed like ``df``.
    The first slide_win rows have no forecast and are NaN."""
    s = score_per_feature(det, df, normalize).max(axis=1, skipna=False)
    s.name = 'gdn_score'
    return s


def predict(det: GDNDetector, df: pd.DataFrame, normalize: str = 'upstream') -> pd.Series:
    """0/1 alarms using the validation-max threshold (rows without a score -> 0)."""
    s = score(det, df, normalize)
    return (s > det.threshold).astype(int).rename('gdn_alarm')


def evaluate(det: GDNDetector, df: pd.DataFrame, normalize: str = 'upstream', label_col: str = 'attack') -> dict:
    """Upstream metrics on a labelled frame: 'best' (best F1 over 400 rank thresholds, an oracle) and
    'val' (threshold = max validation score). Uses upstream evaluate.py functions unchanged."""
    if label_col not in df.columns:
        raise KeyError(f'no {label_col!r} column')
    per_feat = score_per_feature(det, df, normalize).iloc[det.slide_win:].to_numpy().T   # (F, T)
    labels = df[label_col].iloc[det.slide_win:].astype(float).tolist()
    normal = _robust_scores(det.val_pred, det.val_gt)
    names = ['f1', 'precision', 'recall', 'auc', 'threshold']
    best = get_best_performance_data(per_feat, list(labels), topk=1)
    val = get_val_performance_data(per_feat, normal, list(labels), topk=1)
    pos = float(np.mean(labels))
    return {'best': dict(zip(names, map(float, best))), 'val': dict(zip(names, map(float, val))),
            'normalize': normalize, 'n_scored': len(labels), 'attack_fraction': pos,
            'all_positive_f1': 2 * pos / (1 + pos) if pos > 0 else 0.0}


def save(det: GDNDetector, path: str) -> None:
    hp = dict(det.hparams)
    torch.save({
        'format_version': FORMAT_VERSION,
        'state_dict': det.net.state_dict(),
        'feature_list': list(det.feature_list),
        'hparams': hp,
        'edge_index': det.edge_index,
        'val_pred': torch.from_numpy(np.ascontiguousarray(det.val_pred)),
        'val_gt': torch.from_numpy(np.ascontiguousarray(det.val_gt)),
        'threshold': det.threshold,
        'scaler': det.scaler,
        'history': {k: v for k, v in det.history.items() if k != 'train_loss'},
    }, path)


def load(path: str, device: Optional[str] = None) -> GDNDetector:
    blob = torch.load(path, map_location='cpu', weights_only=True)
    if blob.get('format_version') != FORMAT_VERSION:
        raise ValueError(f"unsupported GDN checkpoint format {blob.get('format_version')!r}")
    hp = dict(blob['hparams'])
    hp['device'] = _resolve_device(device or hp.get('device'))
    if hp['device'].startswith('cuda') and not torch.cuda.is_available():
        hp['device'] = 'cpu'
    _env.set_device(hp['device'])
    net = GDN([blob['edge_index']], len(blob['feature_list']), dim=hp['dim'], input_dim=hp['slide_win'],
              out_layer_num=hp['out_layer_num'], out_layer_inter_dim=hp['out_layer_inter_dim'], topk=hp['topk'])
    net.load_state_dict(blob['state_dict'])
    net.to(hp['device']).eval()
    return GDNDetector(net=net, feature_list=list(blob['feature_list']), hparams=hp, edge_index=blob['edge_index'],
                       val_pred=blob['val_pred'].numpy(), val_gt=blob['val_gt'].numpy(),
                       threshold=float(blob['threshold']), scaler=blob['scaler'], history=dict(blob['history']))


def load_dataset_dir(data_dir: str):
    """Upstream layout: list.txt (one feature per line), train.csv, test.csv (first column = index,
    test.csv has an 'attack' 0/1 column). Returns (train_df, test_df_or_None, feature_list)."""
    with open(os.path.join(data_dir, 'list.txt')) as f:
        feature_list = [ln.strip() for ln in f if ln.strip()]
    train_df = pd.read_csv(os.path.join(data_dir, 'train.csv'), sep=',', index_col=0)
    test_path = os.path.join(data_dir, 'test.csv')
    test_df = pd.read_csv(test_path, sep=',', index_col=0) if os.path.exists(test_path) else None
    return train_df, test_df, feature_list
