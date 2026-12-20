"""Notch localisation for the QFNU slider captcha.

The notch is drawn into `bigImage` in one of two styles, both observed live:

  A. a thin near-white outline around the piece silhouette, interior untouched
     (most samples; this is what HANDOFF 3.2 describes)
  B. a flat grey filled silhouette
     (seen on the hot-air-balloon background, band3/b1)

An earlier detector scored only pixels *brighter* than their local mean, which
matches style A and silently returns noise on style B -- on b1 it locked onto an
unrelated cloud and reported a confident, wrong answer.

This detector uses gradient magnitude, which is polarity-free: a bright line on a
dark background and a grey patch on a bright sky both produce a strong ridge along
the silhouette. A ring just outside the silhouette is subtracted as a background
control so textured backgrounds (grass, clouds) do not win.

Geometry: the piece keeps its y from `smallImage`, so only x is searched. The
returned `dx` is the piece's left edge in `bigImage` pixels; convert to the
canvas coordinate the server expects with  u = dx * canvasLength / W.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

CANVAS = 278            # #sliderDiv width (DOM 280 minus 2px border)
RING_IN, RING_OUT = 5, 11
Y_SPAN = 4


def _outline(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    cnts, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                               cv2.CHAIN_APPROX_NONE)
    c = max(cnts, key=cv2.contourArea).reshape(-1, 2)
    return c[:, 1], c[:, 0]                       # rows, cols


def _ring(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    inner = cv2.dilate(mask.astype(np.uint8), np.ones((RING_IN, RING_IN), np.uint8))
    outer = cv2.dilate(mask.astype(np.uint8), np.ones((RING_OUT, RING_OUT), np.uint8))
    return np.nonzero((outer == 1) & (inner == 0))


def _gradient(grey: np.ndarray) -> np.ndarray:
    g = cv2.GaussianBlur(grey.astype(np.float32), (3, 3), 0)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.GaussianBlur(cv2.magnitude(gx, gy), (3, 3), 0)


def _score_offsets(feat, rows, cols, ntx, bw):
    cc = cols[:, None] + np.arange(ntx)[None, :]
    ok = cc < bw
    vals = feat[np.broadcast_to(rows[:, None], cc.shape), np.clip(cc, 0, bw - 1)]
    return (vals * ok).sum(axis=0) / np.maximum(ok.sum(axis=0), 1)


def locate(big_bgr: np.ndarray, small_bgra: np.ndarray,
           y_span: int = Y_SPAN, topk: int = 3) -> list[tuple[float, int, int]]:
    """Return [(score, dx, dy)] best-first. dx is the piece left edge in big pixels."""
    grey = cv2.cvtColor(big_bgr, cv2.COLOR_BGR2GRAY)
    feat = _gradient(grey)
    bh, bw = grey.shape

    mask = small_bgra[..., 3] > 128
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return []
    x0, y0 = int(xs.min()), int(ys.min())
    sub = mask[y0:int(ys.max()) + 1, x0:int(xs.max()) + 1]
    ph, pw = sub.shape

    cr, cc = _outline(sub)
    rr, rc = _ring(sub)
    ntx = bw - pw + 1
    if ntx <= 0 or ph > bh:
        return []

    peaks: list[tuple[float, int, int]] = []
    for ty in range(max(0, y0 - y_span), min(bh - ph, y0 + y_span) + 1):
        s = _score_offsets(feat, cr + ty, cc, ntx, bw) \
            - 0.7 * _score_offsets(feat, rr + ty, rc, ntx, bw)
        work = s.copy()
        for _ in range(topk):
            i = int(np.argmax(work))
            if not np.isfinite(work[i]):
                break
            peaks.append((float(s[i]), i, ty))
            work[max(0, i - pw // 2):min(ntx, i + pw // 2 + 1)] = -np.inf

    peaks.sort(reverse=True)
    out, seen = [], []
    for sc, i, ty in peaks:
        if any(abs(i - j) < pw // 2 for j, _ in seen):
            continue
        seen.append((i, ty))
        out.append((sc, i - x0, ty - y0))
        if len(out) >= topk:
            break
    return out


def offset_for_width(width: int) -> float:
    """Systematic gap between the detected outline and the server's moveLength.

    This is 0.0, and every earlier non-zero value was a measurement artefact.

    The tolerance is a symmetric window of about +-8 canvas px around u, and a
    verify issued too soon after the challenge is fetched is rejected whatever
    moveLength is submitted (the server has a minimum solve duration). Earlier
    scripts submitted immediately, so their first N attempts always failed and
    only later ones could be accepted; a scan therefore reported whichever window
    edge its direction reached first, and that edge was mistaken for a constant
    offset:

        ascending scan  -> u-8.2   (measured 12/12, then 6/6, then 14/14)
        descending scan -> u+8.0   (measured 10/10)
        single submit   -> always rejected, any offset (58/58)

    Measured with the time gate respected instead (measure_final.py): submitting
    round(u) once after a 2s wait succeeded 13/14, and the window edges are
    u+8.0 / u-8.2 (measure2.py, measure11.py). So u itself is the target and no
    correction is wanted; the residual detector error is well inside +-8.
    """
    return 0.0


def estimate_move(challenge: dict[str, Any],
                  offset: float | None = None) -> tuple[int, float, float, int]:
    """Estimate moveLength from a raw challenge dict.

    Returns (estimate, canvas_u, score, big_width).
    `offset` corrects the gap described in offset_for_width; pass None to derive
    it from the background width.
    """
    import base64
    import io

    from PIL import Image

    big = np.asarray(Image.open(io.BytesIO(base64.b64decode(challenge["bigImage"])))
                     .convert("RGB"))
    small = np.asarray(Image.open(io.BytesIO(base64.b64decode(challenge["smallImage"])))
                       .convert("RGBA"))
    W = big.shape[1]
    res = locate(big[:, :, ::-1], small)          # RGB -> BGR
    if not res:
        raise RuntimeError("notch localisation failed: empty piece mask")
    score, dx, _ = res[0]
    u = dx * CANVAS / W
    off = offset_for_width(W) if offset is None else offset
    return int(round(u - off)), u, score, W


def radial_order(centre: int, radius: int, lo: int = 1, hi: int = CANVAS) -> list[int]:
    """centre, centre-1, centre+1, centre-2, centre+2, ... clipped to [lo, hi].

    The server forgives at most +-1 original pixel, so a miss is cheap: failed
    submits do not invalidate the challenge, and only the exact value is accepted.
    """
    seq: list[int] = []
    seen: set[int] = set()

    def push(v: int) -> None:
        if lo <= v <= hi and v not in seen:
            seen.add(v)
            seq.append(v)

    push(centre)
    for d in range(1, radius + 1):
        push(centre - d)
        push(centre + d)
    return seq
