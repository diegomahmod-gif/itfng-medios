# Generador de reels "astuce" ITFNG (texto animado + musica propia, sin voz, sin cara).
# Uso: python3 -I reel.py guion.json salida.mp4
# guion.json: {"music_seed":1,"bpm":104,"scenes":[{"type":..,"dur":s,...}, ...]}
# Tipos: hook {title, sub}, keys {keys:[..], caption}, window {title, lines:[..], highlight}, text {lines:[..]}, end {}
import json, math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "fonts")
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
W, H, FPS = 1080, 1920, 30
BG = (10, 11, 12); ANTH = (25, 26, 28); CARD = (32, 34, 37); GREEN = (42, 185, 126)
WHITE = (245, 246, 247); GREY = (117, 127, 149); LGREY = (170, 176, 188); RED = (229, 72, 77)
_fc = {}
def F(name, size):
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(os.path.join(FD, name + ".ttf"), size)
    return _fc[k]
TIT = "titillium-web-700-latin"; ARB = "archivo-600-latin"; ARR = "archivo-400-latin"

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def eo(x): x = clamp(x); return 1 - (1 - x) ** 3
def eback(x):
    x = clamp(x); c1 = 1.70158; c3 = c1 + 1; return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2

def wrap(d, text, font, maxw):
    out = []
    text = text.replace(" ?", "\u00a0?").replace(" !", "\u00a0!").replace("« ", "«\u00a0").replace(" »", "\u00a0»")
    for para in text.split("\n"):
        words = para.split(" "); cur = ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t.replace("*", ""), font=font) <= maxw: cur = t
            else:
                if cur: out.append(cur)
                cur = w
        out.append(cur)
    return out

def rich(d, x, y, line, font, base=WHITE, acc=GREEN, center=True, alpha=255, inv=False):
    # *palabra* = verde
    parts = line.split("*"); total = d.textlength(line.replace("*", ""), font=font)
    cx = x - total / 2 if center else x
    for i, p in enumerate(parts):
        col = acc if (i % 2) != inv else base
        d.text((cx, y), p, font=font, fill=col + (alpha,))
        cx += d.textlength(p, font=font)

def block(d, text, font, y, maxw=920, lh=1.18, alpha=255, base=WHITE):
    lines = wrap(d, text, font, maxw); sz = font.size
    inv = False
    for i, l in enumerate(lines):
        rich(d, W / 2, y + i * sz * lh, l, font, base=base, alpha=alpha, inv=inv)
        inv = inv != (l.count("*") % 2 == 1)
    return y + len(lines) * sz * lh

