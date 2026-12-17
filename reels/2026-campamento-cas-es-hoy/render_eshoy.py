"""Reel "¡Es hoy!" — Campamento de las CAS 2026 (17 al 20 de diciembre).

Formato del meme "Es hoy, es hoy": arranque explosivo de ~2,5 s y luego el anuncio
con tipografía animada. Abajo, una descripción fija dentro del video.

Uso:
  python3 render_eshoy.py --fonts DIR_FUENTES --logo logo.png --out reel.mp4
  # con el clip del meme al inicio (reemplaza la apertura tipográfica y conserva su audio):
  python3 render_eshoy.py ... --clip es_hoy.mp4 --clip-start 0.0 --clip-end 2.3
  # cuadros sueltos:
  python3 render_eshoy.py ... --preview 1.3,3.2,5.6 --preview-dir salida/
"""
import argparse
import math
import os
import subprocess
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
NAVY = (0, 17, 57)
NAVY_2 = (8, 34, 92)
NAVY_3 = (16, 52, 124)
YELLOW = (252, 228, 0)
RED = (227, 51, 53)
WHITE = (255, 255, 255)

ANTON = "Anton-Regular.ttf"
MONT = "Montserrat[wght].ttf"

ARGS = None
G = {}


# ------------------------------------------------------------------ utilidades
def clamp01(x):
    return max(0.0, min(1.0, x))


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def ease(x):
    x = clamp01(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out_back(x, s=1.9):
    x = clamp01(x)
    return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2


def font(name, size, weight=None):
    f = ImageFont.truetype(os.path.join(ARGS.fonts, name), size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def text_sprite(txt, f, fill, stroke=0, stroke_fill=NAVY, shadow=None, shadow_off=(0, 0), tracking=0, pad=40):
    """Texto tipo 'sticker': relleno, contorno y sombra dura desplazada."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    if tracking:
        w = int(sum(tmp.textlength(c, font=f) for c in txt) + tracking * (len(txt) - 1))
    else:
        w = int(tmp.textlength(txt, font=f))
    asc, desc = f.getmetrics()
    h = asc + desc
    sx, sy = shadow_off
    im = Image.new("RGBA", (w + 2 * pad + abs(sx) + 2 * stroke, h + 2 * pad + abs(sy) + 2 * stroke), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def put(x0, y0, col, stroke_col):
        x = x0
        if tracking:
            for c in txt:
                d.text((x, y0), c, font=f, fill=col, stroke_width=stroke, stroke_fill=stroke_col)
                x += tmp.textlength(c, font=f) + tracking
        else:
            d.text((x0, y0), txt, font=f, fill=col, stroke_width=stroke, stroke_fill=stroke_col)

    ox, oy = pad + stroke + max(0, -sx), pad + stroke + max(0, -sy)
    if shadow is not None:
        put(ox + sx, oy + sy, shadow, shadow)
    put(ox, oy, fill, stroke_fill)
    return im.crop(im.getbbox())


def wrap(draw, txt, f, maxw):
    words, lines, cur = txt.split(), [], ""
    for w_ in words:
        test = (cur + " " + w_).strip()
        if draw.textlength(test, font=f) <= maxw:
            cur = test
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


def scale_rot_alpha(sp, scale=1.0, rot=0.0, alpha=1.0):
    im = sp
    if abs(scale - 1) > 1e-3:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
    if abs(rot) > 0.05:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    if alpha < 0.999:
        a = im.getchannel("A").point(lambda v: int(v * alpha))
        im = im.copy()
        im.putalpha(a)
    return im


def place(canvas, sp, cx, cy, scale=1.0, rot=0.0, alpha=1.0):
    if alpha <= 0.01 or scale <= 0.01:
        return
    im = scale_rot_alpha(sp, scale, rot, alpha)
    canvas.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


# ------------------------------------------------------------------ logo
def load_logo(path):
    im = Image.open(path).convert("RGB")
    im = im.resize((im.width * 4, im.height * 4), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255
    bg = np.array(NAVY, np.float32) / 255
    a0 = np.clip(a[..., 0:1] / 0.93, 0, 1)
    col = np.clip((a - (1 - a0) * bg) / np.maximum(a0, 1e-3), 0, 1)
    al = np.clip((a0 - 0.22) / 0.45, 0, 1)
    al = al * al * (3 - 2 * al)
    out = Image.fromarray((np.concatenate([col, al], axis=2) * 255).astype(np.uint8), "RGBA")
    k = out.width / 447
    return out.crop(tuple(int(v * k) for v in (118, 66, 326, 380)))


def make_bug(logo, d=136):
    S = 4
    size = d + 60
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    c, r = size * S / 2, d * S / 2
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((c - r, c - r + 10 * S, c + r, c + r + 10 * S), fill=(0, 0, 0, 150))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(10 * S)))
    dr = ImageDraw.Draw(im)
    dr.ellipse((c - r, c - r, c + r, c + r), fill=NAVY + (245,))
    dr.ellipse((c - r, c - r, c + r, c + r), outline=YELLOW + (255,), width=3 * S)
    lh = int(d * 0.66 * S)
    lg = logo.resize((int(logo.width * lh / logo.height), lh), Image.LANCZOS)
    im.alpha_composite(lg, (int(c - lg.width / 2), int(c - lg.height / 2 + 2 * S)))
    return im.resize((size, size), Image.LANCZOS)


# ------------------------------------------------------------------ íconos de campamento
def tent_icon(h=260, fire_phase=0.0, with_fire=True):
    """Carpa amarilla + fogata (llama roja/amarilla). fire_phase varía la llama."""
    S = 4
    w = int(h * (1.55 if with_fire else 1.0))
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda pts: [(x * S * h / 260, y * S * h / 260) for x, y in pts]
    # carpa
    d.polygon(P([(20, 232), (130, 40), (240, 232)]), fill=YELLOW + (255,))
    d.polygon(P([(130, 40), (240, 232), (196, 232)]), fill=(214, 190, 0, 255))
    d.polygon(P([(96, 232), (130, 150), (164, 232)]), fill=NAVY + (255,))
    d.line(P([(130, 40), (130, 18)]), fill=YELLOW + (255,), width=int(6 * S * h / 260))
    d.polygon(P([(130, 18), (162, 28), (130, 38)]), fill=RED + (255,))
    d.rounded_rectangle(P([(0, 230), (260 if not with_fire else 400, 240)]), radius=4 * S, fill=YELLOW + (255,))
    if with_fire:
        fx = 330
        d.rounded_rectangle(P([(290, 214), (372, 228)]), radius=6 * S, fill=(150, 70, 40, 255))
        d.rounded_rectangle(P([(296, 222), (366, 234)]), radius=6 * S, fill=(120, 55, 30, 255))
        k = 1 + 0.12 * math.sin(fire_phase * 2 * math.pi)
        sway = 6 * math.sin(fire_phase * 2 * math.pi * 1.7)
        outer = [(fx - 34, 214), (fx - 30, 170), (fx - 12, 186), (fx - 6, 120 / k + 40 * (1 - 1 / k) + sway),
                 (fx + 12, 170), (fx + 26, 150 + sway), (fx + 34, 214)]
        d.polygon(P(outer), fill=RED + (255,))
        inner = [(fx - 18, 214), (fx - 10, 178), (fx + 2, 150 + sway * 0.6), (fx + 14, 182), (fx + 18, 214)]
        d.polygon(P(inner), fill=YELLOW + (255,))
    return im.resize((w, h), Image.LANCZOS)


def mini_tent(h=64, color=YELLOW):
    S = 4
    w = int(h * 1.15)
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(0, h * S), (w * S / 2, 0), (w * S, h * S)], fill=color + (255,))
    d.polygon([(w * S * 0.36, h * S), (w * S / 2, h * S * 0.5), (w * S * 0.64, h * S)], fill=NAVY + (255,))
    return im.resize((w, h), Image.LANCZOS)


def make_landscape():
    """Cerros y pinos en siluetas azules, detrás del panel inferior."""
    S = 2
    im = Image.new("RGBA", (W * S, 900 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(1841)

    def ridge(y0, amp, col, n=9):
        xs = np.linspace(-100, W + 100, n)
        ys = y0 + rng.uniform(-amp, amp, n)
        pts = [(x * S, y * S) for x, y in zip(xs, ys)] + [(W * S + 200, 900 * S), (-200, 900 * S)]
        d.polygon(pts, fill=col + (255,))

    ridge(170, 70, NAVY_3)
    ridge(250, 50, NAVY_2)
    for _ in range(26):  # pinos
        x = rng.uniform(-20, W + 20)
        hh = rng.uniform(90, 170)
        base = rng.uniform(300, 360)
        for k in range(3):
            ww = hh * (0.42 - k * 0.1)
            top = base - hh + k * hh * 0.22
            d.polygon([((x - ww) * S, (top + hh * 0.5) * S), (x * S, top * S), ((x + ww) * S, (top + hh * 0.5) * S)],
                      fill=(3, 22, 66, 255))
        d.rectangle(((x - 5) * S, (base - 12) * S, (x + 5) * S, (base + 6) * S), fill=(3, 22, 66, 255))
    d.rectangle((0, 350 * S, W * S, 900 * S), fill=(3, 22, 66, 255))
    return im.resize((W, 900), Image.LANCZOS)


def make_panel():
    """Descripción fija abajo, dentro de la zona que no tapa la interfaz de Instagram."""
    pw, padx, pady = 880, 40, 30
    f_head = font(MONT, 29, 800)
    f_body = font(MONT, 33, 500)
    f_date = font(MONT, 33, 700)
    tmp = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    head = "COMIENZA HOY EL CAMPAMENTO DE LAS CAS"
    body = wrap(tmp, "Una instancia de encuentro con 16 centros de las Comunidades Apostólicas "
                     "Salesianas de todo el país.", f_body, pw - 2 * padx - 14)
    date = "Del jueves 17 al domingo 20 de diciembre."
    lh_head, lh_body = 42, 45
    ph = pady * 2 + lh_head + 12 + lh_body * len(body) + 10 + lh_body
    S = 2
    im = Image.new("RGBA", ((pw + 40) * S, (ph + 50) * S), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((20 * S, 30 * S, (pw + 20) * S, (ph + 30) * S), radius=26 * S, fill=(0, 0, 0, 140))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(14 * S)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((20 * S, 20 * S, (pw + 20) * S, (ph + 20) * S), radius=26 * S, fill=NAVY + (232,),
                        outline=YELLOW + (255,), width=2 * S)
    d.rounded_rectangle((20 * S, 20 * S, 34 * S, (ph + 20) * S), radius=7 * S, fill=YELLOW + (255,))
    im = im.resize((pw + 40, ph + 50), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    x, y = 20 + padx + 6, 20 + pady
    d.text((x, y), head, font=f_head, fill=YELLOW)
    y += lh_head + 12
    for ln in body:
        d.text((x, y), ln, font=f_body, fill=WHITE)
        y += lh_body
    y += 10
    d.text((x, y), date, font=f_date, fill=WHITE)
    return im


# ------------------------------------------------------------------ confeti
class Confetti:
    def __init__(self, bursts, n=90, seed=17):
        rng = np.random.default_rng(seed)
        self.p = []
        cols = [YELLOW, RED, WHITE, YELLOW, (120, 170, 255)]
        for (tb, cx, cy) in bursts:
            for _ in range(n):
                ang = rng.uniform(-math.pi, 0)
                sp = rng.uniform(500, 1500)
                self.p.append(dict(t0=tb, x=cx, y=cy, vx=math.cos(ang) * sp * 0.8, vy=math.sin(ang) * sp,
                                   w=rng.uniform(10, 22), h=rng.uniform(6, 12), rot=rng.uniform(0, 6.28),
                                   vr=rng.uniform(-9, 9), col=cols[rng.integers(len(cols))], life=rng.uniform(2.0, 3.2)))

    def draw(self, canvas, t):
        d = ImageDraw.Draw(canvas)
        for q in self.p:
            dt = t - q["t0"]
            if dt < 0 or dt > q["life"]:
                continue
            drag = math.exp(-1.6 * dt)
            x = q["x"] + q["vx"] * (1 - drag) / 1.6 + 25 * math.sin(dt * 5 + q["rot"])
            y = q["y"] + q["vy"] * (1 - drag) / 1.6 + 520 * dt * dt * 0.5
            if y > H + 40:
                continue
            r = q["rot"] + q["vr"] * dt
            fl = abs(math.cos(dt * 7 + q["rot"]))  # efecto de giro 3D
            hw, hh = q["w"] / 2, max(1.5, q["h"] / 2 * fl)
            c, s = math.cos(r), math.sin(r)
            pts = [(x + c * dx - s * dy, y + s * dx + c * dy) for dx, dy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
            d.polygon(pts, fill=q["col"])


# ------------------------------------------------------------------ elementos animados
class El:
    """Elemento con entrada (pop/slam/drop/rise) y salida rápida (crece y se desvanece)."""

    def __init__(self, sp, cx, cy, t_in, t_out, anim="pop", rot=0.0, dur=None):
        self.sp, self.cx, self.cy, self.t_in, self.t_out, self.anim, self.rot = sp, cx, cy, t_in, t_out, anim, rot
        self.dur = dur or {"pop": 0.34, "slam": 0.2, "drop": 0.38, "rise": 0.45}[anim]

    def draw(self, canvas, t, off=(0, 0)):
        if t < self.t_in or t > self.t_out + 0.2:
            return
        p = (t - self.t_in) / self.dur
        sc, a, dy = 1.0, 1.0, 0.0
        if self.anim == "pop":
            sc, a = 0.25 + 0.75 * ease_out_back(p), clamp01(p * 4)
        elif self.anim == "slam":
            sc, a = 1 + 1.4 * (1 - ease_out(p)), clamp01(p * 3)
        elif self.anim == "drop":
            dy, a = -420 * (1 - ease_out_back(p, 1.4)), clamp01(p * 3)
        elif self.anim == "rise":
            dy, a = 50 * (1 - ease_out(p)), clamp01(p * 1.6)
        if t > self.t_out:
            k = (t - self.t_out) / 0.18
            sc *= 1 + 0.25 * k
            a *= 1 - clamp01(k)
        place(canvas, self.sp, self.cx + off[0], self.cy + dy + off[1], sc, self.rot, a)


# ------------------------------------------------------------------ recursos y escenas
def build(T0):
    """T0 = duración de la apertura (tipográfica o clip del meme)."""
    f_es = font(ANTON, 300)
    G["eshoy1"] = text_sprite("¡ES HOY!", f_es, YELLOW, stroke=12, stroke_fill=NAVY, shadow=RED, shadow_off=(16, 16))
    G["eshoy2"] = text_sprite("¡ES HOY!", font(ANTON, 330), WHITE, stroke=12, stroke_fill=NAVY, shadow=RED, shadow_off=(16, 16))
    G["comienza"] = text_sprite("COMIENZA", font(ANTON, 170), WHITE, stroke=8, stroke_fill=NAVY, shadow=NAVY_3, shadow_off=(10, 10))
    G["hoy"] = text_sprite("HOY", font(ANTON, 440), YELLOW, stroke=14, stroke_fill=NAVY, shadow=RED, shadow_off=(20, 20))
    G["campamento"] = text_sprite("CAMPAMENTO", font(ANTON, 176), WHITE, stroke=8, stroke_fill=NAVY, shadow=NAVY_3, shadow_off=(10, 10))
    G["delascas"] = text_sprite("DE LAS CAS", font(ANTON, 214), YELLOW, stroke=10, stroke_fill=NAVY, shadow=RED, shadow_off=(14, 14))
    G["dic"] = text_sprite("DICIEMBRE 2026", font(MONT, 46, 800), WHITE, tracking=10)
    G["centros"] = text_sprite("CENTROS", font(ANTON, 150), WHITE, stroke=8, stroke_fill=NAVY, shadow=NAVY_3, shadow_off=(10, 10))
    G["pais"] = text_sprite("DE TODO EL PAÍS", font(MONT, 44, 800), YELLOW, tracking=8)
    G["final"] = text_sprite("¡QUE COMIENCE EL CAMPAMENTO!", font(MONT, 46, 800), WHITE, tracking=3)
    G["nums"] = {n: text_sprite(str(n), font(ANTON, 380), YELLOW, stroke=14, stroke_fill=NAVY, shadow=RED, shadow_off=(18, 18))
                 for n in range(1, 17)}
    days = [("JUE", "17"), ("VIE", "18"), ("SÁB", "19"), ("DOM", "20")]
    G["day_num"] = [text_sprite(n, font(ANTON, 110), WHITE, stroke=6, stroke_fill=NAVY) for _, n in days]
    G["day_wd"] = [text_sprite(w_, font(MONT, 32, 800), YELLOW, tracking=4) for w_, _ in days]

    def pill(txt, bg, fg):
        f = font(MONT, 30, 800)
        t_ = text_sprite(txt, f, fg, tracking=4, pad=0)
        im = Image.new("RGBA", (t_.width + 56, t_.height + 30), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=im.height // 2, fill=bg + (255,))
        im.alpha_composite(t_, (28, 15))
        return im
    G["pill_ini"] = pill("COMIENZA", YELLOW, NAVY)
    G["pill_fin"] = pill("FINALIZA", RED, WHITE)
    G["tent_frames"] = [tent_icon(250, ph / 8) for ph in range(8)]
    G["mini_tent"] = mini_tent(70)
    logo = load_logo(ARGS.logo)
    G["logo_big"] = logo.resize((int(logo.width * 260 / logo.height), 260), Image.LANCZOS)
    G["bug"] = make_bug(logo)
    G["panel"] = make_panel()
    G["land"] = make_landscape()
    y = np.linspace(0, 1, H)[:, None, None]
    top, bot = np.array(NAVY_2, np.float32), np.array(NAVY, np.float32)
    G["bg"] = Image.fromarray((top * (1 - y) + bot * y).repeat(W, axis=1).astype(np.uint8), "RGB")

    # Línea de tiempo (segundos desde el inicio del video)
    t = lambda x: T0 + x
    G["slams"] = ([0.12, 1.22] if not ARGS.clip else []) + [t(0.35), t(2.55), t(5.0), t(7.6), t(10.0)]
    G["confetti"] = Confetti(([(0.12, W / 2, 760), (1.22, W / 2, 760)] if not ARGS.clip else [])
                             + [(t(0.35), W / 2, 820), (t(10.0), W / 2, 760)])
    els = []
    if not ARGS.clip:  # apertura tipográfica (si no llega el clip del meme)
        els += [El(G["eshoy1"], W / 2, 700, 0.10, 1.12, "slam", rot=-5),
                El(G["eshoy2"], W / 2, 720, 1.20, T0 - 0.12, "slam", rot=4)]
    # 1 · COMIENZA HOY
    els += [El(G["comienza"], W / 2, 470, t(0.02), t(2.3), "drop"),
            El(G["hoy"], W / 2, 790, t(0.35), t(2.3), "slam", rot=-3)]
    # 2 · CAMPAMENTO DE LAS CAS
    els += [El(G["campamento"], W / 2, 740, t(2.55), t(4.85), "slam"),
            El(G["delascas"], W / 2, 935, t(2.8), t(4.85), "pop", rot=-2)]
    # 3 · Fechas: comienza / finaliza
    els += [El(G["dic"], W / 2, 455, t(5.0), t(7.35), "rise")]
    # 4 · 16 centros
    els += [El(G["centros"], W / 2, 800, t(7.75), t(9.8), "pop"),
            El(G["pais"], W / 2, 1110, t(8.6), t(9.8), "rise")]
    # 5 · Cierre
    els += [El(G["eshoy1"], W / 2, 760, t(10.0), 99, "slam", rot=-4),
            El(G["final"], W / 2, 975, t(10.4), 99, "rise")]
    G["els"] = els
    G["T0"] = T0
    G["total"] = T0 + 12.4


def shake(t):
    dx = dy = 0.0
    for ts in G["slams"]:
        dt = t - ts - 0.12
        if 0 <= dt < 0.35:
            a = 22 * math.exp(-dt / 0.08)
            dx += a * math.sin(dt * 95)
            dy += a * math.cos(dt * 77)
    return dx, dy


def flash(t):
    k = 0.0
    for ts in G["slams"]:
        dt = t - ts - 0.12
        if 0 <= dt < 0.3:
            k = max(k, 0.45 * math.exp(-dt / 0.06))
    return k


def draw_rays(canvas, t, amount=1.0):
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    cx, cy, R = W / 2, 760, 2200
    n = 18
    rot = t * 0.18
    for i in range(n):
        a0 = rot + i * 2 * math.pi / n
        a1 = a0 + math.pi / n * 0.9
        d.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)), (cx + R * math.cos(a1), cy + R * math.sin(a1))],
                  fill=int(34 * amount))
    canvas.paste(Image.new("RGB", (W, H), NAVY_3), (0, 0), m)


def draw_clip_frame(canvas, t):
    frames = G["clip_frames"]
    i = min(int(t * FPS), len(frames) - 1)
    canvas.paste(frames[i], (0, 0))


def compose(t):
    T0 = G["T0"]
    canvas = G["bg"].copy()
    in_clip = ARGS.clip and t < T0
    if in_clip:
        draw_clip_frame(canvas, t)
    else:
        draw_rays(canvas, t, 1.0 + 0.6 * flash(t))
        land_y = 1290 + 40 * (1 - ease_out((t - T0 + 0.2) / 0.8)) if ARGS.clip else 1290
        canvas.paste(G["land"], (0, int(land_y)), G["land"])
    off = shake(t)
    for e in G["els"]:
        e.draw(canvas, t, off)

    # ícono de carpa con fogata (escena 2)
    if T0 + 2.5 <= t < T0 + 5.05:
        tf = G["tent_frames"][int(t * 12) % len(G["tent_frames"])]
        e = El(tf, W / 2, 470, T0 + 2.5, T0 + 4.85, "pop")
        e.draw(canvas, t, off)

    # línea de tiempo 17 → 20 (escena 3)
    if T0 + 5.0 <= t < T0 + 7.6:
        xs = [195, 405, 615, 825]
        yl = 800
        out = clamp01((t - (T0 + 7.35)) / 0.2)
        d = ImageDraw.Draw(canvas)
        fill_p = ease((t - (T0 + 5.35)) / 1.3)
        a = 1 - out
        if a > 0:
            d.rounded_rectangle((xs[0], yl - 7, xs[-1], yl + 7), radius=7, fill=NAVY_3)
            xf = xs[0] + (xs[-1] - xs[0]) * fill_p
            d.rounded_rectangle((xs[0], yl - 7, max(xs[0] + 14, xf), yl + 7), radius=7, fill=YELLOW)
            for i, x in enumerate(xs):
                reached = fill_p >= i / 3 - 1e-3
                ti = T0 + 5.35 + 1.3 * (i / 3)
                pk = ease_out_back((t - ti) / 0.3) if reached else 0.0
                r = 30 * (0.6 + 0.4 * pk) if reached else 18
                col = (YELLOW if i < 3 else RED) if reached else NAVY_3
                d.ellipse((x - r, yl - r, x + r, yl + r), fill=col, outline=WHITE if reached else None, width=5)
                place(canvas, G["day_wd"][i], x + off[0], yl + 80 + off[1], 1.0, 0, a * clamp01((t - T0 - 5.1 - 0.1 * i) / 0.3))
                place(canvas, G["day_num"][i], x + off[0], yl + 165 + off[1], 0.6 + 0.4 * pk if reached else 0.85,
                      0, a * (1.0 if reached else 0.45) * clamp01((t - T0 - 5.1 - 0.1 * i) / 0.3))
            place(canvas, G["pill_ini"], xs[0] + 20 + off[0], yl - 110 + off[1], ease_out_back((t - T0 - 5.3) / 0.35), -4, a)
            place(canvas, G["pill_fin"], xs[-1] - 20 + off[0], yl - 110 + off[1], ease_out_back((t - T0 - 6.7) / 0.35), 4, a)

    # contador 1 → 16 + carpas (escena 4)
    if T0 + 7.6 <= t < T0 + 10.0:
        p = clamp01((t - (T0 + 7.65)) / 1.05)
        n = max(1, min(16, int(1 + p * 15.999)))
        out = clamp01((t - (T0 + 9.8)) / 0.18)
        bump = 1 + 0.25 * math.exp(-(t - (T0 + 8.7)) / 0.12) if p >= 1 else 1.0  # golpe al llegar a 16
        place(canvas, G["nums"][n], W / 2 + off[0], 520 + off[1], bump * (1 + 0.25 * out), 0, 1 - out)
        for i in range(16):
            ti = T0 + 7.65 + 1.05 * i / 15
            if t < ti:
                continue
            col, row = i % 8, i // 8
            x = 160 + col * 108
            y = 945 + row * 92
            pk = ease_out_back((t - ti) / 0.28)
            place(canvas, G["mini_tent"], x + off[0], y + off[1], pk * (1 + 0.25 * out), 0, 1 - out)

    # logo grande en el cierre
    if t >= T0 + 10.0:
        q = ease_out_back((t - T0 - 10.15) / 0.45)
        place(canvas, G["logo_big"], W / 2, 438, 0.3 + 0.7 * q, 0, clamp01((t - T0 - 10.15) / 0.2))

    G["confetti"].draw(canvas, t)

    # flash blanco en los golpes
    k = flash(t)
    if k > 0.01 and not in_clip:
        canvas = Image.blend(canvas, Image.new("RGB", (W, H), WHITE), k)

    # sello del colegio (esquina) y descripción fija abajo
    if t < T0 + 9.95:
        place(canvas, G["bug"], 946, 316, 1.0, 0, clamp01(t / 0.3))
    pa = ease_out((t - 0.3) / 0.5)
    pn = G["panel"]
    if pa > 0:
        place(canvas, pn, 520, 1335 + 40 * (1 - pa), 1.0, 0, pa)  # libre de los botones laterales de IG
    # fundido final corto
    total = G["total"]
    if t > total - 0.25:
        canvas = Image.blend(canvas, Image.new("RGB", (W, H), (0, 0, 0)), clamp01((t - (total - 0.25)) / 0.25))
    return canvas


def load_clip():
    """Recorta el tramo 'es hoy, es hoy' del clip y lo encuadra 9:16 (sin deformar)."""
    s, e = ARGS.clip_start, ARGS.clip_end
    vf = f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(s), "-to", str(e), "-i", ARGS.clip, "-vf", vf,
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    arr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    G["clip_frames"] = [Image.fromarray(a) for a in arr]
    return len(arr) / FPS


def render_index(i):
    return np.asarray(compose(i / FPS), dtype=np.uint8).tobytes()


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", required=True)
    ap.add_argument("--logo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--clip")
    ap.add_argument("--clip-start", type=float, default=0.0)
    ap.add_argument("--clip-end", type=float, default=2.4)
    ap.add_argument("--preview")
    ap.add_argument("--preview-dir", default=".")
    ap.add_argument("--workers", type=int, default=4)
    ARGS = ap.parse_args()

    T0 = load_clip() if ARGS.clip else 2.5
    build(T0)
    total = G["total"]
    if ARGS.preview:
        for ts in ARGS.preview.split(","):
            compose(float(ts)).save(os.path.join(ARGS.preview_dir, f"eshoy_{float(ts):05.2f}.jpg"), quality=90)
        return
    n = int(total * FPS)
    tmp = ARGS.out + ".video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                            "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart", tmp],
                           stdin=subprocess.PIPE)
    with Pool(ARGS.workers) as pool:
        for buf in pool.imap(render_index, range(n), chunksize=4):
            enc.stdin.write(buf)
    enc.stdin.close()
    enc.wait()
    if ARGS.clip:  # conserva el audio "es hoy, es hoy" del clip; el resto en silencio
        s, e = ARGS.clip_start, ARGS.clip_end
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-ss", str(s), "-to", str(e), "-i", ARGS.clip,
                        "-filter_complex", f"[1:a]apad,atrim=0:{total},aresample=48000[a]", "-map", "0:v", "-map", "[a]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", ARGS.out], check=True)
        os.remove(tmp)
    else:
        os.replace(tmp, ARGS.out)
    print("listo:", ARGS.out, f"{total:.2f} s")


if __name__ == "__main__":
    main()
