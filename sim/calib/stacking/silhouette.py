"""Front-view stacking metric shared by all tiers: visible stacked part-equivalents V(t).

PLC-Lab 3D has no pose output, so stacking is measured from its orthographic front view (camera button F):
the front rail hides everything below z = 0.19 m, a part lying on the belt shows its top 1 cm, a part
resting on another part shows its upper face. V(t) = part area above Z_VIS in the front projection,
divided by A_REF, the area one upright stacked part shows above Z_VIS. The simulated tiers rasterize the
same projection from their part poses, so occlusion and tilt affect all tiers alike.

  - frames_metric(): PLC-Lab screen captures (sim/calib/stacking/capture.ps1) -> t, V(t)
  - poses_metric():  part positions + quaternions from a simulated tier      -> V(t)
"""
from __future__ import annotations

import glob
import os

import numpy as np

PART = 0.06
Z_VIS = 0.215                     # = BELT_TOP + 1.25 * PART_SIZE, the oracle's stacked threshold on the centre
A_REF = PART * (PART + 0.20 - Z_VIS)  # face of an upright part resting on a belt part (bottom at z = 0.20)
GRID = 0.0025                     # rasterization step for the simulated tiers (m)
X_RANGE = (-0.75, 0.85)
Z_MAX = 0.60


# ---------------------------------------------------------------- PLC-Lab frames

def calibrate(rgb: np.ndarray) -> dict:
    """Pixel <-> world mapping from one capture: rail band (z 0.14-0.19, x -0.6..0.6) and emitter (x 0.42)."""
    rail = np.abs(rgb.astype(int) - np.array([170, 179, 189])).sum(-1) < 12
    counts = rail.sum(1)
    rows = np.flatnonzero(counts > 0.5 * counts.max())
    top = rows.min()
    cols = np.flatnonzero(rail[top + 5])
    left, right = cols.min(), cols.max() + 1          # image left = world +x (PLC-Lab front view mirrors X)
    ppm = (right - left) / 1.2
    hsv = _hsv(rgb)
    yel = (np.abs(hsv[..., 0] - 50) < 6) & (hsv[..., 1] > 0.5)
    ey, ex = np.nonzero(yel)
    cal = {"col_xmax": float(left), "row_z019": float(top), "ppm": float(ppm),
           "emitter": [int(ex.min()) - 3, int(ex.max()) + 3, int(ey.min()) - 3, int(ey.max()) + 3]}
    x_emit = 0.6 - ((ex.min() + ex.max()) / 2 - left) / ppm
    assert abs(x_emit - 0.42) < 0.01, f"calibration off: emitter at x = {x_emit:.3f}"
    cal["emitter_x"] = float(x_emit)
    return cal


def _hsv(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float32) / 255.0
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    mx, mn = f.max(-1), f.min(-1)
    d = np.where(mx - mn == 0, 1e-6, mx - mn)
    h = np.where(mx == r, (g - b) / d % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60.0
    s = np.where(mx == 0, 0, (mx - mn) / np.where(mx == 0, 1, mx))
    return np.stack((h, s, mx), -1)


def part_mask(rgb: np.ndarray, cal: dict) -> np.ndarray:
    hsv = _hsv(rgb)
    m = (hsv[..., 0] > 15) & (hsv[..., 0] < 44) & (hsv[..., 1] > 0.45) & (hsv[..., 2] > 0.25)
    x0, x1, y0, y1 = cal["emitter"]
    m[y0:y1, x0:x1] = False
    return m


def frame_V(rgb: np.ndarray, cal: dict) -> tuple[float, float]:
    """(V, z_top): visible stacked part-equivalents and the highest part pixel (m)."""
    m = part_mask(rgb, cal)
    rows = np.arange(m.shape[0])
    z = 0.19 - (rows - cal["row_z019"]) / cal["ppm"]
    above = m & (z[:, None] > Z_VIS)
    area = above.sum() / cal["ppm"] ** 2
    ys = np.flatnonzero(m.any(1))
    ztop = float(z[ys.min()]) if len(ys) else 0.0
    return float(area / A_REF), ztop


def frames_metric(run_dir: str, t0_epoch: float, cal: dict | None = None, t_end: float = 40.0) -> dict:
    from PIL import Image
    files = sorted(glob.glob(os.path.join(run_dir, "frames", "f_*.png")))
    t, V, zt = [], [], []
    for f in files:
        ti = int(os.path.basename(f)[2:-4]) / 1000.0 - t0_epoch
        if ti < 0 or ti > t_end:
            continue
        rgb = np.asarray(Image.open(f).convert("RGB"))
        if cal is None:
            cal = calibrate(rgb)
        v, z = frame_V(rgb, cal)
        t.append(ti); V.append(v); zt.append(z)
    return {"t": np.array(t), "V": np.array(V), "ztop": np.array(zt), "cal": cal}


# ---------------------------------------------------------------- simulated tiers

_CORNERS = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], float) * PART / 2


def _quat_rot(q: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Rotate v (..., 3) by unit quaternions q (..., 4) in (w, x, y, z) order."""
    w, u = q[..., :1], q[..., 1:]
    t = 2.0 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def poses_V(pos: np.ndarray, quat: np.ndarray, active: np.ndarray) -> np.ndarray:
    """Front-view V for (N, K) parts: rasterize the (x, z) projection of every active box above Z_VIS."""
    xs = np.arange(X_RANGE[0], X_RANGE[1], GRID) + GRID / 2
    zs = np.arange(Z_VIS, Z_MAX, GRID) + GRID / 2
    X, Z = np.meshgrid(xs, zs)
    out = np.zeros(pos.shape[0])
    for n in range(pos.shape[0]):
        occ = np.zeros(X.shape, bool)
        for k in np.flatnonzero(active[n]):
            c = pos[n, k] + _quat_rot(np.broadcast_to(quat[n, k], (8, 4)), _CORNERS)
            p = c[:, [0, 2]]
            if p[:, 1].max() <= Z_VIS:
                continue
            occ |= _in_hull(p, X, Z)
        out[n] = occ.sum() * GRID ** 2 / A_REF
    return out


def _in_hull(p: np.ndarray, X: np.ndarray, Z: np.ndarray) -> np.ndarray:
    """Points inside the convex hull of 2-D points p (8, 2)."""
    h = _hull(p)
    inside = np.ones(X.shape, bool)
    for i in range(len(h)):
        (x1, z1), (x2, z2) = h[i], h[(i + 1) % len(h)]
        inside &= (x2 - x1) * (Z - z1) - (z2 - z1) * (X - x1) >= 0
    return inside


def _hull(p: np.ndarray) -> np.ndarray:
    pts = sorted(set(map(tuple, np.round(p, 9))))
    if len(pts) < 3:
        return np.array(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for q in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    for q in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return np.array(lower[:-1] + upper[:-1])                     # counter-clockwise


def integrate(t: np.ndarray, v: np.ndarray, t_end: float = 40.0) -> float:
    """Part-seconds: trapezoid over the samples inside [0, t_end]."""
    keep = (t >= 0) & (t <= t_end)
    return float(np.trapezoid(v[keep], t[keep])) if keep.sum() > 1 else 0.0
