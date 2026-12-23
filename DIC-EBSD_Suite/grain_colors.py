"""
grain_colors.py - 結晶粒マップの配色

隣り合う結晶粒が必ず見分けられる色になるよう、隣接関係を調べて色を割り当てる。

粒ID順にパレットを割り当てると、粒数がパレットの色数を超えたときに
連番の粒が同じ色になる。EBSD の粒IDは走査順に付くため連番の粒は
隣り合いやすく、粒界が見えなくなる。そこで色数を増やすのではなく、
離れた粒どうしでは色を使い回し、隣接粒どうしの色差を確保する。
"""
import cv2
import numpy as np

# 隣接粒との色差（CIE76 ΔE）がこれ以上なら「十分見分けられる」とみなす
_MIN_DELTA_E = 40.0


def _make_palette():
    """12色相 × 3段階の36色。粒界の黒・anti-grain の濃灰に近い暗色は含めない。"""
    hsv = [(h * 30.0, s, v)
           for s, v in ((0.85, 0.95), (0.40, 1.00), (0.90, 0.62))
           for h in range(12)]
    rgb = cv2.cvtColor(np.array([hsv], dtype=np.float32), cv2.COLOR_HSV2RGB)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[0]
    return np.round(rgb[0] * 255).astype(np.uint8), lab


def _adjacency(grain_map, radius):
    """radius 画素以内（縦・横・斜め）で向かい合う粒の組から隣接辞書を作る。"""
    ny, nx = grain_map.shape
    pairs = []
    for r in range(1, radius + 1):
        for dy, dx in ((0, r), (r, 0), (r, r), (r, -r)):
            if dy >= ny or abs(dx) >= nx:
                continue
            a = grain_map[:ny - dy, max(0, -dx):nx - max(0, dx)]
            b = grain_map[dy:, max(0, dx):nx - max(0, -dx)]
            m = (a != b) & (a > 0) & (b > 0)
            pairs.append(np.unique(np.stack([a[m], b[m]], axis=1), axis=0))
    adj = {int(g): set() for g in np.unique(grain_map) if g > 0}
    for p in pairs:
        for g1, g2 in p.tolist():
            adj[g1].add(g2)
            adj[g2].add(g1)
    return adj


def assign_grain_colors(grain_map, radius=2):
    """
    粒IDの2次元マップから {grain_id: RGB (uint8, 3要素)} を返す。

    Parameters
    ----------
    grain_map : ndarray (ny, nx) int  0以下は粒なし（粒界・未解析など）
    radius    : int  この画素数以内にある粒を隣接とみなす
                     （粒界に ID=0 の画素が挟まる場合があるため既定は 2）

    同じ入力には常に同じ配色を返す。
    """
    palette, lab = _make_palette()
    dist = np.linalg.norm(lab[:, None] - lab[None], axis=2)
    adj = _adjacency(np.asarray(grain_map), radius)

    used = np.zeros(len(palette), dtype=int)
    index = {}
    # 隣接粒の多い粒から順に決める
    for gid in sorted(adj, key=lambda g: (-len(adj[g]), g)):
        near = [index[n] for n in adj[gid] if n in index]
        d = dist[near].min(axis=0) if near else np.full(len(palette), np.inf)
        ok = np.flatnonzero(d >= _MIN_DELTA_E)
        # 十分離れた色のうち使用回数が最少のもの。無ければ最も離れた色
        k = int(ok[np.argmin(used[ok])]) if len(ok) else int(np.argmax(d))
        index[gid] = k
        used[k] += 1
    return {gid: palette[k] for gid, k in index.items()}
