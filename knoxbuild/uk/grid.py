"""What the British layout needs of scipy.ndimage, in numpy: KnoxMap does not require scipy."""
from __future__ import annotations

import numpy as np


def label(mask: np.ndarray, corners: bool = False) -> tuple[np.ndarray, int]:
    """(numbers, how many): the joined pieces of a mask numbered from 1, 0 outside it.
    Joined by an edge, or with `corners` by a corner too."""
    mask = np.asarray(mask, dtype=bool)
    out = np.zeros(mask.shape, np.int32)
    parent = [0]

    def root(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    reach = 1 if corners else 0
    above: list = []                              # the row above's runs: (start, end, number)
    for y, row in enumerate(mask):
        d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
        runs = []
        for a, b in zip(np.nonzero(d == 1)[0].tolist(), np.nonzero(d == -1)[0].tolist()):
            mine = 0
            for a0, b0, n0 in above:
                if a0 >= b + reach:
                    break
                if b0 + reach <= a:
                    continue
                r = root(n0)
                if not mine:
                    mine = r
                elif r != mine:
                    parent[max(r, mine)] = min(r, mine)
                    mine = min(r, mine)
            if not mine:
                mine = len(parent)
                parent.append(mine)
            runs.append((a, b, mine))
            out[y, a:b] = mine
        above = runs
    final = np.zeros(len(parent), np.int32)
    n = 0
    for a in range(1, len(parent)):
        r = root(a)
        if r == a:
            n += 1
            final[a] = n
        else:
            final[a] = final[r]                   # a piece is numbered before what joined it
    return final[out], n


def dilate(mask: np.ndarray, times: int = 1) -> np.ndarray:
    """The mask and what touches it by an edge, `times` over."""
    out = np.asarray(mask, dtype=bool)
    for _ in range(times):
        grown = out.copy()
        grown[1:] |= out[:-1]
        grown[:-1] |= out[1:]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def opened(mask: np.ndarray, times: int) -> np.ndarray:
    """The mask without its thin parts (off the map counts as outside it)."""
    padded = np.pad(np.asarray(mask, dtype=bool), 1)
    return dilate(~dilate(~padded, times), times)[1:-1, 1:-1]


def holes(mask: np.ndarray) -> np.ndarray:
    """The squares the mask closes in."""
    outside, _n = label(~np.pad(np.asarray(mask, dtype=bool), 1))
    return ((outside != outside[0, 0]) & (outside > 0))[1:-1, 1:-1]


def nearest(mask: np.ndarray, reach: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(distance, row, column) of the nearest True square to each square, exact up to
    `reach` squares away; further (or none), distance inf and the square itself."""
    mask = np.asarray(mask, dtype=bool)
    h, w = mask.shape
    rows = np.broadcast_to(np.arange(h)[:, None], (h, w))
    cols = np.broadcast_to(np.arange(w), (h, w))
    far = 10 ** 6
    up = np.maximum.accumulate(np.where(mask, rows, -far), axis=0)
    down = np.minimum.accumulate(np.where(mask, rows, far)[::-1], axis=0)[::-1]
    row = np.where(rows - up <= down - rows, up, down)        # the nearest in each square's own column
    drop = np.minimum(np.abs(row - rows), far).astype(np.int64)
    best = drop * drop
    iy, ix = row.copy(), cols.copy()
    for dx in range(1, min(reach, w - 1) + 1):
        for here, there, step in ((np.s_[:, :-dx], np.s_[:, dx:], dx), (np.s_[:, dx:], np.s_[:, :-dx], -dx)):
            d = drop[there] ** 2 + dx * dx
            better = d < best[here]
            best[here][better] = d[better]
            iy[here][better] = row[there][better]
            ix[here][better] = cols[here][better] + step
    dist = np.sqrt(best.astype(float))
    out = dist > reach
    dist[out] = np.inf
    iy[out], ix[out] = rows[out], cols[out]
    return dist, iy, ix


def box_mean(a: np.ndarray, r: int) -> np.ndarray:
    """The mean over the square of side 2r+1 round each square (off the map: 0)."""
    h, w = a.shape
    acc = np.pad(a.astype(float), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    y0, y1 = np.clip(np.arange(h) - r, 0, h), np.clip(np.arange(h) + r + 1, 0, h)
    x0, x1 = np.clip(np.arange(w) - r, 0, w), np.clip(np.arange(w) + r + 1, 0, w)
    total = acc[np.ix_(y1, x1)] - acc[np.ix_(y0, x1)] - acc[np.ix_(y1, x0)] + acc[np.ix_(y0, x0)]
    return total / (2 * r + 1) ** 2
