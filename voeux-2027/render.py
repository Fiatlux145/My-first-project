#!/usr/bin/env python3
"""Vœux 2027 d'E.S.C. – vidéo verticale 1080x1920, 30 i/s, 20 s.

Reprend la carte de vœux (textes, couleurs, logo) en animation :
compte à rebours, feux d'artifice, apparition des textes, musique festive.

Usage :
    python3 render.py            # vidéo
    python3 render.py --stills   # planche de contrôle
"""
import importlib.util
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "noel-espoir-2026"))
import render as R  # noqa: E402
from render import (W, H, FPS, FONT_OS, FONT_PF, clamp, ramp, ease_out, ease_back,  # noqa: E402
                    font, paste, supersample, radial, text_spr, stack, esc_logo)

_spec = importlib.util.spec_from_file_location("gala", os.path.join(ROOT, "gala-solidarite", "render.py"))
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

OUT = os.path.join(HERE, "video")
DUR = 20.0
BG = (4, 46, 35)
GOLD = (240, 196, 63)
GREEN_PILL = (15, 105, 54)
WHITE = (255, 255, 255)
CORAL = (240, 120, 110)
MINT = (130, 220, 170)
SPARK_COLS = [GOLD, CORAL, MINT, GOLD, WHITE]

WISH = ["Santé, réussite, paix et solidarité pour vous",
        "et vos familles. Ensemble, faisons de 2027",
        "une année d'espérance et d'actions pour",
        "notre communauté."]


# ------------------------------------------------------------------ feux d'artifice
class Burst:
    def __init__(self, t0, x, y, color, seed, n=60, speed=520, size=1.0):
        rnd = random.Random(seed)
        self.t0, self.x, self.y, self.color = t0, x, y, color
        self.size = size
        self.p = []
        for i in range(n):
            a = 2 * math.pi * i / n + rnd.uniform(-0.05, 0.05)
            v = speed * rnd.uniform(0.75, 1.05) * size
            self.p.append((math.cos(a) * v, math.sin(a) * v, rnd.uniform(0.8, 1.2)))
        self.rise = 0.55  # montée de la fusée

    def pos(self, vx, vy, t):
        k = 2.2
        d = (1 - math.exp(-k * t)) / k
        return self.x + vx * d, self.y + vy * d + 70 * t * t

    def draw(self, d, t):
        lt = t - self.t0
        if lt < -self.rise or lt > 2.6:
            return
        if lt < 0:  # fusée
            p = 1 + lt / self.rise
            yy = H + 40 - (H + 40 - self.y) * ease_out(p)
            d.ellipse((self.x - 5, yy - 5, self.x + 5, yy + 5), fill=GOLD + (230,))
            d.line((self.x, yy, self.x, yy + 70), fill=GOLD + (90,), width=3)
            return
        fade = clamp(1 - (lt - 1.2) / 1.4)
        for vx, vy, life in self.p:
            x1, y1 = self.pos(vx, vy, lt)
            x0, y0 = self.pos(vx, vy, max(0, lt - 0.12))
            a = int(255 * fade * clamp(1.4 * life - lt * 0.45))
            if a <= 4:
                continue
            w = max(2, int(5 * self.size * (1 - lt / 3)))
            d.line((x0, y0, x1, y1), fill=self.color + (a,), width=w)
            d.ellipse((x1 - w, y1 - w, x1 + w, y1 + w), fill=WHITE + (a,))
        if lt < 0.25:  # éclair au centre
            r = 40 + 200 * lt
            d.ellipse((self.x - r, self.y - r, self.x + r, self.y + r), fill=WHITE + (int(120 * (1 - lt / 0.25)),))


