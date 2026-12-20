"""Slider captcha solver for the QFNU IDS (Apereo CAS) login page.

Reverse-engineered from:
  /authserver/qfnuTheme/static/js/plugin/sliderCaptcha/js/ids-sliderCaptcha.js
  /authserver/qfnuTheme/static/js/plugin/sliderCaptcha/js/longbow.slidercaptcha.js
  /authserver/qfnuTheme/static/common/encrypt.js

Protocol
--------
1. GET  /authserver/common/openSliderCaptcha.htl
       -> {"smallImage": b64(png), "bigImage": b64(jpg), "tagWidth": .., "yHeight": ..}
2. key  = last 16 bytes of the decoded smallImage, decoded as latin-1
3. sign = encryptPassword(JSON.stringify({canvasLength, moveLength, tracks}), key)
   The key is parsed with CryptoJS.enc.Utf8.parse, i.e. a RAW 16-byte AES key, so
   this is plain AES-CBC with no OpenSSL "Salted__" envelope and no EvpKDF step
   (using the passphrase form always fails).
4. POST /authserver/common/verifySliderCaptcha.htl  {sign}
       -> {"errorCode": 1} on success

Acceptance behaviour (measured, measure*.py)
--------------------------------------------
Three properties, established by measurement rather than inference:

1. TIME GATE. A verify issued too soon after the challenge is fetched is rejected
   regardless of moveLength. One submit per fresh challenge, issued immediately,
   failed 58/58 (measure6.py) and 0/10 at ~0.4s (measure8.py); the same value
   submitted 4-5 times (i.e. once ~0.7s had elapsed) succeeded every time
   (measure9/measure10). A single submit after a 2s wait succeeded 13/14
   (measure_final.py). So the server enforces a minimum solve duration.
2. WINDOW. Given enough elapsed time, moveLength is accepted when
   |moveLength - u| <= ~8 canvas px: upper edge u+8.0, lower edge u-8.2, and the
   centre u itself is accepted (measure2/measure11). Outside that, nothing is
   accepted even after 14 attempts (u+20: 0/4).
3. NO CONSUMPTION. A failed verify does not invalidate the challenge, and a
   success does not stop later verifies from also succeeding (measure9: accepted
   at attempt 4, still rejected at 5).

`DEFAULT_OFFSET` was 3.6 for a long time because scans issued immediately could
only ever see one window edge, and that edge moved with scan direction. With the
time gate respected the correct offset is 0.0.

`solve_slider` therefore waits `settle` seconds before its first submit and then
walks a small radial order around u, which costs one request per solve in the
common case.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import random
import time
from typing import Any

import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from PIL import Image

from .puzzle_detect import CANVAS, estimate_move, radial_order

BASE = "http://ids.qfnu.edu.cn"
AUTH = BASE + "/authserver"
LOGIN_URL = (
    AUTH + "/login?service=http%3A%2F%2Flibyy.qfnu.edu.cn%2Fapi%2Fcas%2Fcas"
)
OPEN_SLIDER = AUTH + "/common/openSliderCaptcha.htl"
VERIFY_SLIDER = AUTH + "/common/verifySliderCaptcha.htl"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
AES_CHARS = "ABCDEFGHJKMNPQRSTWXYZabcdefhijkmnprstwxyz2345678"

# Detected outline sits this many canvas px right of the server's moveLength
# definition. Zero: the accepted window is +-8 around u and the centre is accepted,
# so no correction is needed. See the module docstring for why every non-zero
# value tried before this (2.1, 3.6, 6.4, 8.2) appeared to work.
DEFAULT_OFFSET = 0.0

# Minimum wait between fetching a challenge and submitting, in seconds. The server
# rejects early verifies regardless of moveLength (58/58 failed at ~0s, 13/14
# succeeded at 2s), so this is not optional.
SETTLE = 2.0


# --------------------------------------------------------------------------- #
# CryptoJS-compatible primitives
# --------------------------------------------------------------------------- #
def random_string(length: int) -> str:
    return "".join(random.choice(AES_CHARS) for _ in range(length))


def _evp_kdf_md5(password: bytes, salt: bytes, key_len: int, iv_len: int) -> tuple[bytes, bytes]:
    """CryptoJS EvpKDF (MD5, 1 iteration), used for passphrase-based AES."""
    out = b""
    block = b""
    while len(out) < key_len + iv_len:
        block = hashlib.md5(block + password + salt).digest()
        out += block
    return out[:key_len], out[key_len:key_len + iv_len]


def encrypt_with_passphrase(plaintext: str, passphrase: str) -> str:
    """Mimic CryptoJS.AES.encrypt(str, passphrase).toString() (OpenSSL envelope)."""
    salt = os.urandom(8)
    key, iv = _evp_kdf_md5(passphrase.encode("utf-8"), salt, 32, 16)
    cipher = AES.new(key, AES.MODE_CBC, iv)
    body = cipher.encrypt(pad(plaintext.encode("utf-8"), AES.block_size))
    return base64.b64encode(b"Salted__" + salt + body).decode()


def encrypt_with_wordarray_key(plaintext: str, key: str) -> str:
    """Mimic encryptAES() with a *parsed* (WordArray) key: plain AES-CBC, no envelope."""
    iv = random_string(16).encode("utf-8")
    cipher = AES.new(key.encode("utf-8"), AES.MODE_CBC, iv)
    body = cipher.encrypt(pad((random_string(64) + plaintext).encode("utf-8"), AES.block_size))
    return base64.b64encode(body).decode()


def encrypt_password(plaintext: str, salt: str) -> str:
    """CryptoJS encryptPassword(text, salt) — the login form's password field."""
    return encrypt_with_wordarray_key(plaintext, salt)


