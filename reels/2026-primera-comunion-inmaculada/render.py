"""Reel 9:16 — Primeras Comuniones · Fiesta de la Inmaculada Concepción
Colegio Oratorio Don Bosco, Santiago.

Monta las fotos y videos con movimiento (Ken Burns), transiciones sincronizadas
con un pulso de 72 bpm, textos animados, marco dorado, logo del colegio
(sello en la esquina, marca de agua y cierre) e iconografía eucarística y mariana.

Uso:
  python3 render.py --media DIR_FOTOS --fonts DIR_FUENTES --logo logo.png \
      --timeline timeline.json --out reel.mp4 [--audio musica.wav] [--preview 12.0,33.5]
Sin --audio exporta el video mudo (para agregar el audio en Instagram).

Las fotos se buscan por su nombre de archivo (ver PHOTOS). Ni las fotos ni el
video final se suben al repositorio: muestran a menores de edad.
"""
import argparse
import json
import math
import os
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30

# ---------------------------------------------------------------- identidad
GOLD = (250, 214, 64)        # amarillo del logo, levemente cálido para textos
GOLD_DEEP = (214, 168, 24)
BRAND_YELLOW = (252, 228, 0)
BRAND_NAVY = (0, 17, 57)
IVORY = (251, 248, 241)
NAVY = BRAND_NAVY
MARIAN = (38, 84, 150)
WHITE = (255, 255, 255)
WORDMARK = "COLEGIO ORATORIO DON BOSCO"

PHOTOS = {
    "candelas": "ae290a57-image.jpg",
    "homilia": "c273435d-image.jpg",
    "altar_maria": "40a7bf77-image.jpg",
    "nino_micro": "31e8d3c3-image.jpg",
    "bendicion1": "8e093b72-image.jpg",
    "familias": "804f7c17-image.jpg",
    "oracion": "b4133a9f-image.jpg",
    "consagracion": "7d9467eb-image.jpg",
    "cirio": "09ba5f32-image.jpg",
    "bendicion2": "7ee6478b-image.jpg",
    "grupo": "5f809cc8-image.jpg",
    "comunion": "7d5134de-image.jpg",
    "nina_micro": "3b635d25-image.jpg",
}
VIDEOS = {
    "nave": "1dcb7d78-91c79b36-d247-4887-9e11-9cc9fb05051c.mov",
    "bancas": "d54576ff-ffb95d6f-74b5-4224-8b1e-e95b650f2360.mov",
}

ARGS = None
G = {}  # recursos cargados (fork-safe para multiprocessing)


# ---------------------------------------------------------------- utilidades
def clamp01(x):
    return max(0.0, min(1.0, x))


def ease(x):  # easeInOutCubic
    x = clamp01(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


def font(name, size, weight=None):
    path = os.path.join(ARGS.fonts, name)
    f = ImageFont.truetype(path, size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def grade(img):
    """Gradación cálida y suave, común a todo el material."""
    a = np.asarray(img).astype(np.float32) / 255.0
    a = a * 0.94 + 0.03  # levanta negros, baja blancos quemados
    a = a + 0.35 * (a - a ** 2) * (2 * a - 1)  # curva S suave (recupera contraste medio)
    lum = a.mean(axis=2, keepdims=True)
    a = lum + (a - lum) * 1.06
    a[..., 0] *= 1.025
    a[..., 2] *= 0.965
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def prep_photo(path, upscale=2):
    im = Image.open(path).convert("RGB")
    im = im.resize((im.width * upscale, im.height * upscale), Image.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
    return grade(im)


def kenburns(src, cx, cy, z, out=(W, H)):
    """Encuadre tipo cover: z=1 llena el cuadro; cx, cy normalizados."""
    sw, sh = src.size
    ow, oh = out
    base = max(ow / sw, oh / sh)
    cw, ch = ow / (base * z), oh / (base * z)
    x0 = min(max(cx * sw - cw / 2, 0), sw - cw)
    y0 = min(max(cy * sh - ch / 2, 0), sh - ch)
    return src.transform(out, Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC)


def kb_lerp(src, a, b, p):
    p = ease(p) * 0.85 + p * 0.15
    return kenburns(src, lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p))


def to_f(img):
    return np.asarray(img, dtype=np.float32) / 255.0


def fast_blur(arr, radius):
    if radius < 0.5:
        return arr
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    small = im.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius / 4))
    return to_f(small.resize((W, H), Image.BICUBIC))