def build_bursts():
    rnd = random.Random(2027)
    bursts = []
    # salve de minuit à t = 3.0
    for i, (x, y) in enumerate([(540, 520), (230, 380), (850, 360), (300, 760), (800, 720)]):
        bursts.append(Burst(3.0 + i * 0.12, x, y, SPARK_COLS[i], 10 + i, n=70, speed=600, size=1.3))
    # feux réguliers ensuite, sur les côtés pour ne pas cacher le texte
    t = 4.2
    i = 0
    while t < DUR - 1.5:
        side = i % 2
        x = rnd.uniform(130, 300) if side == 0 else rnd.uniform(780, 950)
        y = rnd.uniform(180, 520) if i % 3 else rnd.uniform(1300, 1500)
        bursts.append(Burst(t, x, y, rnd.choice(SPARK_COLS), 100 + i, n=48, speed=360, size=0.8))
        t += rnd.uniform(0.7, 1.2)
        i += 1
    return bursts


class Dots:
    """Petits points dorés qui scintillent (comme sur la carte)."""

    def __init__(self, n=120):
        rnd = random.Random(7)
        self.d = [(rnd.uniform(50, W - 50), rnd.uniform(50, H - 50), rnd.uniform(2, 7), rnd.uniform(0, 6.28),
                   rnd.uniform(1.5, 4)) for _ in range(n)]

    def draw(self, d, t, alpha):
        for x, y, r, ph, sp in self.d:
            a = int(alpha * 255 * (0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * sp + ph))))
            d.ellipse((x - r, y - r, x + r, y + r), fill=GOLD + (a,))


# ------------------------------------------------------------------ textes
def make_2027():
    f = font(FONT_OS, 300, 700)
    txt = "2027"
    bb = f.getbbox(txt, stroke_width=8)
    w, h = bb[2] - bb[0] + 60, bb[3] - bb[1] + 60
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((30 - bb[0], 38 - bb[1]), txt, font=f, fill=(0, 0, 0, 160), stroke_width=8, stroke_fill=(0, 0, 0, 160))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    ImageDraw.Draw(im).text((30 - bb[0], 30 - bb[1]), txt, font=f, fill=GOLD + (255,), stroke_width=8, stroke_fill=WHITE + (255,))
    return im.transform(im.size, Image.AFFINE, (1, 0.12, -0.06 * h, 0, 1, 0), resample=Image.BICUBIC)  # léger italique


