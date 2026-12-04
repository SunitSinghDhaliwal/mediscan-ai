"""How a paper reaches the app: capture profiles (scanner, phone camera, photocopier, fax, WhatsApp forward,
...) and things people add to paper (stamps, signatures, highlighter, pen notes).

Every profile returns the output image and the 3x3 matrix M that maps a point on the original page to the
output image, so text boxes stay exact (transform_box). Only geometric steps that are homographies are used
(rotation, scaling, perspective, 90-degree turns); everything else changes pixels, not positions.
"""
from __future__ import annotations

import io
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .canvas import INKS, font

# name -> share of the dataset. Kept in one place so the dataset card and the builder agree.
PROFILES = {
    "digital": 0.10,      # exported straight from the hospital's software (PNG / high-quality JPEG)
    "flatbed": 0.22,      # office scanner
    "phone": 0.24,        # photo on a table: perspective, background, uneven light, shadow
    "scan_app": 0.10,     # phone scanner app (CamScanner-style): flattened, contrast-boosted
    "photocopy": 0.08,    # grey, toner speckle, dark edge band
    "fax": 0.04,          # ~100 dpi, black and white
    "low_quality": 0.10,  # forwarded on WhatsApp: small, blurry, heavy JPEG
    "damaged": 0.07,      # folds, stains, faded ink, crumpled
    "rotated": 0.05,      # page turned 90/180/270 degrees
}