# --------------------------------------------------------------------------- #
# Puzzle solving
# --------------------------------------------------------------------------- #
def _load_images(challenge: dict[str, Any]) -> tuple[Image.Image, Image.Image]:
    big = Image.open(io.BytesIO(base64.b64decode(challenge["bigImage"]))).convert("RGB")
    small = Image.open(io.BytesIO(base64.b64decode(challenge["smallImage"]))).convert("RGBA")
    return big, small


def solve_offset(challenge: dict[str, Any], offset: float | None = None) -> tuple[int, float]:
    """Estimate moveLength (canvas coords) and the detector score.

    Kept as the historical entry point; the work is done by puzzle_detect, which
    matches the notch by gradient ridge instead of piece content (content matching
    was proven useless: the piece RGB is not a copy of the background).
    """
    from .puzzle_detect import estimate_move

    est, _u, score, _w = estimate_move(challenge, offset)
    return est, score


def build_tracks(distance: int) -> list[dict[str, int]]:
    """Human-ish drag track: [{a: x, b: y, c: ms}, ...]."""
    tracks: list[dict[str, int]] = []
    now = 0
    moved = 0
    while moved < distance:
        step = random.randint(3, 9)
        moved = min(distance, moved + step)
        now += random.randint(18, 45)
        tracks.append({"a": moved, "b": random.randint(-1, 1), "c": now})
    tracks.append({"a": distance, "b": 0, "c": now + random.randint(120, 260)})
    return tracks


# --------------------------------------------------------------------------- #
# Session helpers
# --------------------------------------------------------------------------- #
def new_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    return s


def get_login_page(session: requests.Session) -> str:
    r = session.get(LOGIN_URL, timeout=20)
    r.raise_for_status()
    return r.text


def _sign(key: str, canvas_length: int, move: int,
          tracks: list[dict[str, int]] | None = None) -> str:
    payload = {
        "canvasLength": canvas_length,
        "moveLength": move,
        "tracks": tracks if tracks is not None else build_tracks(move),
    }
    return encrypt_with_wordarray_key(json.dumps(payload, separators=(",", ":")), key)


def solve_slider(
    session: requests.Session,
    canvas_length: int = CANVAS,
    radius: int = 8,
    delay: float = 0.15,
    max_attempts: int | None = None,
    settle: float = SETTLE,
) -> dict[str, Any]:
    """Fetch a challenge, locate the notch, wait out the time gate, submit.

    The server rejects verifies issued too soon after the challenge is fetched, no
    matter what moveLength is sent, so the first submit is held back `settle`
    seconds. After that the accepted window is +-8 around u and a failed verify is
    cheap (it does not invalidate the challenge), so a short radial walk around the
    estimate covers residual detector error at one request per solve typically.
    """
    r = session.get(
        OPEN_SLIDER,
        timeout=20,
        headers={"Referer": LOGIN_URL, "X-Requested-With": "XMLHttpRequest"},
    )
    r.raise_for_status()
    challenge = r.json()
    fetched = time.monotonic()

    key = base64.b64decode(challenge["smallImage"])[-16:].decode("latin-1")
    est, u, score, orig_w = estimate_move(challenge)

    order = radial_order(est, radius, lo=1, hi=canvas_length)
    if max_attempts is not None:
        order = order[:max_attempts]

    result: dict[str, Any] = {"errorCode": 0, "errorMsg": "no attempt made"}
    tried: list[int] = []
    for i, move in enumerate(order):
        # respect the minimum solve duration on the first submit
        wait = settle - (time.monotonic() - fetched)
        if wait > 0:
            time.sleep(wait)
        tried.append(move)
        vr = session.post(
            VERIFY_SLIDER,
            data={"sign": _sign(key, canvas_length, move)},
            timeout=20,
            headers={"Referer": LOGIN_URL, "X-Requested-With": "XMLHttpRequest"},
        )
        try:
            result = vr.json()
        except ValueError:
            result = {"raw": vr.text[:400], "status": vr.status_code}
        if result.get("errorCode") == 1:
            result["_debug"] = {
                "move": move, "estimate": est, "u": round(u, 2),
                "score": round(score, 2), "orig_w": orig_w,
                "attempts": i + 1, "delta": move - est, "tried": tried,
                "settle": settle,
            }
            return result
        time.sleep(delay)

    result["_debug"] = {
        "move": None, "estimate": est, "u": round(u, 2), "score": round(score, 2),
        "orig_w": orig_w, "attempts": len(tried), "tried": tried, "settle": settle,
    }
    return result


if __name__ == "__main__":
    sess = new_session()
    html = get_login_page(sess)
    print("login page", len(html))
    for attempt in range(3):
        out = solve_slider(sess)
        print("attempt", attempt, json.dumps(out, ensure_ascii=False))
        if out.get("errorCode") == 1:
            break
        time.sleep(1)