def blurred_bg(img, darken=0.5, tint=None):
    small = img.resize((W // 6, H // 6), Image.BILINEAR) if img.size == (W, H) else kenburns(img, 0.5, 0.5, 1.15, (W // 6, H // 6))
    small = small.filter(ImageFilter.GaussianBlur(9))
    a = to_f(small.resize((W, H), Image.BICUBIC)) * darken
    if tint is not None:
        a = a * 0.75 + np.array(tint, np.float32) / 255 * 0.25 * darken
    return a


def paste(frame, rgba, x, y, opacity=1.0):
    """Composición alfa de un sprite RGBA (np float, premultiplicado no) sobre frame."""
    if opacity <= 0.001:
        return frame
    h, w = rgba.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0:
        return frame
    s = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[..., 3:4] * opacity
    region = frame[y0:y1, x0:x1]
    frame[y0:y1, x0:x1] = region * (1 - a) + s[..., :3] * a
    return frame


def rgba_f(im):
    return np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0


# ---------------------------------------------------------------- texto
def text_size(draw, txt, f, tracking=0):
    if tracking == 0:
        b = draw.textbbox((0, 0), txt, font=f)
        return b[2] - b[0], b
    w = sum(draw.textlength(c, font=f) for c in txt) + tracking * (len(txt) - 1)
    b = draw.textbbox((0, 0), txt, font=f)
    return int(w), b


def draw_line(draw, xy, txt, f, fill, tracking=0, anchor_center=True):
    x, y = xy
    w, b = text_size(draw, txt, f, tracking)
    if anchor_center:
        x -= w / 2
    if tracking == 0:
        draw.text((x - b[0], y), txt, font=f, fill=fill)
    else:
        for c in txt:
            draw.text((x, y), c, font=f, fill=fill)
            x += draw.textlength(c, font=f) + tracking


def text_block(lines, shadow=True, glow=None, pad=60):
    """lines: [(texto, fuente, color, tracking, espacio_despues)] -> sprite RGBA float + ancla."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    widths, heights = [], []
    for txt, f, col, tr, gap in lines:
        w, b = text_size(tmp, txt, f, tr)
        widths.append(w)
        asc, desc = f.getmetrics()
        heights.append(asc + desc)
    bw = max(widths) + pad * 2
    bh = sum(heights) + sum(l[4] for l in lines) + pad * 2
    im = Image.new("RGBA", (int(bw), int(bh)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = pad
    for (txt, f, col, tr, gap), hgt in zip(lines, heights):
        draw_line(d, (bw / 2, y), txt, f, col + (255,), tr)
        y += hgt + gap
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        alpha = im.split()[3].filter(ImageFilter.GaussianBlur(14))
        sh.putalpha(alpha.point(lambda v: int(v * 0.85)))
        out = Image.alpha_composite(out, sh)
        alpha2 = im.split()[3].filter(ImageFilter.GaussianBlur(3))
        sh2 = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh2.putalpha(alpha2.point(lambda v: int(v * 0.55)))
        out = Image.alpha_composite(out, sh2)
    if glow is not None:
        gl = Image.new("RGBA", im.size, glow + (0,))
        gl.putalpha(im.split()[3].filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.9)))
        out = Image.alpha_composite(out, gl)
    out = Image.alpha_composite(out, im)
    return rgba_f(out)


class Text:
    """Texto animado: sube y aparece; opcionalmente se 'escribe' (barrido)."""

    def __init__(self, sprite, cy, t_in, t_out, mode="rise", cx=W / 2, dur=0.7):
        self.s, self.cx, self.cy = sprite, cx, cy
        self.t_in, self.t_out, self.mode, self.dur = t_in, t_out, mode, dur

    def draw(self, frame, t):
        if t < self.t_in or t > self.t_out + 0.5:
            return frame
        p = ease_out((t - self.t_in) / self.dur)
        q = 1 - ease((t - self.t_out) / 0.45) if t > self.t_out else 1.0
        h, w = self.s.shape[:2]
        x, y = self.cx - w / 2, self.cy - h / 2
        if self.mode == "rise":
            return paste(frame, self.s, x, y + 28 * (1 - p), p * q)
        if self.mode == "wipe":  # revelado de izquierda a derecha con borde suave
            k = ease((t - self.t_in) / self.dur)
            edge = np.clip((np.arange(w)[None, :, None] - (k * (w + 160) - 160)) / 160, 0, 1)
            s = self.s.copy()
            s[..., 3:4] *= (1 - edge)
            return paste(frame, s, x, y, q)
        return frame


def scrim(frame, cy, height, strength=0.55):
    """Banda oscura suave detrás del texto para legibilidad."""
    y = np.arange(H, dtype=np.float32)[:, None, None]
    m = np.exp(-((y - cy) / (height / 2)) ** 4) * strength
    return frame * (1 - m)


# ---------------------------------------------------------------- adornos
def star_sprite(r, color, glow=True):
    S = 4
    size = int(r * 2 + 40)
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size * S / 2
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r * S if i % 2 == 0 else r * S * 0.42
        pts.append((c + rr * math.cos(ang), c + rr * math.sin(ang)))
    d.polygon(pts, fill=color + (255,))
    im = im.resize((size, size), Image.LANCZOS)
    if glow:
        g = Image.new("RGBA", im.size, color + (0,))
        g.putalpha(im.split()[3].filter(ImageFilter.GaussianBlur(7)).point(lambda v: int(v * 0.8)))
        im = Image.alpha_composite(g, im)
    return rgba_f(im)


def draw_stars(frame, t, t0, cx, cy, radius, sprite, rot_speed=0.06):
    """Corona de doce estrellas (Ap 12,1): aparecen una a una y giran lento."""
    h, w = sprite.shape[:2]
    for i in range(12):
        ti = t0 + i * 0.07
        p = ease_out((t - ti) / 0.5)
        if p <= 0:
            continue
        ang = -math.pi / 2 + i * 2 * math.pi / 12 + (t - t0) * rot_speed
        tw = 0.85 + 0.15 * math.sin(t * 3.1 + i * 1.7)
        x = cx + radius * math.cos(ang) - w / 2
        y = cy + radius * math.sin(ang) - h / 2
        paste(frame, sprite, x, y, p * tw)
    return frame


def make_frame_overlay():
    """Marco dorado fino + sello del logo en la esquina superior derecha.
    El sello queda bajo y=285 para verse también en el recorte 4:5 del feed,
    y lejos de los botones de Instagram (lado derecho, desde y≈1000)."""
    S = 2
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = 38 * S
    d.rounded_rectangle((m, m, W * S - m, H * S - m), radius=30 * S, outline=GOLD + (215,), width=2 * S)
    m2 = 48 * S
    d.rounded_rectangle((m2, m2, W * S - m2, H * S - m2), radius=22 * S, outline=GOLD + (90,), width=1 * S)
    im = im.resize((W, H), Image.LANCZOS)
    bug = G["bug"]
    bug_im = Image.fromarray((bug * 255).astype(np.uint8), "RGBA")
    im.alpha_composite(bug_im, (int(BUG_C[0] - bug.shape[1] / 2), int(BUG_C[1] - bug.shape[0] / 2)))
    return rgba_f(im)


BUG_C = (946, 316)


# ---------------------------------------------------------------- logo
def load_logo(path):
    """Separa el logo de su fondo azul: alfa desde el canal rojo (amarillo y rojo
    tienen R alto, el azul R=0), color des-premultiplicado y bordes nítidos."""
    im = Image.open(path).convert("RGB")
    im = im.resize((im.width * 4, im.height * 4), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255
    bg = np.array(BRAND_NAVY, np.float32) / 255
    a0 = np.clip(a[..., 0:1] / 0.93, 0, 1)
    col = np.clip((a - (1 - a0) * bg) / np.maximum(a0, 1e-3), 0, 1)
    al = np.clip((a0 - 0.22) / 0.45, 0, 1)
    al = al * al * (3 - 2 * al)
    rgba = np.concatenate([col, al], axis=2)
    return Image.fromarray((rgba * 255).astype(np.uint8), "RGBA")


def logo_part(part):
    lg = G["logo_img"]
    k = lg.width / 447
    box = {"full": (118, 66, 326, 380), "mono": (118, 122, 326, 380)}[part]
    return lg.crop(tuple(int(v * k) for v in box))


def logo_sprite(part, height, tint=None, alpha=1.0, glow=None):
    im = logo_part(part)
    w = int(im.width * height / im.height)
    im = im.resize((w, int(height)), Image.LANCZOS)
    if tint is not None:
        solid = Image.new("RGBA", im.size, tint + (0,))
        solid.putalpha(im.split()[3])
        im = solid
    pad = 40 if glow else 0
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    if glow:
        g = Image.new("RGBA", out.size, glow + (0,))
        a = Image.new("L", out.size, 0)
        a.paste(im.split()[3], (pad, pad))
        g.putalpha(a.filter(ImageFilter.GaussianBlur(16)).point(lambda v: int(v * 0.7)))
        out = Image.alpha_composite(out, g)
    out.alpha_composite(im, (pad, pad))
    f = rgba_f(out)
    f[..., 3] *= alpha
    return f


def make_bug(d=136):
    """Sello circular como el avatar del colegio: fondo azul, aro amarillo, logo."""
    S = 4
    size = d + 60
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    c = size * S / 2
    r = d * S / 2
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((c - r, c - r + 10 * S, c + r, c + r + 10 * S), fill=(0, 0, 0, 150))
    sh = sh.filter(ImageFilter.GaussianBlur(10 * S))
    im = Image.alpha_composite(im, sh)
    dr = ImageDraw.Draw(im)
    dr.ellipse((c - r, c - r, c + r, c + r), fill=BRAND_NAVY + (240,))
    dr.ellipse((c - r, c - r, c + r, c + r), outline=BRAND_YELLOW + (255,), width=3 * S)
    lg = logo_part("full")
    lh = int(d * 0.66 * S)
    lg = lg.resize((int(lg.width * lh / lg.height), lh), Image.LANCZOS)
    im.alpha_composite(lg, (int(c - lg.width / 2), int(c - lg.height / 2 + 2 * S)))
    return rgba_f(im.resize((size, size), Image.LANCZOS))


# ---------------------------------------------------------------- iconografía eucarística
def chalice_sprite(height, color=GOLD, host=IVORY, rays=True, glow=True):
    """Cáliz con la hostia y rayos: el signo de la Primera Comunión."""
    S = 4
    bw, bh = 400, 500
    im = Image.new("RGBA", (bw * S, bh * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda pts: [(x * S, y * S) for x, y in pts]
    cx, hy, hr = 200, 132, 66
    if rays:
        for i in range(24):
            ang = i * 2 * math.pi / 24
            L = 128 if i % 2 == 0 else 100
            wv = 0.055 if i % 2 == 0 else 0.04
            d.polygon(P([(cx + (hr + 8) * math.cos(ang - wv), hy + (hr + 8) * math.sin(ang - wv)),
                         (cx + L * math.cos(ang), hy + L * math.sin(ang)),
                         (cx + (hr + 8) * math.cos(ang + wv), hy + (hr + 8) * math.sin(ang + wv))]),
                      fill=color + (235,))
    # copa
    bowl = [(cx + 92 * math.cos(t), 206 + 112 * math.sin(t)) for t in np.linspace(0, math.pi, 40)]
    d.polygon(P([(cx - 98, 200), (cx + 98, 200)] + bowl[::-1][::-1]), fill=color + (255,))
    d.rectangle(P([(cx - 98, 196), (cx + 98, 212)]), fill=color + (255,))
    d.polygon(P([(cx - 14, 312), (cx + 14, 312), (cx + 9, 420), (cx - 9, 420)]), fill=color + (255,))
    d.ellipse(P([(cx - 30, 346), (cx + 30, 378)]), fill=color + (255,))
    d.polygon(P([(cx - 10, 412), (cx + 10, 412), (cx + 78, 466), (cx - 78, 466)]), fill=color + (255,))
    d.ellipse(P([(cx - 82, 454), (cx + 82, 482)]), fill=color + (255,))
    # hostia con cruz
    d.ellipse(P([(cx - hr, hy - hr), (cx + hr, hy + hr)]), fill=host + (255,), outline=color + (255,), width=5 * S)
    d.rectangle(P([(cx - 5, hy - 38), (cx + 5, hy + 38)]), fill=color + (255,))
    d.rectangle(P([(cx - 28, hy - 14), (cx + 28, hy - 4)]), fill=color + (255,))
    im = im.resize((bw, bh), Image.LANCZOS)
    im = im.resize((int(bw * height / bh), int(height)), Image.LANCZOS)
    if glow:
        pad = 30
        out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
        g = Image.new("RGBA", out.size, (255, 236, 160, 0))
        a = Image.new("L", out.size, 0)
        a.paste(im.split()[3], (pad, pad))
        g.putalpha(a.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.75)))
        out = Image.alpha_composite(out, g)
        out.alpha_composite(im, (pad, pad))
        im = out
    return rgba_f(im)


def host_sprite(d=30, color=GOLD):
    S = 4
    size = d + 24
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    c, r = size * S / 2, d * S / 2
    dr.ellipse((c - r, c - r, c + r, c + r), fill=IVORY + (255,), outline=color + (255,), width=int(2.5 * S))
    dr.rectangle((c - 1.3 * S, c - r * 0.58, c + 1.3 * S, c + r * 0.58), fill=color + (255,))
    dr.rectangle((c - r * 0.4, c - r * 0.25, c + r * 0.4, c - r * 0.25 + 2.6 * S), fill=color + (255,))
    im = im.resize((size, size), Image.LANCZOS)
    g = Image.new("RGBA", im.size, (255, 236, 160, 0))
    g.putalpha(im.split()[3].filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * 0.8)))
    return rgba_f(Image.alpha_composite(g, im))


def rays_sprite(R=460, n=30, seed=3):
    """Rayos de luz radiales (aditivos) para la hostia en el clímax."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    r = np.sqrt(x ** 2 + y ** 2) + 1e-3
    th = np.arctan2(y, x)
    acc = np.zeros_like(r)
    for _ in range(n):
        a0 = rng.uniform(-math.pi, math.pi)
        wd = rng.uniform(0.012, 0.035)
        ln = rng.uniform(0.45, 1.0) * R
        dth = np.angle(np.exp(1j * (th - a0)))
        acc += np.exp(-(dth / wd) ** 2) * np.exp(-r / (ln * 0.45)) * rng.uniform(0.5, 1.0)
    bloom = np.exp(-(r / 34) ** 2) * 1.2 + np.exp(-(r / 110) ** 2) * 0.35
    a = np.clip(acc * 0.9 + bloom, 0, 1.6)
    out = np.zeros(r.shape + (4,), np.float32)
    out[..., 0], out[..., 1], out[..., 2] = 1.0, 0.93, 0.72
    out[..., 3] = a
    return out


def add_light(frame, sp, cx, cy, k):
    if k <= 0.01:
        return frame
    h, w = sp.shape[:2]
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    xs, ys, xe, ye = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if xe <= xs or ye <= ys:
        return frame
    s = sp[ys - y0:ye - y0, xs - x0:xe - x0]
    frame[ys:ye, xs:xe] += s[..., :3] * s[..., 3:4] * k
    return frame


def kb_point(src, a, b, p, px, py):
    """Dónde cae un punto de la foto (normalizado) en el cuadro, siguiendo el Ken Burns."""
    p = ease(p) * 0.85 + p * 0.15
    cx, cy, z = lerp(a[0], b[0], p), lerp(a[1], b[1], p), lerp(a[2], b[2], p)
    sw, sh = src.size
    base = max(W / sw, H / sh)
    cw, ch = W / (base * z), H / (base * z)
    x0 = min(max(cx * sw - cw / 2, 0), sw - cw)
    y0 = min(max(cy * sh - ch / 2, 0), sh - ch)
    return (px * sw - x0) * base * z, (py * sh - y0) * base * z


def make_vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H * 0.47) / (H * 0.6)) ** 2)
    v = 1 - 0.38 * np.clip(r, 0, 1.4) ** 2.4
    return np.clip(v, 0.45, 1)[..., None]