def make_pill(text):
    t = text_spr(text, FONT_OS, 58, 600, WHITE, shadow=False)
    pw, ph = t.width + 40, t.height - 6
    box = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=GREEN_PILL + (255,))
    box.alpha_composite(t, ((pw - t.width) // 2, (ph - t.height) // 2))
    return box


class Voeux:
    def __init__(self):
        self.bg = Image.new("RGBA", (W, H), BG + (255,))
        glow = radial(1400, (12, 80, 56), 255, 1.6)
        self.bg.alpha_composite(glow, ((W - 1400) // 2, 300))
        self.vign = R.make_vignette()
        self.logo = esc_logo(330)
        self.dots = Dots()
        self.bursts = build_bursts()
        self.count = {n: text_spr(str(n), FONT_OS, 420, 700, GOLD, shadow=True) for n in (3, 2, 1)}
        self.t_name = text_spr("EMERGENCE SOCIAL COMMUNITY", FONT_OS, 60, 600, GOLD)
        self.t_souh = text_spr("vous souhaite une", FONT_OS, 58, 400, WHITE)
        self.t_bonne = text_spr("Bonne Année", FONT_PF, 132, 900, WHITE)
        self.t_2027 = make_2027()
        self.wish = [text_spr(l, FONT_OS, 50, 400, WHITE) for l in WISH]
        self.pill = make_pill("Faire naître l'espoir, ensemble")

    def frame(self, t):
        f = self.bg.copy()
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        self.dots.draw(d, t, 0.35 if t < 3 else 0.8)
        for b in self.bursts:
            b.draw(d, t)
        f.alpha_composite(layer)
        # cadre doré qui se trace à 3.0 s
        p = ease_out(ramp(t, 3.0, 4.2))
        if p > 0:
            fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            fd = ImageDraw.Draw(fr)
            m = 40
            per = 2 * (W - 2 * m) + 2 * (H - 2 * m)
            L = per * p
            pts = [(m, m), (W - m, m), (W - m, H - m), (m, H - m), (m, m)]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                seg = abs(x1 - x0) + abs(y1 - y0)
                k = clamp(L / seg)
                fd.line((x0, y0, x0 + (x1 - x0) * k, y0 + (y1 - y0) * k), fill=GOLD + (255,), width=6)
                L -= seg
                if L <= 0:
                    break
            f.alpha_composite(fr)
        # compte à rebours 3, 2, 1
        if t < 3.0:
            n = 3 - int(t)
            lt = t - int(t)
            paste(f, self.count[n], W / 2, H / 2 - 60, 1.4 - 0.4 * ease_out(clamp(lt / 0.35)),
                  clamp(lt / 0.15) * clamp((1 - lt) / 0.25))
        else:
            lt = t - 3.0
            out = clamp((DUR - t) / 0.6)
            paste(f, self.logo, W / 2, 430, ease_back(ramp(lt, 0.3, 0.9)), out)
            paste(f, self.t_name, W / 2, 690, 1, ramp(lt, 0.9, 1.3) * out)
            paste(f, self.t_souh, W / 2, 775, 1, ramp(lt, 1.2, 1.6) * out)
            paste(f, self.t_bonne, W / 2 - 80 * (1 - ease_out(ramp(lt, 1.6, 2.3))), 925, 1,
                  ramp(lt, 1.6, 2.1) * out)
            s = 1.0 + 0.6 * (1 - ease_back(ramp(lt, 2.4, 2.9))) if lt >= 2.4 else 0
            paste(f, self.t_2027, W / 2, 1140, s * (1 + 0.015 * math.sin(lt * 2.5)), ramp(lt, 2.4, 2.6) * out)
            # trait sous 2027
            u = ease_out(ramp(lt, 2.9, 3.5))
            if u > 0:
                ImageDraw.Draw(f).rectangle((W / 2 - 250 * u, 1300, W / 2 + 250 * u, 1306),
                                            fill=GOLD + (int(255 * out),))
            for i, spr in enumerate(self.wish):
                a = ramp(lt, 3.8 + i * 0.6, 4.3 + i * 0.6) * out
                paste(f, spr, W / 2, 1400 + i * 70 + 20 * (1 - a), 1, a)
            paste(f, self.pill, W / 2, 1730, ease_back(ramp(lt, 6.8, 7.3)), out)
        f.alpha_composite(self.vign)
        # flash de minuit + fondus
        fl = clamp(1 - abs(t - 3.0) / 0.15) * 0.6
        k = max(clamp(1 - t / 0.3), clamp((t - (DUR - 0.6)) / 0.6))
        if fl > 0:
            f.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(255 * fl))))
        if k > 0:
            f.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * k))))
        return f


# ------------------------------------------------------------------ musique
SR = R.SR


def pop_crackle(seed):
    n = int(SR * 1.0)
    rnd = np.random.default_rng(seed)
    out = np.zeros(n)
    for _ in range(40):
        i = rnd.integers(int(SR * 0.05), n - 400)
        out[i:i + 300] += rnd.standard_normal(300) * np.exp(-np.arange(300) / 40) * rnd.uniform(0.05, 0.2)
    return out


