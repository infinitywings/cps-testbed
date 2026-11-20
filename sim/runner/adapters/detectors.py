"""Detector plugins with identical episode-local causal sampling conventions."""
import hashlib
import json
import shutil
from pathlib import Path
import numpy as np
from ...bench import baselines
from ..config import fields, integer, resolve_path


def downsample(telemetry, every):
    if telemetry.shape[1] % every:
        raise ValueError("episode length must be divisible by detector sampling period")
    p, t, f = telemetry.shape
    return np.median(telemetry.reshape(p, t // every, every, f), axis=2)


def monitor_rows(params, every, episode_seconds):
    """Rows whose score window ends at or before monitor_from_s are unscored (Q2 v2 R3); 0 keeps every row."""
    start = integer(params.get("monitor_from_s", 0), "monitor_from_s")
    if start % every or start >= episode_seconds:
        raise ValueError("monitor_from_s must be a multiple of sample_seconds inside the episode")
    return start // every


def apply_monitor(scores, rows):
    if rows:
        scores = np.array(scores, float, copy=True)
        scores[:, :rows] = np.nan
    return scores


class NullDetector:
    """Q1 (fault testing without a detector): a constant zero score. Calibration then sets threshold 0, and because an
    alarm needs score > threshold, it never alarms; damage before alarm equals total damage."""
    needs_training = False

    def __init__(self, params, *, description, **_):
        fields(params, {"sample_seconds"}, {"sample_seconds"}, "none.params")
        self.every = integer(params["sample_seconds"], "sample_seconds", 1)
        if description["episode_seconds"] % self.every:
            raise ValueError("detector sampling must divide episode length")

    def score(self, telemetry):
        p, t, _ = telemetry.shape
        return np.zeros((p, t // self.every))

    def describe(self):
        return {"plugin": "none", "sample_seconds": self.every, "semantics": "constant zero score; never alarms", "causal": True}

    def snapshot_model(self, directory):
        return None


class MinMaxDetector:
    needs_training = True

    def __init__(self, params, *, description, **_):
        fields(params, {"sample_seconds", "monitor_from_s"}, {"sample_seconds"}, "minmax.params")
        self.every = integer(params["sample_seconds"], "sample_seconds", 1)
        if description["episode_seconds"] % self.every:
            raise ValueError("detector sampling must divide episode length")
        self.monitor_rows = monitor_rows(params, self.every, description["episode_seconds"])
        self.features = description["telemetry"]
        self.model = None

    def fit(self, telemetry):
        if telemetry is None or not np.isfinite(telemetry).all():
            raise ValueError("MinMax requires finite clean training telemetry")
        self.model = baselines.fit_minmax(downsample(telemetry, self.every))

    def score(self, telemetry):
        if self.model is None:
            raise RuntimeError("MinMax has not been fitted")
        return apply_monitor(baselines.score(self.model, downsample(telemetry, self.every)), self.monitor_rows)

    def describe(self):
        info = {"plugin": "minmax", "sample_seconds": self.every, "features": self.features,
                "preprocessing": "nonoverlapping_window_median", "normalization": "training_span", "causal": True, "unscored_head_rows": self.monitor_rows}
        if self.monitor_rows:
            info["monitor_from_s"] = self.monitor_rows * self.every
        if self.model is not None:
            info["model"] = {"lo": self.model.lo.tolist(), "hi": self.model.hi.tolist(), "span": self.model.span.tolist()}
        return info

    def snapshot_model(self, directory):
        path = Path(directory) / "minmax_model.json"
        path.write_text(json.dumps(self.describe()["model"], indent=2), encoding="utf-8")
        return {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


class GDNDetector:
    needs_training = False

    def __init__(self, params, *, description, base, **_):
        fields(params, {"sample_seconds", "checkpoint", "device", "threads", "monitor_from_s"},
               {"sample_seconds", "checkpoint"}, "gdn.params")
        self.every = integer(params["sample_seconds"], "sample_seconds", 1)
        if description["episode_seconds"] % self.every:
            raise ValueError("detector sampling must divide episode length")
        self.monitor_rows = monitor_rows(params, self.every, description["episode_seconds"])
        self.path = resolve_path(params["checkpoint"], base)
        if not self.path.is_file():
            raise ValueError(f"GDN checkpoint missing: {self.path}; provide detector.params.checkpoint")
        try:
            from ...bench import gdn_batch
        except ImportError as exc:
            raise ValueError("GDN needs its optional torch/PyG environment; run with C:/cps-envs/gdn/Scripts/python.exe or install its documented dependencies") from exc
        self.gb = gdn_batch
        self.threads = integer(params.get("threads", 1), "threads", 1)
        gdn_batch.torch.set_num_threads(self.threads)
        device = params.get("device", "cpu")
        if device != "cpu":
            raise ValueError("this first runner qualifies GDN on CPU; GPU execution is a future adapter qualification")
        self.model = gdn_batch.load(str(self.path), device=device)
        if list(self.model.feature_list) != description["telemetry"]:
            raise ValueError("GDN checkpoint feature names/order do not match the testbed")
        if description["episode_seconds"] // self.every <= self.model.slide_win + gdn_batch.SMOOTH:
            raise ValueError("episode is too short for the GDN forecast/smoothing window")
        self.checkpoint_hash = hashlib.sha256(self.path.read_bytes()).hexdigest()

    def fit(self, telemetry):
        pass  # Frozen external checkpoint; no new training silently performed.

    def score(self, telemetry):
        return apply_monitor(self.gb.score_episodes(self.model, downsample(telemetry, self.every)), self.monitor_rows)

    def describe(self):
        import torch_geometric
        return {"plugin": "gdn", "checkpoint": str(self.path), "checkpoint_sha256": self.checkpoint_hash,
            "training_mode": "load_frozen_checkpoint", "training_provenance": "external_checkpoint_not_recertified_by_runner",
            "sample_seconds": self.every, "features": self.model.feature_list, "window": self.model.slide_win,
            "normalization": "saved_validation_median_iqr", "preprocessing": "nonoverlapping_window_median",
            "smoothing_rows": self.gb.SMOOTH + 1, "unscored_head_rows": max(self.model.slide_win + self.gb.SMOOTH, self.monitor_rows),
            **({"monitor_from_s": self.monitor_rows * self.every} if self.monitor_rows else {}),
            "torch": self.gb.torch.__version__, "torch_geometric": torch_geometric.__version__,
            "causal": True, "device": str(self.model.device),
            "threads": self.threads, "hparams": self.model.hparams}

    def snapshot_model(self, directory):
        path = Path(directory) / "gdn_checkpoint.pt"
        shutil.copyfile(self.path, path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != self.checkpoint_hash:
            raise RuntimeError("GDN checkpoint changed after load")
        return {"path": path.name, "sha256": self.checkpoint_hash}