def make_grain(n=8):
    rng = np.random.default_rng(7)
    out = []
    for _ in range(n):
        g = rng.standard_normal((H // 2, W // 2)).astype(np.float32)
        g = np.asarray(Image.fromarray(((g * 40) + 128).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), np.float32)
        out.append(((g - 128) / 40 * 0.010)[..., None])
    return out


def make_leak():
    """Fuga de luz cálida (dorada/ámbar), se desplaza en transiciones."""
    w2 = W * 2
    y, x = np.mgrid[0:H // 4, 0:w2 // 4].astype(np.float32) * 4
    leak = np.zeros((H // 4, w2 // 4, 3), np.float32)
    blobs = [(0.25, 0.30, 520, (1.0, 0.62, 0.25)), (0.55, 0.65, 640, (1.0, 0.82, 0.45)),
             (0.80, 0.25, 460, (1.0, 0.50, 0.30)), (0.40, 0.90, 420, (1.0, 0.90, 0.70))]
    for bx, by, rad, col in blobs:
        d2 = ((x - bx * w2) ** 2 + (y - by * H) ** 2) / rad ** 2
        leak += np.exp(-d2)[..., None] * np.array(col, np.float32)
    im = Image.fromarray((np.clip(leak, 0, 1) * 255).astype(np.uint8)).resize((w2, H), Image.BICUBIC)
    return to_f(im)


def leak_at(p, strength):
    leak = G["leak"]
    off = int(lerp(0, W, p))
    return leak[:, off:off + W] * strength


def screen(a, b):
    return 1 - (1 - a) * (1 - b)


class Particles:
    def __init__(self, n=46, seed=12):
        rng = np.random.default_rng(seed)
        self.x = rng.uniform(0, W, n)
        self.y = rng.uniform(0, H, n)
        self.v = rng.uniform(12, 38, n)
        self.size = rng.choice([6, 10, 16, 26], n, p=[0.4, 0.3, 0.2, 0.1])
        self.ph = rng.uniform(0, 6.28, n)
        self.sprites = {}
        for s in (6, 10, 16, 26):
            r = s * 2
            yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
            a = np.exp(-(xx ** 2 + yy ** 2) / (2 * (s / 2.2) ** 2))
            rgba = np.zeros(a.shape + (4,), np.float32)
            rgba[..., 0], rgba[..., 1], rgba[..., 2] = 1.0, 0.88, 0.6
            rgba[..., 3] = a * (0.55 if s > 12 else 0.85)
            self.sprites[s] = rgba

    def draw(self, frame, t, amount):
        if amount <= 0.01:
            return frame
        for i in range(len(self.x)):
            y = (self.y[i] - self.v[i] * t) % (H + 100) - 50
            x = self.x[i] + 18 * math.sin(t * 0.5 + self.ph[i])
            tw = 0.5 + 0.5 * math.sin(t * 1.3 + self.ph[i])
            sp = self.sprites[self.size[i]]
            h, w = sp.shape[:2]
            # suma aditiva (luz)
            x0, y0 = int(x - w / 2), int(y - h / 2)
            xs, ys = max(x0, 0), max(y0, 0)
            xe, ye = min(x0 + w, W), min(y0 + h, H)
            if xe <= xs or ye <= ys:
                continue
            s = sp[ys - y0:ye - y0, xs - x0:xe - x0]
            frame[ys:ye, xs:xe] += s[..., :3] * s[..., 3:4] * (amount * tw * 0.55)
        return frame


# ---------------------------------------------------------------- recursos
def load_video_frames(path, n_max=None):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    w, h = map(int, probe.strip().split(",")[:2])
    arr = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    return [grade(Image.fromarray(a)) for a in arr[:n_max]]


def card_sprite(img, width, border=16, rot=0.0, shadow=True):
    """Foto como tarjeta: borde marfil, sombra suave, leve rotación."""
    h = int(img.height * width / img.width)
    ph = img.resize((width, h), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.5, 50, 2))
    card = Image.new("RGBA", (width + border * 2, h + border * 2), IVORY + (255,))
    card.paste(ph, (border, border))
    if rot:
        card = card.rotate(rot, resample=Image.BICUBIC, expand=True)
    pad = 70
    out = Image.new("RGBA", (card.width + pad * 2, card.height + pad * 2), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        a = Image.new("L", out.size, 0)
        a.paste(card.split()[3], (pad, pad + 22))
        sh.putalpha(a.filter(ImageFilter.GaussianBlur(26)).point(lambda v: int(v * 0.6)))
        out = Image.alpha_composite(out, sh)
    out.alpha_composite(card, (pad, pad))
    return rgba_f(out)


def load_resources():
    m = ARGS.media
    G["ph"] = {k: prep_photo(os.path.join(m, v), upscale=2 if k != "grupo" else 1) for k, v in PHOTOS.items()}
    G["vid"] = {k: load_video_frames(os.path.join(m, v)) for k, v in VIDEOS.items()}
    G["logo_img"] = load_logo(ARGS.logo)
    G["bug"] = make_bug()
    G["overlay"] = make_frame_overlay()
    G["watermark"] = logo_sprite("mono", 1180, tint=BRAND_YELLOW, alpha=0.065)
    G["logo_end"] = logo_sprite("full", 400, glow=(80, 70, 0))
    G["chalice"] = chalice_sprite(190)
    G["chalice_s"] = chalice_sprite(118)
    G["host"] = host_sprite(30)
    G["rays"] = rays_sprite()
    G["vignette"] = make_vignette()
    G["grain"] = make_grain()
    G["leak"] = make_leak()
    G["particles"] = Particles()
    G["star"] = star_sprite(15, GOLD)
    G["star_big"] = star_sprite(19, GOLD)
    build_texts()
    build_cards()
    G["end_bg"] = make_end_bg()


def F(name, size, w=None):
    return font(name, size, w)


PF = "PlayfairDisplay[wght].ttf"
PFI = "PlayfairDisplay-Italic[wght].ttf"
GV = "GreatVibes-Regular.ttf"
MS = "Montserrat[wght].ttf"
CGI = "CormorantGaramond-Italic[wght].ttf"


def build_texts():
    T = {}
    T["hook_label"] = text_block([("PRIMERA COMUNIÓN 2026", F(MS, 34, 650), GOLD, 9, 0)])
    T["hook"] = text_block([("Recibir a Jesús", F(PFI, 96, 600), WHITE, 0, 4), ("por primera vez", F(PFI, 96, 600), WHITE, 0, 0)])
    T["fiesta"] = text_block([("Fiesta de la", F(GV, 112), GOLD, 0, 0)], glow=(120, 90, 20))
    T["inmaculada"] = text_block([("Inmaculada", F(PF, 112, 600), WHITE, 0, 0), ("Concepción", F(PF, 112, 600), WHITE, 0, 0)])
    T["manto"] = text_block([("Bajo el manto", F(PFI, 92, 500), WHITE, 0, 6), ("de María", F(PFI, 92, 500), WHITE, 0, 0)])
    T["1841_label"] = text_block([("SAN JUAN BOSCO · TURÍN", F(MS, 28, 600), GOLD, 8, 0)])
    T["1841"] = text_block([("8 de diciembre de 1841", F(PF, 76, 700), GOLD, 0, 0)], glow=(90, 60, 10))
    T["1841_body"] = text_block([("Don Bosco comenzó su Oratorio", F(CGI, 66, 600), WHITE, 0, 6),
                                 ("con un joven y un Avemaría.", F(CGI, 66, 600), WHITE, 0, 0)])
    T["185a"] = text_block([("185 años después,", F(PFI, 84, 600), GOLD, 0, 0)])
    T["185b"] = text_block([("María nos sigue", F(PF, 90, 600), WHITE, 0, 4), ("llevando a Jesús.", F(PF, 90, 600), WHITE, 0, 0)])
    T["luz"] = text_block([("«Ustedes son", F(PFI, 90, 600), WHITE, 0, 4), ("la luz del mundo»", F(PFI, 90, 600), WHITE, 0, 0)])
    T["luz_ref"] = text_block([("MT 5, 14", F(MS, 30, 600), GOLD, 10, 0)])
    T["pan"] = text_block([("«Yo soy", F(PFI, 96, 600), WHITE, 0, 4), ("el pan de vida»", F(PFI, 96, 600), WHITE, 0, 0)])
    T["pan_ref"] = text_block([("JN 6, 35", F(MS, 30, 600), GOLD, 10, 0)])
    T["amen"] = text_block([("Amén", F(GV, 250), WHITE, 0, 0)], glow=GOLD_DEEP, pad=80)
    T["savio"] = text_block([("«Mis amigos serán", F(PFI, 86, 600), WHITE, 0, 4),
                             ("Jesús y María»", F(PFI, 86, 600), WHITE, 0, 0)])
    T["savio_ref"] = text_block([("DOMINGO SAVIO · SU PRIMERA COMUNIÓN", F(MS, 25, 600), GOLD, 6, 0)])
    T["pc_script"] = text_block([("Primera Comunión", F(GV, 132), GOLD, 0, 0)], glow=(110, 80, 15))
    T["pc_year"] = text_block([("2 0 2 6", F(MS, 40, 600), WHITE, 6, 0)])
    T["gracias"] = text_block([("Gracias, familias, por caminar con ellos.", F(CGI, 52, 600), WHITE, 0, 0)])
    T["end_odb"] = text_block([("COLEGIO ORATORIO DON BOSCO", F(MS, 33, 700), IVORY, 7, 0)], shadow=False)
    T["end_stgo"] = text_block([("SANTIAGO · CHILE", F(MS, 25, 600), GOLD, 10, 0)], shadow=False)
    T["end_ruega"] = text_block([("María Inmaculada,", F(GV, 88), GOLD, 0, 0), ("ruega por nosotros", F(GV, 88), GOLD, 0, 0)],
                                shadow=False, glow=(60, 50, 0))
    T["end_tag"] = text_block([("PRIMERAS COMUNIONES 2026", F(MS, 27, 600), IVORY, 7, 0)], shadow=False)
    G["T"] = T


def build_cards():
    ph = G["ph"]
    G["card_b2"] = card_sprite(ph["bendicion2"], 760, rot=-3.0)
    G["card_b1"] = card_sprite(ph["bendicion1"], 760, rot=2.6)
    G["card_nino"] = card_sprite(ph["nino_micro"], 440, border=12, rot=-2.2)
    G["card_nina"] = card_sprite(ph["nina_micro"], 440, border=12, rot=2.0)
    G["card_grupo"] = card_sprite(ph["grupo"].crop((70, 300, 1110, 805)), 980, border=14, rot=0)
    G["bg_bend"] = blurred_bg(ph["bendicion2"], 0.45, MARIAN)
    G["bg_duo"] = blurred_bg(ph["nino_micro"], 0.42, MARIAN)
    G["bg_grupo"] = blurred_bg(ph["grupo"], 0.38, NAVY)


def make_end_bg():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    top = np.array(NAVY, np.float32) / 255
    bot = np.array(MARIAN, np.float32) / 255 * 0.85
    k = (y / H)[..., None]
    bg = top * (1 - k) + bot * k
    r = np.sqrt(((x - W / 2) / W) ** 2 + ((y - H * 0.36) / H) ** 2)[..., None]
    bg = bg + np.exp(-(r / 0.28) ** 2) * np.array([0.16, 0.13, 0.07], np.float32)  # halo cálido
    return bg


# ---------------------------------------------------------------- escenas
class Scene:
    def __init__(self, name, start, end, fn):
        self.name, self.start, self.end, self.fn = name, start, end, fn

    def render(self, t):
        return self.fn(self, t, (t - self.start) / max(1e-6, self.end - self.start))


def photo_scene(key, a, b, texts=(), scrims=(), extra=None):
    def fn(sc, t, p):
        fr = to_f(kb_lerp(G["ph"][key], a, b, p))
        for cy, hh, st in scrims:
            fr = scrim(fr, cy, hh, st)
        if extra:
            fr = extra(fr, t, p)
        for tx in texts:
            fr = tx.draw(fr, t)
        return fr
    return fn


def video_scene(key, z0, z1, texts=(), scrims=(), speed=1.0, extra=None):
    def fn(sc, t, p):
        frames = G["vid"][key]
        i = int(max(0, (t - sc.start + 0.25)) * FPS * speed)
        i = min(i, len(frames) - 1)
        z = lerp(z0, z1, p)
        im = kenburns(frames[i], 0.5, 0.5, z).filter(ImageFilter.UnsharpMask(2, 60, 2))
        fr = to_f(im)
        for cy, hh, st in scrims:
            fr = scrim(fr, cy, hh, st)
        if extra:
            fr = extra(fr, t, p)
        for tx in texts:
            fr = tx.draw(fr, t)
        return fr
    return fn


def watermark(fr, p, k=1.0):
    """Monograma del colegio, grande y tenue, en los fondos lisos."""
    wm = G["watermark"]
    return paste(fr, wm, W / 2 - wm.shape[1] / 2, H / 2 - wm.shape[0] / 2 - 30 * p + 40, k)


def build_scenes(bars, final_t, total):
    T = G["T"]
    b = bars
    half = lambda i: (b[i] + b[i + 1]) / 2
    END_CARD = final_t + 3.0
    sc = []

    # 0 · GANCHO: el momento de la comunión, de cerca, abriendo el plano
    sc.append(Scene("hook", 0, b[1], photo_scene(
        "comunion", (0.60, 0.36, 1.75), (0.52, 0.42, 1.22),
        texts=[Text(T["hook_label"], 432, 0.10, b[1] - 0.35),
               Text(G["host"], 432, 0.10, b[1] - 0.35, cx=W / 2 - T["hook_label"].shape[1] / 2 + 18),
               Text(G["host"], 432, 0.10, b[1] - 0.35, cx=W / 2 + T["hook_label"].shape[1] / 2 - 18),
               Text(T["hook"], 580, 0.22, b[1] - 0.35)],
        scrims=[(520, 580, 0.58)])))

    # 1 · Iglesia llena + Inmaculada + corona de 12 estrellas
    def stars1(fr, t, p):
        return draw_stars(fr, t, b[1] + 0.15, W / 2, 560, 118, G["star"])
    sc.append(Scene("nave", b[1], b[2], video_scene(
        "nave", 1.0, 1.08,
        texts=[Text(T["fiesta"], 780, b[1] + 0.45, b[2] - 0.3), Text(T["inmaculada"], 960, b[1] + 0.65, b[2] - 0.3)],
        scrims=[(780, 900, 0.5)], extra=stars1)))

    # 2 · Acercamiento a la imagen de la Inmaculada
    MARY_END = (0.20, 0.42, 1.95)
    sc.append(Scene("maria", b[2], b[3], photo_scene(
        "altar_maria", (0.50, 0.48, 1.02), MARY_END,
        texts=[Text(T["manto"], 1260, b[2] + 0.5, b[3] - 0.2)],
        scrims=[(1260, 460, 0.5)])))

    # 3 · 1841: la Inmaculada y el nacimiento del Oratorio (foco que se desenfoca)
    def fn_1841(s, t, p):
        fr = to_f(kenburns(G["ph"]["altar_maria"], MARY_END[0], MARY_END[1], lerp(MARY_END[2], 2.1, p)))
        k = ease_out(p / 0.35)
        fr = fast_blur(fr, 26 * k)
        navy = np.array(NAVY, np.float32) / 255
        fr = fr * (1 - 0.55 * k) + navy * 0.55 * k * 0.9
        fr = G["particles"].draw(fr, t * 0.6, 0.8 * k)
        fr = watermark(fr, p, k)
        for tx in (Text(T["1841_label"], 760, b[3] + 0.25, b[4] - 0.3),
                   Text(T["1841"], 860, b[3] + 0.35, b[4] - 0.3),
                   Text(T["1841_body"], 1030, b[3] + 0.95, b[4] - 0.3)):
            fr = tx.draw(fr, t)
        return fr
    sc.append(Scene("1841", b[3], b[4], fn_1841))

    # 4 · Hoy: estudiantes en la iglesia
    sc.append(Scene("bancas", b[4], b[5], video_scene(
        "bancas", 1.0, 1.07,
        texts=[Text(T["185a"], 520, b[4] + 0.3, b[5] - 0.3), Text(T["185b"], 680, b[4] + 0.6, b[5] - 0.3)],
        scrims=[(600, 560, 0.55)], speed=1.0)))

    # 5-6 · Ritmo: cortes en medio compás
    sc.append(Scene("homilia", b[5], half(5), photo_scene("homilia", (0.5, 0.5, 1.0), (0.51, 0.44, 1.2))))
    sc.append(Scene("familias", half(5), b[6], photo_scene("familias", (0.30, 0.5, 1.3), (0.62, 0.5, 1.3))))
    sc.append(Scene("oracion", b[6], half(6), photo_scene("oracion", (0.5, 0.55, 1.08), (0.45, 0.6, 1.28))))
    sc.append(Scene("candelas", half(6), b[7], photo_scene("candelas", (0.5, 0.5, 1.05), (0.58, 0.6, 1.32))))

    # 7 · La luz (cirio)
    sc.append(Scene("cirio", b[7], b[8], photo_scene(
        "cirio", (0.5, 0.52, 1.0), (0.47, 0.40, 1.28),
        texts=[Text(T["luz"], 1270, b[7] + 0.3, b[8] - 0.25), Text(T["luz_ref"], 1430, b[7] + 0.7, b[8] - 0.25)],
        scrims=[(1330, 560, 0.6)],
        extra=lambda fr, t, p: screen(fr, leak_at(0.2 + 0.4 * p, 0.10)))))

    # 8 · Bendiciones: tarjetas apiladas
    def fn_cards(s, t, p):
        fr = G["bg_bend"].copy()
        fr = watermark(fr, p)
        fr = G["particles"].draw(fr, t, 0.6)
        ca, cb = G["card_b2"], G["card_b1"]
        pa = ease_out((t - b[8] + 0.15) / 0.5)
        ya = H / 2 - ca.shape[0] / 2 + 40 * (1 - pa)
        fr = paste(fr, ca, W / 2 - ca.shape[1] / 2 - 18, ya - 10, min(1, pa * 1.3))
        tb = half(8)
        if t > tb - 0.25:
            pb = ease_out((t - tb + 0.25) / 0.45)
            yb = H / 2 - cb.shape[0] / 2 + 260 * (1 - pb)
            fr = paste(fr, cb, W / 2 - cb.shape[1] / 2 + 22, yb + 14, min(1, pb * 1.4))
        return fr
    sc.append(Scene("tarjetas", b[8], b[9], fn_cards))

    # 9 · Consagración
    sc.append(Scene("pan", b[9], b[10], photo_scene(
        "consagracion", (0.5, 0.5, 1.0), (0.5, 0.33, 1.32),
        texts=[Text(G["chalice"], 1075, b[9] + 0.2, b[10] - 0.25),
               Text(T["pan"], 1305, b[9] + 0.4, b[10] - 0.25), Text(T["pan_ref"], 1470, b[9] + 0.8, b[10] - 0.25)],
        scrims=[(1270, 760, 0.62)])))

    # 10 · CLÍMAX: la comunión + "Amén"
    def spot(fr, t, p):
        y, x = G["grid"]
        cx, cy = W * 0.56, H * 0.36
        r = np.sqrt(((x - cx) / 620) ** 2 + ((y - cy) / 800) ** 2)
        m = 1 - 0.32 * ease(p) * np.clip(r - 0.35, 0, 1)
        fr = fr * m[..., None]
        hx, hy = kb_point(G["ph"]["comunion"], AMEN_A, AMEN_B, p, *HOST_PT)
        k = 0.42 * ease_out((t - b[10] - 0.25) / 1.0) * (0.9 + 0.1 * math.sin(t * 4.0))
        fr = add_light(fr, G["rays"], hx, hy, k)
        return G["particles"].draw(fr, t, 0.9)
    AMEN_A, AMEN_B = (0.5, 0.5, 1.0), (0.57, 0.38, 1.42)
    HOST_PT = (432 / 721, 590 / 1280)  # copón con las hostias, junto a la boca de la niña
    sc.append(Scene("amen", b[10], b[11], photo_scene(
        "comunion", AMEN_A, AMEN_B,
        texts=[Text(T["amen"], 470, b[10] + 0.45, b[11] - 0.25, mode="wipe", dur=1.1)],
        scrims=[(470, 460, 0.5)], extra=spot)))

    # 11 · Alegría salesiana: dúo de fotos + Domingo Savio
    def fn_duo(s, t, p):
        fr = G["bg_duo"].copy()
        fr = watermark(fr, p)
        fr = G["particles"].draw(fr, t, 0.6)
        for i, (key, x0) in enumerate((("card_nino", 300), ("card_nina", 780))):
            cs = G[key]
            pp = ease_out((t - b[11] - 0.12 * i + 0.1) / 0.55)
            drift = 10 * math.sin((t - b[11]) * 0.9 + i)
            fr = paste(fr, cs, x0 - cs.shape[1] / 2, 260 + 60 * (1 - pp) + drift, min(1, pp * 1.4))
        for tx in (Text(T["savio"], 1300, b[11] + 0.55, b[12] - 0.25),
                   Text(T["savio_ref"], 1450, b[11] + 0.95, b[12] - 0.25)):
            fr = tx.draw(fr, t)
        return fr
    sc.append(Scene("duo", b[11], b[12], fn_duo))

    # 12 · Foto grupal sobre el acorde final
    def fn_grupo(s, t, p):
        fr = G["bg_grupo"].copy()
        fr = watermark(fr, p)
        fr = G["particles"].draw(fr, t, 1.0)
        cs = G["card_grupo"]
        pp = ease_out((t - final_t + 0.2) / 0.8)
        sp = cs  # tarjeta fija; el movimiento lo da la deriva vertical
        fr = paste(fr, sp, W / 2 - sp.shape[1] / 2, 930 - sp.shape[0] / 2 + 30 * (1 - pp) - 14 * p, min(1, pp * 1.3))
        for tx in (Text(G["chalice_s"], 372, final_t + 0.2, END_CARD - 0.3),
                   Text(T["pc_script"], 505, final_t + 0.3, END_CARD - 0.3),
                   Text(T["pc_year"], 618, final_t + 0.6, END_CARD - 0.3),
                   Text(T["gracias"], 1270, final_t + 1.0, END_CARD - 0.3)):
            fr = tx.draw(fr, t)
        return fr
    sc.append(Scene("grupo", final_t, END_CARD, fn_grupo))

    # 13 · Cierre institucional
    def fn_end(s, t, p):
        fr = G["end_bg"].copy()
        fr = G["particles"].draw(fr, t, 0.9)
        t0 = END_CARD
        LC = (W / 2, 610)
        fr = draw_stars(fr, t, t0 + 0.55, LC[0], LC[1], 262, G["star_big"], rot_speed=0.05)
        # logo: aparece con leve escala y un brillo que lo recorre
        q = ease_out((t - t0 - 0.05) / 0.9)
        if q > 0:
            lg = G["logo_end"]
            sc_ = 0.9 + 0.1 * q
            sp = lg
            if sc_ < 0.999:
                im = Image.fromarray((lg * 255).astype(np.uint8), "RGBA")
                im = im.resize((int(im.width * sc_), int(im.height * sc_)), Image.BICUBIC)
                sp = rgba_f(im)
            ts = (t - t0 - 1.0) / 0.9
            if 0 < ts < 1:
                sp = sp.copy()
                hh, ww = sp.shape[:2]
                yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
                band = np.exp(-(((xx + yy * 0.6) - lerp(-200, ww + hh * 0.6 + 200, ts)) / 60) ** 2)
                sp[..., :3] = np.clip(sp[..., :3] + band[..., None] * 0.7, 0, 1)
            fr = paste(fr, sp, LC[0] - sp.shape[1] / 2, LC[1] - sp.shape[0] / 2, q)
        for tx in (Text(T["end_odb"], 955, t0 + 0.6, 99),
                   Text(T["end_stgo"], 1010, t0 + 0.8, 99),
                   Text(T["end_ruega"], 1185, t0 + 1.1, 99, mode="wipe", dur=1.1),
                   Text(G["host"], 1385, t0 + 1.7, 99, cx=W / 2 - T["end_tag"].shape[1] / 2 + 10),
                   Text(T["end_tag"], 1385, t0 + 1.7, 99),
                   Text(G["host"], 1385, t0 + 1.7, 99, cx=W / 2 + T["end_tag"].shape[1] / 2 - 10)):
            fr = tx.draw(fr, t)
        return fr
    sc.append(Scene("cierre", END_CARD, total, fn_end))

    # Transiciones: (tiempo, tipo, duración)
    tr = {
        b[1]: ("zoom", 0.42), b[2]: ("leak", 0.8), b[3]: ("dissolve", 0.25), b[4]: ("leak", 0.7),
        b[5]: ("zoom", 0.4), half(5): ("whip", 0.34), b[6]: ("whipv", 0.34), half(6): ("whip", 0.34),
        b[7]: ("leak", 0.6), b[8]: ("zoom", 0.4), b[9]: ("dissolve", 0.6), b[10]: ("flash", 0.55),
        b[11]: ("leak", 0.6), final_t: ("flashgold", 0.7), END_CARD: ("dissolve", 1.0),
    }
    return sc, tr, END_CARD


# ---------------------------------------------------------------- transiciones
def zoom_img(fr, z, blur=0):
    if abs(z - 1) < 1e-3 and blur < 0.5:
        return fr
    im = Image.fromarray((np.clip(fr, 0, 1) * 255).astype(np.uint8))
    im = kenburns(im, 0.5, 0.5, z)
    a = to_f(im)
    if blur > 0.5:
        # desenfoque radial aproximado: promedio de copias escaladas
        acc = a.copy()
        for k in (1, 2, 3):
            acc += to_f(kenburns(im, 0.5, 0.5, 1 + 0.018 * blur * k / 3 * 2))
        a = acc / 4
    return a


def shift_blur(fr, dx, dy, mblur):
    out = np.roll(fr, (int(dy), int(dx)), axis=(0, 1))
    if mblur > 2:
        acc = out.copy()
        n = 4
        for k in range(1, n):
            st = int(mblur * k / n)
            acc += np.roll(out, (st if dy else 0, st if dx else 0), axis=(0, 1))
        out = acc / n
    return out


def blend(kind, A, B, p):
    e = ease(p)
    if kind == "dissolve":
        return A * (1 - e) + B * e
    if kind == "leak":
        base = A * (1 - e) + B * e
        return screen(base, leak_at(p, 0.55 * math.sin(math.pi * p)))
    if kind == "zoom":
        if p < 0.5:
            q = p / 0.5
            return zoom_img(A, 1 + 0.35 * q ** 2, blur=8 * q)
        q = (p - 0.5) / 0.5
        out = zoom_img(B, 1.35 - 0.35 * ease_out(q), blur=8 * (1 - q))
        if q < 0.25:
            out = out * (q / 0.25) + zoom_img(A, 1.35, 8) * (1 - q / 0.25)
        return out
    if kind in ("whip", "whipv"):
        d = W if kind == "whip" else H
        off = e * d
        mb = 90 * math.sin(math.pi * p)
        if kind == "whip":
            a = shift_blur(A, -off, 0, mb)
            bb = shift_blur(B, d - off, 0, mb)
            mask = (np.arange(W) < (W - off))[None, :, None]
        else:
            a = shift_blur(A, 0, -off, mb)
            bb = shift_blur(B, 0, d - off, mb)
            mask = (np.arange(H) < (H - off))[:, None, None]
        return np.where(mask, a, bb)
    if kind in ("flash", "flashgold"):
        col = np.array([1.0, 1.0, 1.0] if kind == "flash" else [1.0, 0.9, 0.7], np.float32)
        k = math.sin(math.pi * p) ** 0.8
        base = A if p < 0.5 else B
        return base * (1 - k) + col * k
    return A if p < 0.5 else B


# ---------------------------------------------------------------- render
def compose(t):
    scenes, trans = G["scenes"], G["trans"]
    cur = next((s for s in scenes if s.start <= t < s.end), scenes[-1])
    fr = None
    for tb, (kind, d) in trans.items():
        if tb - d / 2 <= t < tb + d / 2:
            A = next(s for s in scenes if abs(s.end - tb) < 1e-6)
            B = next(s for s in scenes if abs(s.start - tb) < 1e-6)
            p = (t - (tb - d / 2)) / d
            fr = blend(kind, A.render(t), B.render(t), p)
            break
    if fr is None:
        fr = cur.render(t)
    fr = np.ascontiguousarray(fr, dtype=np.float32)

    # capas globales
    fr = fr * G["vignette"]
    end_card = G["end_card"]
    amt = 0.35 if t < end_card else 0.0
    fr = G["particles"].draw(fr, t + 100, amt)
    ov_op = 1.0 - ease((t - (end_card - 0.5)) / 0.8)
    ov_op = min(ov_op, ease_out(t / 0.4) if t < 0.4 else 1.0)
    if ov_op > 0:
        ov = G["overlay"]
        a = ov[..., 3:4] * ov_op
        fr = fr * (1 - a) + ov[..., :3] * a
    # marco del cierre (siempre visible allí)
    if t >= end_card - 0.5:
        k = ease((t - (end_card - 0.5)) / 0.8)
        ov = G["overlay_end"]
        a = ov[..., 3:4] * k
        fr = fr * (1 - a) + ov[..., :3] * a
    fr = fr + G["grain"][int(t * FPS) % len(G["grain"])]
    # fundido final corto (el Reel se repite en bucle)
    total = G["total"]
    if t > total - 0.6:
        fr = fr * (1 - ease((t - (total - 0.6)) / 0.6))
    return (np.clip(fr, 0, 1) * 255).astype(np.uint8)


def worker_init():
    pass


def render_index(i):
    return compose(i / FPS).tobytes()


def make_overlay_end():
    S = 2
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = 38 * S
    d.rounded_rectangle((m, m, W * S - m, H * S - m), radius=30 * S, outline=GOLD + (215,), width=2 * S)
    m2 = 48 * S
    d.rounded_rectangle((m2, m2, W * S - m2, H * S - m2), radius=22 * S, outline=GOLD + (90,), width=1 * S)
    return rgba_f(im.resize((W, H), Image.LANCZOS))


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--media", required=True)
    ap.add_argument("--fonts", required=True)
    ap.add_argument("--audio")
    ap.add_argument("--logo", required=True)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--noaudio-out")
    ap.add_argument("--preview", help="tiempos separados por coma: exporta PNG en vez de video")
    ap.add_argument("--preview-dir", default=".")
    ap.add_argument("--workers", type=int, default=4)
    ARGS = ap.parse_args()

    tl = json.load(open(ARGS.timeline))
    bars, final_t = tl["bars"], tl["final"]
    total = round(final_t + 8.0, 2)
    G["total"] = total
    print("cargando recursos…", flush=True)
    load_resources()
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    G["grid"] = (yy, xx)
    G["overlay_end"] = make_overlay_end()  # cierre: solo el marco, sin sello
    G["scenes"], G["trans"], G["end_card"] = build_scenes(bars, final_t, total)
    for s in G["scenes"]:
        print(f"  {s.name:10s} {s.start:6.2f} → {s.end:6.2f}")

    if ARGS.preview:
        for ts in ARGS.preview.split(","):
            t = float(ts)
            Image.fromarray(compose(t)).save(os.path.join(ARGS.preview_dir, f"preview_{t:05.2f}.jpg"), quality=90)
        return

    n = int(total * FPS)
    tmp_video = ARGS.out + ".video.mp4"
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-maxrate", "14M", "-bufsize", "28M", "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-level", "4.1", "-movflags", "+faststart", tmp_video], stdin=subprocess.PIPE)
    with Pool(ARGS.workers, initializer=worker_init) as pool:
        for k, buf in enumerate(pool.imap(render_index, range(n), chunksize=4)):
            enc.stdin.write(buf)
            if k % 60 == 0:
                print(f"  frame {k}/{n}", flush=True)
    enc.stdin.close()
    enc.wait()

    if not ARGS.audio:  # video mudo: el audio se agrega en Instagram
        os.replace(tmp_video, ARGS.out)
        print("listo:", ARGS.out)
        return
    # Audio: loudness para Instagram (-14 LUFS, pico -1.5 dBTP)
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", tmp_video, "-i", ARGS.audio,
        "-filter_complex", f"[1:a]atrim=0:{total},loudnorm=I=-14:TP=-1.5:LRA=7,aresample=48000[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", ARGS.out], check=True)
    if ARGS.noaudio_out:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp_video, "-c", "copy", "-an",
                        "-movflags", "+faststart", ARGS.noaudio_out], check=True)
    os.remove(tmp_video)
    print("listo:", ARGS.out)


if __name__ == "__main__":
    main()