def make_music(bursts):
    n = int(SR * (DUR + 1))
    buf = np.zeros((n, 2))
    # compte à rebours : tic + cloche
    for i in range(3):
        R.add(buf, R.glock(84 - i * 0, 0.25), i * 1.0 + 0.05)
        R.add(buf, G.hat(i, open_=False) * 3, i * 1.0 + 0.05)
    # minuit
    R.add(buf, G.boom(), 3.0)
    R.add(buf, G.crash(5), 3.0)
    for j, m in enumerate([72, 76, 79, 84, 88, 91, 96]):
        R.add(buf, R.glock(m, 0.12), 3.05 + j * 0.07, pan=(j % 2 - 0.5) * 0.6)
    # morceau festif à 124 bpm, à partir de 3.0 s
    beat = 60 / 124
    prog = [(48, [64, 67, 72]), (43, [62, 67, 71]), (45, [64, 69, 72]), (41, [65, 69, 72])]
    t = 3.0
    q = 0
    while t < DUR - 0.8:
        root, ch = prog[(q // 4) % 4]
        R.add(buf, G.kick() * 0.8, t)
        if q % 2 == 1:
            R.add(buf, G.clap(q), t, pan=0.1)
        R.add(buf, G.hat(q), t + beat / 2, pan=-0.3)
        R.add(buf, G.saw(root - 12, beat * 0.9, 0.2, 14), t)
        R.add(buf, G.saw(root, beat * 0.4, 0.12, 14), t + beat / 2)
        # arpège de cloches
        for e in range(2):
            m = ch[(q * 2 + e) % 3] + 12
            R.add(buf, R.glock(m, 0.06), t + e * beat / 2, pan=0.4 if e else -0.4)
        if q % 4 == 0:
            for j, m in enumerate(ch):
                R.add(buf, R.tone(m, beat * 4, 0.05, 0.7), t, pan=(j - 1) * 0.5)
        t += beat
        q += 1
    # feux : sifflement de montée + pop + crépitement
    for k, b in enumerate(bursts):
        ln = int(SR * b.rise)
        tt = np.arange(ln) / SR
        whistle = np.sin(2 * np.pi * np.cumsum(1800 + 1600 * tt / b.rise) / SR) * (tt / b.rise) * 0.025
        pan = (b.x / W - 0.5) * 1.2
        R.add(buf, whistle, b.t0 - b.rise, pan=pan)
        R.add(buf, G.boom() * (0.35 if b.size < 1 else 0.6), b.t0, pan=pan)
        R.add(buf, pop_crackle(k) * 0.6, b.t0 + 0.2, pan=pan)
    # final
    for j, m in enumerate([60, 64, 67, 72, 76]):
        R.add(buf, R.tone(m, 3.0, 0.07, 0.6), DUR - 3.0, pan=(j - 2) * 0.25)
    irn = int(SR * 1.5)
    ir_t = np.arange(irn) / SR
    out = np.zeros_like(buf)
    nfft = 1 << int(math.ceil(math.log2(n + irn)))
    for c in range(2):
        ir = R.noise(irn, 300 + c) * np.exp(-ir_t * 4)
        ir /= np.sqrt(np.sum(ir ** 2))
        wet = np.fft.irfft(np.fft.rfft(buf[:, c], nfft) * np.fft.rfft(ir, nfft), nfft)[:n]
        out[:, c] = buf[:, c] + 0.22 * wet
    end_i = int(SR * DUR)
    out = out[:end_i]
    fade = int(SR * 1.2)
    out[end_i - fade:] *= np.linspace(1, 0, fade)[:, None]
    out /= max(1e-6, np.abs(out).max()) / 0.89
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    v = Voeux()
    if "--stills" in sys.argv:
        times = [0.5, 1.5, 3.1, 4.5, 5.8, 7.0, 9.5, 12.0, 15.0, 19.0]
        th = [v.frame(t).convert("RGB").resize((W // 4, H // 4), Image.LANCZOS) for t in times]
        sheet = Image.new("RGB", (W // 4 * 5, H // 4 * 2))
        for i, im in enumerate(th):
            sheet.paste(im, ((i % 5) * W // 4, (i // 5) * H // 4))
        sheet.save(os.path.join(HERE, "controle.jpg"), quality=85)
        print("stills ->", os.path.join(HERE, "controle.jpg"))
        return
    wav = os.path.join(OUT, ".voeux.wav")
    R.write_wav(wav, make_music(v.bursts))
    out = os.path.join(OUT, "ESC_Voeux_Bonne-Annee-2027.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
           "-metadata", "title=Bonne Année 2027 – Emergence Social Community", "-t", str(DUR), out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(DUR * FPS)):
        proc.stdin.write(v.frame(i / FPS).convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
    os.remove(wav)
    print("video ->", out)


if __name__ == "__main__":
    main()