# ---------- fondo y marca (se dibujan una vez) ----------
def make_bg():
    im = Image.new("RGB", (W, H), BG)
    g = Image.new("L", (W // 4, H // 4), 0); gd = ImageDraw.Draw(g)
    gd.ellipse([W // 8 - 200, -60, W // 8 + 200, 260], fill=70)
    g = g.filter(ImageFilter.GaussianBlur(60)).resize((W, H))
    col = Image.new("RGB", (W, H), GREEN)
    im = Image.composite(col, im, g.point(lambda v: int(v * 0.35)))
    return im.convert("RGBA")

def logo_img(size):
    p = os.path.join(HERE, "icone.png")
    return Image.open(p).convert("RGBA").resize((size, size), Image.LANCZOS)

def corner(im):
    d = ImageDraw.Draw(im)
    lg = logo_img(64); im.alpha_composite(lg, (60, 1780))
    d.text((140, 1786), "IT Fixe & Go", font=F(TIT, 34), fill=WHITE)
    d.text((140, 1826), "Dépannage informatique", font=F(ARR, 22), fill=GREY)

# ---------- escenas ----------
def sc_hook(im, d, s, t):
    p = eback(t / 0.45)
    title = s["title"]; f = F(TIT, 104)
    lines = wrap(d, title, f, 940)
    y0 = 860 - len(lines) * 60 + (1 - p) * 80
    inv = False
    for i, l in enumerate(lines):
        rich(d, W / 2, y0 + i * 122, l, f, alpha=int(255 * clamp(t / 0.25)), inv=inv)
        inv = inv != (l.count("*") % 2 == 1)
    if s.get("sub"):
        a = int(255 * clamp((t - 0.5) / 0.4))
        block(d, s["sub"], F(ARB, 50), y0 + len(lines) * 122 + 50, alpha=a, base=LGREY)
    if s.get("tag"):
        tg = s["tag"]; tf = F(ARB, 34); tw = d.textlength(tg, font=tf)
        d.rounded_rectangle([W / 2 - tw / 2 - 28, 560, W / 2 + tw / 2 + 28, 622], 31, fill=GREEN)
        d.text((W / 2 - tw / 2, 570), tg, font=tf, fill=BG)

def key(d, x, y, label, pressed):
    f = F(ARB, 64); tw = d.textlength(label.replace("WIN", "MM").replace("LEFT", "M"), font=f); w = max(170, tw + 80); h = 170
    off = 12 if pressed else 0
    d.rounded_rectangle([x - w / 2, y + 16, x + w / 2, y + h + 16], 26, fill=(5, 6, 7))
    d.rounded_rectangle([x - w / 2, y + off, x + w / 2, y + h + off], 26, fill=GREEN if pressed else CARD,
                        outline=GREEN, width=4)
    col = BG if pressed else WHITE
    if label == "LEFT":
        cy = y + off + h / 2
        d.polygon([(x - 50, cy), (x - 10, cy - 34), (x - 10, cy + 34)], fill=col); d.rectangle([x - 12, cy - 11, x + 48, cy + 11], fill=col)
    elif label.startswith("WIN"):
        rest = label[3:]; rw = d.textlength(rest, font=f); lw = 56; gx = x - (lw + 18 + rw) / 2; gy = y + off + 57
        for (a, b) in ((0, 0), (1, 0), (0, 1), (1, 1)):
            d.rectangle([gx + a * 30, gy + b * 30, gx + a * 30 + 26, gy + b * 30 + 26], fill=col)
        d.text((gx + lw + 18, y + off + 46), rest, font=f, fill=col)
    else:
        d.text((x - tw / 2, y + off + 46), label, font=f, fill=col)
    return w

def sc_keys(im, d, s, t):
    keys = s["keys"]; f = F(ARB, 64)
    ws = [max(170, d.textlength(k.replace("WIN", "MM").replace("LEFT", "M"), font=f) + 80) for k in keys]
    gap = 90; total = sum(ws) + gap * (len(keys) - 1); x = W / 2 - total / 2
    for i, k in enumerate(keys):
        a = eback((t - 0.15 * i) / 0.35)
        pressed = t > 0.9 + 0.12 * i
        y = 860 + (1 - a) * 300
        key(d, x + ws[i] / 2, y, k, pressed)
        if i < len(keys) - 1:
            d.text((x + ws[i] + gap / 2 - 18, y + 50), "+", font=F(TIT, 80), fill=GREY)
        x += ws[i] + gap
    if s.get("caption"):
        block(d, s["caption"], F(TIT, 76), 1170, alpha=int(255 * clamp((t - 0.6) / 0.4)))
    if s.get("title"):
        block(d, s["title"], F(ARB, 50), 640, base=LGREY, alpha=int(255 * clamp(t / 0.3)))

def sc_window(im, d, s, t):
    a = eo(t / 0.4); y0 = 640 + (1 - a) * 120
    x0, x1 = 90, W - 90
    lines = s["lines"]; h = 150 + 108 * len(lines)
    d.rounded_rectangle([x0, y0, x1, y0 + h], 28, fill=(238, 240, 243))
    d.rounded_rectangle([x0, y0, x1, y0 + 84], 28, fill=(222, 225, 230)); d.rectangle([x0, y0 + 56, x1, y0 + 84], fill=(222, 225, 230))
    d.text((x0 + 40, y0 + 20), s.get("title", ""), font=F(ARB, 38), fill=(30, 32, 36))
    bx = x1 - 190; by = y0 + 42
    d.line([bx, by, bx + 26, by], fill=(70, 74, 80), width=3)
    d.rectangle([bx + 62, by - 13, bx + 88, by + 13], outline=(70, 74, 80), width=3)
    d.line([bx + 124, by - 13, bx + 150, by + 13], fill=(70, 74, 80), width=3); d.line([bx + 124, by + 13, bx + 150, by - 13], fill=(70, 74, 80), width=3)
    hl = s.get("highlight", -1)
    for i, l in enumerate(lines):
        ly = y0 + 120 + i * 108; la = clamp((t - 0.35 - 0.25 * i) / 0.3)
        if la <= 0: continue
        if i == hl and t > 0.5 + 0.25 * len(lines):
            d.rounded_rectangle([x0 + 24, ly - 14, x1 - 24, ly + 80], 16, fill=(204, 238, 222), outline=GREEN, width=5)
        d.text((x0 + 56, ly), l, font=F(ARR, 46), fill=(30, 32, 36, int(255 * la)))
    if s.get("caption"):
        cy = y0 + h + 90
        block(d, s["caption"], F(TIT, 72), cy, alpha=int(255 * clamp((t - 0.8) / 0.4)))
    if s.get("title_top"):
        block(d, s["title_top"], F(ARB, 50), 500, base=LGREY, alpha=int(255 * clamp(t / 0.3)))

def sc_text(im, d, s, t):
    lines = s["lines"]; y = s.get("y", 760); f = F(TIT, s.get("size", 84))
    for i, l in enumerate(lines):
        a = clamp((t - 0.55 * i) / 0.3)
        yy = y + (1 - eo(a)) * 40
        y = block(d, l, f, yy, alpha=int(255 * a)) + 40

def sc_end(im, d, s, t):
    a = eback(t / 0.5); size = int(260 * clamp(a, 0, 1.2))
    if size > 10:
        lg = logo_img(size); im.alpha_composite(lg, (int(W / 2 - size / 2), int(700 - size / 2)))
    al = int(255 * clamp((t - 0.3) / 0.4))
    tf = F(TIT, 92); tt = "IT Fixe & Go"; tw = d.textlength(tt, font=tf); x = W / 2 - tw / 2
    for part, col in (("IT Fixe ", WHITE), ("&", GREEN), (" Go", WHITE)):
        d.text((x, 900), part, font=tf, fill=col + (al,)); x += d.textlength(part, font=tf)
    sub = "DÉPANNAGE INFORMATIQUE"; sf = F(ARB, 36); d.text((W / 2 - d.textlength(sub, font=sf) / 2, 1020), sub, font=sf, fill=GREY + (al,))
    zone = s.get("zone", "Vallon de St-Imier · La Chaux-de-Fonds\nNeuchâtel · Bienne")
    block(d, zone, F(ARR, 44), 1140, base=LGREY, alpha=int(255 * clamp((t - 0.6) / 0.4)))
    pa = clamp((t - 0.9) / 0.4)
    if pa > 0:
        pt = "079 912 66 51"; pf = F(TIT, 70); pw = d.textlength(pt, font=pf)
        d.rounded_rectangle([W / 2 - pw / 2 - 50, 1320, W / 2 + pw / 2 + 50, 1440], 60, fill=GREEN)
        d.text((W / 2 - pw / 2, 1332), pt, font=pf, fill=BG)
        cf = F(ARR, 40); ct = s.get("cta", "Appel ou WhatsApp")
        d.text((W / 2 - d.textlength(ct, font=cf) / 2, 1470), ct, font=cf, fill=WHITE)


# ---------- ilustraciones de piezas (escena "part") ----------
DK = (18, 19, 21); MID = (55, 58, 64); LT = (90, 95, 104)
def _rr(d, b, r, **k): d.rounded_rectangle([min(b[0],b[2]), min(b[1],b[3]), max(b[0],b[2]), max(b[1],b[3])], r, **k)
def draw_part(d, kind, cx, cy, k, t):
    S = lambda v: v * k
    if kind == "ram":
        for j in (-1, 1):
            ox = j * S(70); oy = j * S(-30)
            _rr(d, [cx - S(300) + ox, cy - S(80) + oy, cx + S(300) + ox, cy + S(80) + oy], S(14), fill=MID, outline=LT, width=3)
            for i in range(8):
                x = cx - S(270) + ox + i * S(68); _rr(d, [x, cy - S(50) + oy, x + S(54), cy + S(20) + oy], S(6), fill=DK)
            for i in range(30):
                x = cx - S(285) + ox + i * S(19.5); d.rectangle([x, cy + S(52) + oy, x + S(10), cy + S(80) + oy], fill=(200, 170, 60))
            d.rectangle([cx - S(300) + ox, cy - S(80) + oy, cx + S(300) + ox, cy - S(66) + oy], fill=GREEN)
    elif kind == "gpu":
        _rr(d, [cx - S(330), cy - S(130), cx + S(330), cy + S(130)], S(26), fill=MID, outline=LT, width=3)
        for fx in (-S(160), S(160)):
            d.ellipse([cx + fx - S(110), cy - S(110), cx + fx + S(110), cy + S(110)], fill=DK, outline=GREEN, width=4)
            ang = t * 9
            for b in range(7):
                a = ang + b * 2 * math.pi / 7
                d.line([cx + fx, cy, cx + fx + math.cos(a) * S(95), cy + math.sin(a) * S(95)], fill=LT, width=int(S(14)))
            d.ellipse([cx + fx - S(26), cy - S(26), cx + fx + S(26), cy + S(26)], fill=MID)
        for i in range(16):
            x = cx - S(250) + i * S(24); d.rectangle([x, cy + S(130), x + S(14), cy + S(160)], fill=(200, 170, 60))
    elif kind == "tower":
        _rr(d, [cx - S(190), cy - S(300), cx + S(190), cy + S(300)], S(24), fill=DK, outline=LT, width=4)
        _rr(d, [cx - S(150), cy - S(260), cx + S(150), cy + S(260)], S(14), fill=(24, 40, 34), outline=GREEN, width=3)
        for fy in (-S(150), 0, S(150)):
            d.ellipse([cx - S(60), cy + fy - S(60), cx + S(60), cy + fy + S(60)], outline=GREEN, width=5)
            a = t * 8
            for b in range(5):
                aa = a + b * 2 * math.pi / 5; d.line([cx, cy + fy, cx + math.cos(aa) * S(50), cy + fy + math.sin(aa) * S(50)], fill=GREEN, width=4)
    elif kind == "monitor":
        _rr(d, [cx - S(340), cy - S(220), cx + S(340), cy + S(160)], S(18), fill=DK, outline=LT, width=4)
        d.rectangle([cx - S(310), cy - S(190), cx + S(310), cy + S(130)], fill=(24, 40, 34))
        for i in range(6):
            x = cx - S(280) + ((i * S(110) + t * S(400)) % S(560)); d.rectangle([x, cy - S(40), x + S(60), cy + S(20)], fill=GREEN)
        d.rectangle([cx - S(20), cy + S(160), cx + S(20), cy + S(250)], fill=MID); _rr(d, [cx - S(140), cy + S(240), cx + S(140), cy + S(270)], S(10), fill=MID)
    elif kind == "ssd":
        _rr(d, [cx - S(340), cy - S(70), cx + S(340), cy + S(70)], S(10), fill=(20, 60, 45), outline=GREEN, width=3)
        for i, w in enumerate((140, 140, 90)):
            x = cx - S(250) + i * S(180); _rr(d, [x, cy - S(45), x + S(w), cy + S(45)], S(6), fill=DK)
        for i in range(10):
            d.rectangle([cx + S(300), cy - S(55) + i * S(11.5), cx + S(340), cy - S(50) + i * S(11.5)], fill=(200, 170, 60))
        d.ellipse([cx - S(355), cy - S(18), cx - S(319), cy + S(18)], fill=BG)
    elif kind == "fan":
        _rr(d, [cx - S(260), cy - S(260), cx + S(260), cy + S(260)], S(40), fill=DK, outline=LT, width=4)
        d.ellipse([cx - S(230), cy - S(230), cx + S(230), cy + S(230)], fill=(14, 15, 17), outline=GREEN, width=5)
        a = t * 10
        for b in range(7):
            aa = a + b * 2 * math.pi / 7
            pts = [(cx + math.cos(aa + e) * S(r), cy + math.sin(aa + e) * S(r)) for e, r in ((0, 60), (0.25, 215), (0.55, 200), (0.4, 60))]
            d.polygon(pts, fill=LT)
        d.ellipse([cx - S(60), cy - S(60), cx + S(60), cy + S(60)], fill=MID)
    elif kind == "cpu":
        _rr(d, [cx - S(230), cy - S(230), cx + S(230), cy + S(230)], S(20), fill=(20, 60, 45), outline=GREEN, width=4)
        _rr(d, [cx - S(150), cy - S(150), cx + S(150), cy + S(150)], S(16), fill=(190, 194, 200))
        tp = int(40 + (_X.get("temp", 80) - 40) * clamp(t / 2.5)); f = F(TIT, int(S(120)))
        txt = f"{tp}°C"; d.text((cx - d.textlength(txt, font=f) / 2, cy - S(80)), txt, font=f, fill=(RED if tp > 85 else BG))
        for i in range(9):
            o = -S(200) + i * S(50)
            for (x0, y0, x1, y1) in ((cx + o, cy - S(260), cx + o + S(16), cy - S(232)), (cx + o, cy + S(232), cx + o + S(16), cy + S(260)),
                                     (cx - S(260), cy + o, cx - S(232), cy + o + S(16)), (cx + S(232), cy + o, cx + S(260), cy + o + S(16))):
                d.rectangle([x0, y0, x1, y1], fill=(200, 170, 60))
    elif kind == "psu":
        _rr(d, [cx - S(280), cy - S(170), cx + S(280), cy + S(170)], S(18), fill=DK, outline=LT, width=4)
        d.ellipse([cx - S(140) - S(80), cy - S(140), cx - S(80) + S(140), cy + S(140)], outline=GREEN, width=5)
        for i in range(8):
            d.line([cx - S(220), cy - S(120) + i * S(34), cx + S(60), cy - S(120) + i * S(34)], fill=MID, width=4)
        _rr(d, [cx + S(110), cy - S(60), cx + S(250), cy + S(60)], S(10), fill=GREEN)
        f = F(TIT, int(S(54))); d.text((cx + S(122), cy - S(36)), "80+", font=f, fill=BG)
    elif kind == "cable":
        _rr(d, [cx - S(110), cy - S(250), cx + S(110), cy - S(40)], S(18), fill=MID, outline=LT, width=4)
        for i in range(8):
            d.rectangle([cx - S(84) + i * S(22), cy - S(240), cx - S(72) + i * S(22), cy - S(190)], fill=(200, 170, 60))
        _rr(d, [cx - S(70), cy - S(40), cx + S(70), cy + S(40)], S(10), fill=GREEN)
        d.line([cx, cy + S(40), cx, cy + S(300)], fill=GREEN, width=int(S(46)))
    elif kind == "gauge":
        d.arc([cx - S(260), cy - S(260), cx + S(260), cy + S(260)], 150, 390, fill=MID, width=int(S(40)))
        v = clamp(t / 1.6); d.arc([cx - S(260), cy - S(260), cx + S(260), cy + S(260)], 150, 150 + 240 * v * 0.92, fill=GREEN, width=int(S(40)))
        aa = math.radians(150 + 240 * v * 0.92); d.line([cx, cy, cx + math.cos(aa) * S(200), cy + math.sin(aa) * S(200)], fill=WHITE, width=int(S(14)))
        d.ellipse([cx - S(30), cy - S(30), cx + S(30), cy + S(30)], fill=WHITE)

_X = {}
def sc_part(im, d, s, t):
    _X["temp"] = s.get("temp", 80)
    a = eback(t / 0.5); k = 1.0 * clamp(a, 0, 1.2)
    if s.get("title"):
        block(d, s["title"], F(ARB, 50), 470, base=LGREY, alpha=int(255 * clamp(t / 0.3)))
    if k > 0.05:
        draw_part(d, s.get("part", "tower"), W / 2, 880, k, t)
    if s.get("caption"):
        block(d, s["caption"], F(TIT, 76), 1250, alpha=int(255 * clamp((t - 0.6) / 0.4)))

SC = dict(part=sc_part, hook=sc_hook, keys=sc_keys, window=sc_window, text=sc_text, end=sc_end)

# ---------- musica propia (sintetizada) ----------
SR = 44100
def music(total, bpm=104, seed=1):
    rng = np.random.default_rng(seed); n = int(total * SR); out = np.zeros(n, np.float32)
    beat = 60 / bpm; t = np.arange(n) / SR
    roots = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]  # Am F C G
    rng.shuffle(roots[1:])
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    bar = beat * 4
    for b in range(int(total / bar) + 1):
        ch = roots[b % 4]; s0 = int(b * bar * SR); s1 = min(n, int((b + 1) * bar * SR))
        if s0 >= n: break
        tt = np.arange(s1 - s0) / SR; env = np.minimum(1, tt / 0.3) * np.exp(-tt * 0.25)
        for m in ch:
            out[s0:s1] += 0.05 * env * (np.sin(2 * np.pi * hz(m) * tt) + 0.3 * np.sin(2 * np.pi * hz(m) * 2 * tt))
        bass = hz(ch[0] - 12)
        for k in range(4):
            a0 = s0 + int(k * beat * SR); a1 = min(n, a0 + int(beat * SR))
            if a0 >= n: break
            tk = np.arange(a1 - a0) / SR
            out[a0:a1] += 0.12 * np.exp(-tk * 6) * np.sin(2 * np.pi * bass * tk)
            # kick
            out[a0:a1] += 0.22 * np.exp(-tk * 18) * np.sin(2 * np.pi * (50 + 90 * np.exp(-tk * 30)) * tk)
            # hat offbeat
            h0 = a0 + int(beat / 2 * SR); h1 = min(n, h0 + 2500)
            if h0 < n:
                out[h0:h1] += 0.03 * rng.standard_normal(h1 - h0) * np.exp(-np.arange(h1 - h0) / 400)
            # arpegio
            for j in range(2):
                q0 = a0 + int(j * beat / 2 * SR); q1 = min(n, q0 + int(beat / 2 * SR))
                if q0 >= n: continue
                tq = np.arange(q1 - q0) / SR; m = ch[(k * 2 + j) % 3] + 12
                out[q0:q1] += 0.035 * np.exp(-tq * 8) * np.sin(2 * np.pi * hz(m) * tq)
    fade = np.minimum(1, np.minimum(t / 0.5, (total - t) / 1.2)).astype(np.float32)
    out *= fade; out /= max(1e-6, np.abs(out).max()) / 0.8
    return out

def ding(out, at, f=1320):
    s0 = int(at * SR); n = min(len(out) - s0, int(0.6 * SR))
    if n <= 0: return
    tt = np.arange(n) / SR
    out[s0:s0 + n] += 0.25 * np.exp(-tt * 7) * (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * f * 2.01 * tt))


# ---------- voz (opcional): g["voice"] = carpeta con NN.wav, una por escena con "say" ----------
def _sin_resp(x, sr):
    w = int(0.01 * sr); n = len(x) // w
    if n < 10: return x
    db = 20 * np.log10(np.sqrt(np.mean(x[:n * w].reshape(n, w) ** 2, axis=1)) + 1e-9); thr = np.percentile(db, 95) - 27
    sp = db > thr; m = sp.copy()
    for k in range(1, 7): m[:-k] |= sp[k:]
    for k in range(1, 13): m[k:] |= sp[:-k]
    gn = np.ones(n); i = 0
    while i < n:
        if not m[i]:
            j = i
            while j < n and not m[j]: j += 1
            if j - i >= 12: gn[i:j] = 0.03
            i = j
        else: i += 1
    gs = np.repeat(gn, w); gs = np.concatenate([gs, np.full(len(x) - len(gs), gs[-1])])
    k = int(0.015 * sr); gs = np.convolve(gs, np.ones(k) / k, mode="same")
    return x * gs

def load_voice(vdir, tempo):
    import tempfile, glob
    EQ = ("highpass=f=95,equalizer=f=220:t=q:w=0.9:g=-4.5,equalizer=f=3200:t=q:w=1.0:g=4,treble=g=3.5:f=6000,"
          "dynaudnorm=f=250:g=15:m=6:p=0.9,acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=2")
    out = []
    for f in sorted(glob.glob(os.path.join(vdir, "[0-9][0-9].wav"))):
        t = tempfile.mktemp(suffix=".wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", f, "-af", EQ + f",atempo={tempo}", "-ac", "1", "-ar", str(SR), t], check=True)
        with wave.open(t, "rb") as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        os.remove(t)
        x = _sin_resp(x, SR)
        a = np.abs(x); idx = np.where(a > 0.02 * a.max())[0]
        x = x[max(0, idx[0] - int(0.02 * SR)):idx[-1] + int(0.08 * SR)]
        out.append(x)
    if out:
        rms = np.sqrt(np.mean(np.concatenate(out) ** 2)); out = [np.clip(x * 0.12 / rms, -0.98, 0.98) for x in out]
    return out

def main(gpath, opath):
    g = json.load(open(gpath, encoding="utf-8-sig")); scenes = g["scenes"]
    voces = {}
    vd = g.get("voice")
    if vd and not os.path.isabs(vd): vd = os.path.join(os.path.dirname(os.path.abspath(gpath)), vd)
    if vd and os.path.isdir(vd) and os.listdir(vd):
        vs = load_voice(vd, g.get("tempo", 1.15)); k = 0
        for i, s in enumerate(scenes):
            if s.get("say") and k < len(vs):
                voces[i] = vs[k]; k += 1
                s["dur"] = round(0.15 + len(voces[i]) / SR + 0.35, 2)
    total = sum(s["dur"] for s in scenes)
    base = make_bg(); corner_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); corner(corner_layer)
    tmpv = opath + ".v.mp4"; tmpa = opath + ".wav"
    p = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                          "-pix_fmt", "yuv420p", tmpv], stdin=subprocess.PIPE)
    starts = []; acc = 0
    for s in scenes: starts.append(acc); acc += s["dur"]
    for fi in range(int(total * FPS)):
        tg = fi / FPS
        k = max(i for i, st in enumerate(starts) if st <= tg + 1e-9); s = scenes[k]; t = tg - starts[k]
        im = base.copy(); lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        SC[s["type"]](lay, d, s, t)
        # fundido de salida
        out_a = clamp((s["dur"] - t) / 0.2) if k < len(scenes) - 1 else 1
        if out_a < 1:
            lay.putalpha(lay.split()[3].point(lambda v: int(v * out_a)))
        im.alpha_composite(lay)
        if s["type"] != "end": im.alpha_composite(corner_layer)
        # barra de progreso
        pd = ImageDraw.Draw(im); pd.rectangle([0, 0, int(W * tg / total), 10], fill=GREEN)
        p.stdin.write(im.convert("RGB").tobytes())
    p.stdin.close(); p.wait()
    a = music(total, g.get("bpm", 104), g.get("music_seed", 1))
    if voces:
        a *= 0.2
        for i, x in voces.items():
            p0 = int((starts[i] + 0.15) * SR); a[p0:p0 + len(x)] += x[:max(0, len(a) - p0)]
    for st, s in zip(starts, scenes):
        if s["type"] in ("keys", "window", "end", "part"): ding(a, st + (0.9 if s["type"] == "keys" else 0.5))
    a = np.clip(a, -1, 1)
    with wave.open(tmpa, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((a * 32767).astype(np.int16).tobytes())
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", tmpv, "-i", tmpa, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-ar", "48000", "-af", "loudnorm=I=-16:TP=-1.5", "-movflags", "+faststart", "-shortest", opath], check=True)
    os.remove(tmpv); os.remove(tmpa)
    print(opath, round(total, 1), "s")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