# ---- geometry ----------------------------------------------------------------------------------------
def transform_box(M: np.ndarray, b: list[float]) -> list[list[float]]:
    pts = np.array([[[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]], dtype=np.float64)
    return [[round(float(x), 1), round(float(y), 1)] for x, y in cv2.perspectiveTransform(pts, M)[0]]


def _affine3(A: np.ndarray) -> np.ndarray:
    return np.vstack([A, [0, 0, 1]])


def _rotate(a: np.ndarray, angle: float, fill: tuple) -> tuple[np.ndarray, np.ndarray]:
    """Small rotation about the centre, same canvas size (like PIL's rotate)."""
    h, w = a.shape[:2]
    A = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    out = cv2.warpAffine(a, A, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=fill)
    return out, _affine3(A)


def _resize(a: np.ndarray, s: float) -> tuple[np.ndarray, np.ndarray]:
    h, w = a.shape[:2]
    nw, nh = max(1, round(w * s)), max(1, round(h * s))
    out = cv2.resize(a, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    return out, np.diag([nw / w, nh / h, 1.0])


def _fit_long(a: np.ndarray, long_side: int) -> tuple[np.ndarray, np.ndarray]:
    return _resize(a, long_side / max(a.shape[:2]))


def _rot90(a: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """k quarter-turns counter-clockwise (np.rot90)."""
    h, w = a.shape[:2]
    k %= 4
    M = {0: np.eye(3),
         1: np.array([[0, 1, 0], [-1, 0, w - 1], [0, 0, 1]], float),
         2: np.array([[-1, 0, w - 1], [0, -1, h - 1], [0, 0, 1]], float),
         3: np.array([[0, -1, h - 1], [1, 0, 0], [0, 0, 1]], float)}[k]
    return np.ascontiguousarray(np.rot90(a, k)), M


# ---- pixel effects ---------------------------------------------------------------------------------------
def _smooth_noise(h: int, w: int, rng: random.Random, cells: int = 6) -> np.ndarray:
    """Low-frequency noise in [0, 1]."""
    g = np.random.default_rng(rng.randrange(2**32)).random((cells, max(2, round(cells * w / h))))
    return cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)


def _np_rng(rng: random.Random) -> np.random.Generator:
    return np.random.default_rng(rng.randrange(2**32))


def _noise(a: np.ndarray, sigma: float, rng: random.Random) -> np.ndarray:
    n = _np_rng(rng).standard_normal(a.shape, dtype=np.float32) * sigma
    return np.clip(a.astype(np.float32) + n, 0, 255).astype(np.uint8)


def _blur(a: np.ndarray, sigma: float) -> np.ndarray:
    return cv2.GaussianBlur(a, (0, 0), sigma) if sigma > 0.05 else a


def _motion_blur(a: np.ndarray, length: int, angle: float) -> np.ndarray:
    k = np.zeros((length, length), np.float32)
    k[length // 2, :] = 1
    k = cv2.warpAffine(k, cv2.getRotationMatrix2D((length / 2 - 0.5, length / 2 - 0.5), angle, 1), (length, length))
    return cv2.filter2D(a, -1, k / max(k.sum(), 1e-6))


def _jpeg_cycle(a: np.ndarray, q: int) -> np.ndarray:
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, "JPEG", quality=q)
    return np.array(Image.open(io.BytesIO(buf.getvalue())).convert(Image.fromarray(a).mode))


def _tint(a: np.ndarray, rgb: tuple, amount: float) -> np.ndarray:
    return (a.astype(np.float32) * (1 - amount) + np.array(rgb, np.float32) * amount).astype(np.uint8)


def _light(a: np.ndarray, rng: random.Random, low: float) -> np.ndarray:
    """Uneven light: a directional ramp times a vignette, darkest corner = `low`."""
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = rng.uniform(0, 2 * math.pi)
    ramp = (xx / w - 0.5) * math.cos(t) + (yy / h - 0.5) * math.sin(t)
    ramp = (ramp - ramp.min()) / max(1e-6, ramp.max() - ramp.min())
    vig = 1 - 0.35 * (((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2) / 0.5)
    m = (low + (1 - low) * ramp) * vig
    return np.clip(a.astype(np.float32) * m[..., None], 0, 255).astype(np.uint8)


def _shadow(a: np.ndarray, rng: random.Random) -> np.ndarray:
    """A soft shadow (hand / phone) over part of the page."""
    h, w = a.shape[:2]
    mask = np.zeros((h, w), np.float32)
    side = rng.choice(["left", "right", "top", "bottom"])
    d = rng.uniform(0.15, 0.45)
    pts = {"left": [(0, 0), (w * d, 0), (w * d * rng.uniform(0.4, 1.6), h), (0, h)],
           "right": [(w, 0), (w * (1 - d), 0), (w * (1 - d * rng.uniform(0.4, 1.6)), h), (w, h)],
           "top": [(0, 0), (w, 0), (w, h * d), (0, h * d * rng.uniform(0.4, 1.6))],
           "bottom": [(0, h), (w, h), (w, h * (1 - d)), (0, h * (1 - d * rng.uniform(0.4, 1.6)))]}[side]
    cv2.fillPoly(mask, [np.array(pts, np.int32)], 1.0)
    mask = cv2.GaussianBlur(mask, (0, 0), max(h, w) * 0.03)
    dark = rng.uniform(0.55, 0.8)
    return np.clip(a.astype(np.float32) * (1 - (1 - dark) * mask[..., None]), 0, 255).astype(np.uint8)


def _background(h: int, w: int, rng: random.Random) -> np.ndarray:
    kind = rng.choice(["wood", "desk", "cloth", "sheet", "steel"])
    base = {"wood": (120, 82, 50), "desk": (196, 196, 190), "cloth": (40, 48, 70), "sheet": (225, 215, 200),
            "steel": (150, 155, 160)}[kind]
    a = np.empty((h, w, 3), np.float32)
    a[:] = base
    a *= (0.8 + 0.4 * _smooth_noise(h, w, rng, 5))[..., None]
    if kind == "wood":
        grain = cv2.resize(_np_rng(rng).random((h // 6 + 1, 3)).astype(np.float32), (w, h))
        a *= (0.85 + 0.3 * grain)[..., None]
    if kind == "sheet":
        for x in range(rng.randint(0, 60), w, rng.randint(90, 160)):
            cv2.line(a, (x, 0), (x, h), (170, 120, 140), rng.randint(4, 12))
    return np.clip(_noise(np.clip(a, 0, 255).astype(np.uint8), 4, rng), 0, 255)


def _flatten_light(a: np.ndarray) -> np.ndarray:
    """What scanner apps do: divide by the estimated background so the paper turns white."""
    g = a.astype(np.float32)
    bg = cv2.GaussianBlur(cv2.dilate(g, np.ones((15, 15), np.uint8)), (0, 0), 25)
    return np.clip(g / np.maximum(bg, 1) * 245, 0, 255).astype(np.uint8)


def _sharpen(a: np.ndarray, amount: float) -> np.ndarray:
    b = cv2.GaussianBlur(a, (0, 0), 1.2)
    return cv2.addWeighted(a, 1 + amount, b, -amount, 0)


# ---- profiles -----------------------------------------------------------------------------------------
# each: (rgb array, rng) -> (array, M, meta)

def p_digital(a, rng):
    return a, np.eye(3), {}


def p_flatbed(a, rng, strength=None):
    s = strength or rng.choice([0.6, 1.0, 1.0, 1.4])
    dpi = rng.choices([150, 200, 300], weights=[3, 6, 1])[0]
    M = np.eye(3)
    if dpi != 200:
        a, M = _resize(a, dpi / 200)
    angle = rng.uniform(-1.5, 1.5) * s
    a, R = _rotate(a, angle, (248, 248, 246))
    a = _tint(a, (246, 243, 232), 0.15 * s)
    a = _noise(a, rng.uniform(3, 7) * s, rng)
    a = _blur(a, rng.uniform(0.2, 0.6) * s)
    return a, R @ M, {"angle": round(angle, 2), "dpi": dpi}


def p_phone(a, rng):
    h, w = a.shape[:2]
    ow, oh = int(w * rng.uniform(1.1, 1.35)), int(h * rng.uniform(1.06, 1.25))
    s = rng.uniform(0.84, 0.95) * min(ow / w, oh / h)
    cx, cy = ow / 2 + rng.uniform(-0.03, 0.03) * ow, oh / 2 + rng.uniform(-0.03, 0.03) * oh
    t = math.radians(rng.uniform(-7, 7))
    key = rng.uniform(-0.05, 0.05)  # keystone: top edge narrower or wider than the bottom
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = []
    for (x, y) in src:
        dx, dy = (x - w / 2) * s, (y - h / 2) * s
        dx *= 1 + key * (1 if y == 0 else -1)
        jx, jy = rng.uniform(-0.015, 0.015) * w, rng.uniform(-0.015, 0.015) * h
        dst.append([cx + dx * math.cos(t) - dy * math.sin(t) + jx, cy + dx * math.sin(t) + dy * math.cos(t) + jy])
    dst = np.float32(dst)
    dst[:, 0] = dst[:, 0].clip(4, ow - 4)
    dst[:, 1] = dst[:, 1].clip(4, oh - 4)
    M = cv2.getPerspectiveTransform(src, dst).astype(np.float64)
    page = cv2.warpPerspective(a, M, (ow, oh), flags=cv2.INTER_LINEAR)
    mask = cv2.warpPerspective(np.ones((h, w), np.float32), M, (ow, oh))
    bg = _background(oh, ow, rng)
    # the paper casts a little shadow on the table
    sh = cv2.GaussianBlur(np.roll(mask, (rng.randint(4, 14), rng.randint(4, 14)), (0, 1)), (0, 0), 9)
    bg = (bg.astype(np.float32) * (1 - 0.45 * sh[..., None])).astype(np.uint8)
    out = (bg * (1 - mask[..., None]) + page * mask[..., None]).astype(np.uint8)
    out = _light(out, rng, rng.uniform(0.6, 0.92))
    if rng.random() < 0.45:
        out = _shadow(out, rng)
    cast = np.array([rng.uniform(0.94, 1.06), 1.0, rng.uniform(0.92, 1.06)], np.float32)
    out = np.clip(out.astype(np.float32) * cast, 0, 255).astype(np.uint8)
    if rng.random() < 0.2:
        out = _motion_blur(out, rng.randint(3, 7), rng.uniform(0, 180))
    out = _blur(out, rng.uniform(0.3, 1.3))
    out = _noise(out, rng.uniform(2, 6), rng)
    long_side = rng.choice([1600, 2000, 2400, 2400])
    out, S = _fit_long(out, long_side)
    return out, S @ M, {"angle": round(math.degrees(t), 2), "keystone": round(key, 3), "long_side": long_side}


def p_scan_app(a, rng):
    h, w = a.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src + np.float32([[rng.uniform(-0.012, 0.012) * w, rng.uniform(-0.012, 0.012) * h] for _ in range(4)])
    M = cv2.getPerspectiveTransform(src, dst).astype(np.float64)
    out = cv2.warpPerspective(a, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    out = _light(out, rng, rng.uniform(0.7, 0.95))
    out = _blur(out, rng.uniform(0.3, 0.9))
    out = _noise(out, 3, rng)
    mode = rng.choice(["bw", "magic", "magic"])
    out = _flatten_light(out)
    if mode == "bw":
        g = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY)
        g = np.clip((g.astype(np.float32) - 60) * 255 / 175, 0, 255).astype(np.uint8)
        out = cv2.cvtColor(g, cv2.COLOR_GRAY2RGB)
    else:
        hsv = cv2.cvtColor(out, cv2.COLOR_RGB2HSV).astype(np.float32)
        hsv[..., 1] *= 1.35
        out = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)
    out = _sharpen(out, rng.uniform(0.4, 1.0))
    return out, M, {"mode": mode}


def p_photocopy(a, rng):
    a, M, meta = p_flatbed(a, rng, 1.0)
    g = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY).astype(np.float32)
    g = 255 * (g / 255) ** rng.uniform(1.2, 1.8)  # darker mid-tones
    g = g * rng.uniform(0.86, 0.95) + 8
    h, w = g.shape
    nr = _np_rng(rng)
    speck = nr.random((h, w)) < rng.uniform(0.0005, 0.003)
    g[speck] = nr.uniform(20, 90, speck.sum())
    band = rng.randint(10, 45)
    edge = rng.choice(["left", "right", "top", "bottom"])
    sl = {"left": np.s_[:, :band], "right": np.s_[:, -band:], "top": np.s_[:band, :], "bottom": np.s_[-band:, :]}[edge]
    g[sl] *= rng.uniform(0.15, 0.5)
    for _ in range(rng.randint(0, 3)):  # drum streaks
        x = rng.randint(0, w - 3)
        g[:, x:x + rng.randint(1, 3)] *= rng.uniform(0.8, 0.93)
    g = _blur(np.clip(g, 0, 255).astype(np.uint8), 0.5)
    return g, M, {**meta, "grey": True}


def p_fax(a, rng):
    angle = rng.uniform(-1.0, 1.0)
    a, R = _rotate(a, angle, (255, 255, 255))
    g = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    g, S = _resize(g, rng.uniform(0.48, 0.55))  # ~100 dpi
    g = _noise(g, rng.uniform(6, 14), rng)
    thr = rng.randint(135, 175)
    b = np.where(g > thr, 255, 0).astype(np.uint8)
    nr = _np_rng(rng)
    for _ in range(rng.randint(0, 4)):  # dropped scan lines
        y = rng.randint(0, b.shape[0] - 2)
        b[y:y + rng.randint(1, 2), :] = 255 if rng.random() < 0.6 else 0
    salt = nr.random(b.shape) < 0.0008
    b[salt] = 0
    return b, S @ R, {"angle": round(angle, 2), "threshold": thr, "bilevel": True}


def p_low_quality(a, rng):
    base = rng.choice([p_flatbed, p_phone])
    a, M, meta = base(a, rng)
    long_side = rng.choice([800, 960, 1080, 1280])
    a, S = _fit_long(a, long_side)
    if rng.random() < 0.4:
        a = _motion_blur(a, rng.randint(3, 6), rng.uniform(0, 180))
    a = _blur(a, rng.uniform(0.2, 0.8))
    a = _jpeg_cycle(a, rng.randint(40, 70))  # forwarded more than once
    return a, S @ M, {**meta, "base": base.__name__[2:], "long_side": long_side}


def p_damaged(a, rng):
    h, w = a.shape[:2]
    f = a.astype(np.float32)
    effects = rng.sample(["fold", "stain", "fade", "crumple", "holes"], rng.randint(2, 3))
    if "fade" in effects:  # faded ink over the page or one region
        x0, y0 = rng.randint(0, w // 2), rng.randint(0, h // 2)
        x1, y1 = (w, h) if rng.random() < 0.4 else (x0 + rng.randint(w // 3, w // 2), y0 + rng.randint(h // 4, h // 2))
        amt = rng.uniform(0.3, 0.55)
        f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - amt) + 250 * amt
    if "crumple" in effects:
        n = _smooth_noise(h, w, rng, 14)
        gy, gx = np.gradient(n)
        shade = 1 + 9 * (gx + gy) * max(h, w) / 100
        f *= np.clip(shade, 0.75, 1.08)[..., None]
    if "fold" in effects:
        for _ in range(rng.randint(1, 2)):
            horizontal = rng.random() < 0.6
            pos = rng.uniform(0.3, 0.7) * (h if horizontal else w)
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            d = (yy if horizontal else xx) - pos
            crease = 1 - 0.35 * np.exp(-(d / 2.5) ** 2) + 0.06 * np.exp(-((d - 8) / 10) ** 2)
            f *= crease[..., None]
    if "stain" in effects:
        for _ in range(rng.randint(1, 2)):
            layer = np.zeros((h, w), np.float32)
            c = (rng.randint(0, w), rng.randint(0, h))
            ax = (rng.randint(70, 200), rng.randint(70, 200))
            cv2.ellipse(layer, c, ax, rng.randint(0, 180), 0, 360, 1.0, rng.randint(6, 16))
            cv2.ellipse(layer, c, ax, 0, 0, 360, 0.35, -1)
            layer = cv2.GaussianBlur(layer, (0, 0), 3) * rng.uniform(0.25, 0.5)
            stain = np.array([150, 105, 55], np.float32)
            f = f * (1 - layer[..., None]) + stain * layer[..., None]
    if "holes" in effects:  # punched holes on the left margin
        for y in (h * 0.38, h * 0.62):
            cv2.circle(f, (rng.randint(28, 45), int(y)), rng.randint(14, 18), (55, 55, 55), -1)
    a = np.clip(f, 0, 255).astype(np.uint8)
    a, M, meta = p_flatbed(a, rng, 1.0)
    return a, M, {**meta, "effects": effects}


def p_rotated(a, rng):
    a, M, meta = rng.choice([p_flatbed, p_phone, p_digital])(a, rng)
    k = rng.choice([1, 2, 3])
    a, R = _rot90(a, k)
    return a, R @ M, {**meta, "quarter_turns_ccw": k}


FUNCS = {"digital": p_digital, "flatbed": p_flatbed, "phone": p_phone, "scan_app": p_scan_app,
         "photocopy": p_photocopy, "fax": p_fax, "low_quality": p_low_quality, "damaged": p_damaged,
         "rotated": p_rotated}


def apply(profile: str, img: Image.Image, rng: random.Random) -> tuple[Image.Image, np.ndarray, dict, str, int]:
    """-> (image, M, meta, file format, jpeg quality). Fax pages are saved as 1-bit PNG, photocopies as
    greyscale JPEG, half the digital pages as PNG: the app must cope with all of them."""
    a = np.array(img.convert("RGB"))
    out, M, meta = FUNCS[profile](a, rng)
    if profile == "fax":
        return Image.fromarray(out).convert("1"), M, meta, "png", 0
    pil = Image.fromarray(out, "L" if out.ndim == 2 else "RGB")
    if profile == "digital" and rng.random() < 0.5:
        return pil, M, meta, "png", 0
    q = {"digital": (90, 95), "low_quality": (35, 55), "phone": (72, 90)}.get(profile, (65, 85))
    return pil, M, meta, "jpg", rng.randint(*q)


# ---- marks people add to paper -----------------------------------------------------------------------
def _occupied(spans: list[dict], w: int, h: int, pad: int = 8) -> np.ndarray:
    occ = np.zeros((h, w), bool)
    for s in spans:
        x0, y0, x1, y1 = (int(v) for v in s["bbox"])
        occ[max(0, y0 - pad):min(h, y1 + pad), max(0, x0 - pad):min(w, x1 + pad)] = True
    return occ


def free_spot(spans, w, h, bw, bh, rng, region=(0.0, 0.0, 1.0, 1.0), tries=80):
    occ = _occupied(spans, w, h)
    x_lo, y_lo = int(region[0] * w), int(region[1] * h)
    x_hi, y_hi = int(region[2] * w) - bw, int(region[3] * h) - bh
    if x_hi <= x_lo or y_hi <= y_lo:
        return None
    for _ in range(tries):
        x, y = rng.randint(x_lo, x_hi), rng.randint(y_lo, y_hi)
        if not occ[y:y + bh, x:x + bw].any():
            return x, y
    return None


def signature(img: Image.Image, spans: list[dict], rng: random.Random) -> bool:
    w, h = img.size
    bw, bh = rng.randint(160, 280), rng.randint(50, 90)
    spot = free_spot(spans, w, h, bw, bh, rng, (0.45, 0.55, 0.98, 0.97))
    if not spot:
        return False
    x, y = spot
    d = ImageDraw.Draw(img)
    n = rng.randint(5, 9)
    pts = []
    for i in range(n * 8):
        t = i / (n * 8 - 1)
        px = x + t * bw + 18 * math.sin(t * n * math.pi * 1.7)
        py = y + bh / 2 + bh * 0.38 * math.sin(t * n * math.pi + rng.uniform(-0.4, 0.4))
        pts.append((px, py))
    d.line(pts, fill=rng.choice(INKS), width=rng.randint(2, 3), joint="curve")
    d.line([(x + bw * 0.1, y + bh * 0.85), (x + bw * 0.95, y + bh * 0.78)], fill=rng.choice(INKS), width=2)
    return True


STAMP_COLOURS = [(40, 60, 170), (110, 40, 140), (170, 30, 40)]


def stamp(img: Image.Image, spans: list[dict], rng: random.Random, words: list[str]) -> str | None:
    """A rubber stamp (rectangle or round seal), tilted, semi-transparent. Returns its text: the benchmark
    treats it as optional (neither required nor counted as a false read)."""
    w, h = img.size
    words = [x for x in words if x][:3]
    size = rng.randint(22, 30)
    f = font(size, "bold")
    tw = int(max(f.getlength(x) for x in words)) + 40
    th = len(words) * int(size * 1.35) + 30
    side = max(tw, th) + 20
    layer = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = rng.choice(STAMP_COLOURS)
    alpha = rng.randint(150, 220)
    cx, cy = side / 2, side / 2
    if rng.random() < 0.5:
        d.rectangle([cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2], outline=col + (alpha,), width=4)
        d.rectangle([cx - tw / 2 + 7, cy - th / 2 + 7, cx + tw / 2 - 7, cy + th / 2 - 7], outline=col + (alpha,), width=1)
    else:
        r = side / 2 - 4
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col + (alpha,), width=4)
        d.ellipse([cx - r + 9, cy - r + 9, cx + r - 9, cy + r - 9], outline=col + (alpha,), width=1)
    y = cy - len(words) * size * 1.35 / 2
    for x in words:
        d.text((cx, y), x, font=f, fill=col + (alpha,), anchor="ma")
        y += size * 1.35
    layer = layer.rotate(rng.uniform(-25, 25), resample=Image.Resampling.BICUBIC, expand=True)
    spot = free_spot(spans, w, h, layer.width, layer.height, rng, (0.05, 0.45, 0.98, 0.96)) or \
        (rng.randint(0, max(0, w - layer.width)), rng.randint(int(h * 0.5), max(int(h * 0.5), h - layer.height)))
    img.paste(layer, spot, layer)
    return " ".join(words)


def highlight(img: Image.Image, spans: list[dict], rng: random.Random) -> bool:
    cand = [s for s in spans if len(s["text"]) > 6 and not s["hand"]]
    if not cand:
        return False
    s = rng.choice(cand)
    x0, y0, x1, y1 = s["bbox"]
    a = np.array(img).astype(np.float32)
    col = np.array(rng.choice([(255, 240, 80), (140, 240, 140), (255, 160, 200)]), np.float32) / 255
    ys, xs = slice(max(0, int(y0) - 3), int(y1) + 3), slice(max(0, int(x0) - 4), int(x1) + 4)
    a[ys, xs] *= col
    img.paste(Image.fromarray(a.clip(0, 255).astype(np.uint8)))
    return True


PEN_NOTES = ["Seen", "Reviewed - OK", "Continue same Rx", "Rpt KFT after 1 month", "Pt informed",
             "Refer to Cardiology", "Copy given to patient", "Review SOS", "Dr. to see", "Fasting sample",
             "Urgent", "Discussed with family"]


def pen_note(page, spans: list[dict], rng: random.Random) -> str | None:
    """A short handwritten remark in a free margin. Drawn through the page's recording Draw, so it becomes
    part of the transcription (handwritten)."""
    from .canvas import HAND, HAND_SCALE
    img = page.img
    w, h = img.size
    note = rng.choice(PEN_NOTES)
    if rng.random() < 0.5:
        note += f" {rng.randint(1, 28)}/{rng.randint(1, 12)}"
    hand = rng.choice(list(HAND))
    f = font(int(rng.randint(24, 34) * HAND_SCALE[hand] * w / 1654), hand)
    bw, bh = int(f.getlength(note)) + 10, int(f.size * 1.5)
    spot = free_spot(spans, w, h, bw, bh, rng, (0.03, 0.08, 0.98, 0.95))
    if not spot:
        return None
    page.d.text(spot, note, font=f, fill=rng.choice(INKS))
    return note


def fax_header(page, spans: list[dict], rng: random.Random) -> str | None:
    img = page.img
    w, h = img.size
    f = font(max(14, int(18 * w / 1654)), "mono")
    when = f"{rng.choice(['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV'])}-" \
           f"{rng.randint(1, 28):02d}-2026 {rng.randint(8, 19):02d}:{rng.randint(0, 59):02d}"
    s = f"{when}  FROM: 0{rng.randint(11, 189)} {rng.randint(2000000, 2999999)}  " \
        f"TO: 0{rng.randint(11, 189)} {rng.randint(2000000, 2999999)}  P.{rng.randint(1, 3):02d}"
    if any(sp["bbox"][1] < f.size * 2.2 for sp in spans):
        return None
    page.d.text((max(10, (w - f.getlength(s)) / 2), 6), s, font=f, fill=(0, 0, 0))
    return s
