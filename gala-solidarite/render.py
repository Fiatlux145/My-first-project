#!/usr/bin/env python3
"""Gala de la Solidarité (1re édition, E.S.C.) – vidéo du palmarès.

Vidéo verticale 1080x1920, 30 i/s : photos du tournoi, palmarès animé
3e -> 2e -> 1er, podium, remerciements, écran de fin E.S.C.
Réutilise les outils du moteur Noël (polices, logo, texte, musique).

Usage :
    python3 render.py            # vidéo complète
    python3 render.py --stills   # planche d'images de contrôle
"""
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "noel-espoir-2026"))
import render as R  # noqa: E402
from render import (W, H, FPS, FONT_OS, FONT_PF, GOLD, GOLD_L, CREAM, GREEN_BG,  # noqa: E402
                    clamp, ramp, ease_out, ease_io, ease_back, window, font, paste,
                    supersample, radial, text_spr, stack, wrap, esc_logo)

OUT = os.path.join(HERE, "video")
PH = os.path.join(HERE, "photos")
DUR = 41.0

TEAMS = {3: "SPORTING FC", 2: "FC ÉTOILES", 1: "FC NEW DEAL"}
PLACE = {3: "TROISIÈME PLACE", 2: "DEUXIÈME PLACE", 1: "VAINQUEUR"}
METAL = {  # haut, bas, texte
    1: ((255, 228, 140), (178, 122, 24), (92, 60, 6)),
    2: ((240, 244, 250), (138, 148, 160), (60, 66, 76)),
    3: ((236, 170, 118), (140, 76, 34), (70, 34, 10)),
}
SITE = "emergence-social-hub.base44.app"


# ------------------------------------------------------------------ photos
class Photo:
    """Fond flouté + photo encadrée en pleine largeur (format paysage dans du vertical)."""

    def __init__(self, name, frame_w=1000):
        im = Image.open(os.path.join(PH, name)).convert("RGB")
        # fond : recadrage plein écran, flou, assombri
        s = max(W / im.width, H / im.height) * 1.1
        bg = im.resize((int(im.width * s), int(im.height * s)), Image.BILINEAR)
        x0, y0 = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((x0, y0, x0 + W, y0 + H)).filter(ImageFilter.GaussianBlur(28))
        dark = Image.new("RGB", (W, H), (6, 22, 14))
        self.bg = Image.blend(bg, dark, 0.55).convert("RGBA")
        # photo nette, un peu plus grande pour l'effet de zoom
        self.fw = frame_w
        self.fh = int(frame_w * im.height / im.width)
        if self.fh > 1250:  # photo verticale
            self.fh = 1250
            self.fw = int(1250 * im.width / im.height)
        k = 1.12
        self.big = im.resize((int(self.fw * k), int(self.fh * k)), Image.LANCZOS)

    def draw(self, frame, p, cy=900, pan=(0, 0), alpha=1.0, scale_in=1.0):
        z = 1.0 + 0.10 * p  # zoom lent
        cx = self.big.width / 2 + pan[0] * (p - 0.5) * 60
        cyy = self.big.height / 2 + pan[1] * (p - 0.5) * 40
        sw = min(self.fw * 1.12 / z, self.big.width)
        sh = min(self.fh * 1.12 / z, self.big.height)
        x0 = clamp(cx - sw / 2, 0, self.big.width - sw)
        y0 = clamp(cyy - sh / 2, 0, self.big.height - sh)
        crop = self.big.crop((int(x0), int(y0), int(x0 + sw), int(y0 + sh))).resize((self.fw, self.fh), Image.BILINEAR)
        b = 10
        card = Image.new("RGBA", (self.fw + 2 * b, self.fh + 2 * b), CREAM + (255,))
        card.paste(crop, (b, b))
        sh_ = Image.new("RGBA", (card.width + 80, card.height + 80), (0, 0, 0, 0))
        ImageDraw.Draw(sh_).rectangle((40, 50, card.width + 40, card.height + 40), fill=(0, 0, 0, 150))
        sh_ = sh_.filter(ImageFilter.GaussianBlur(18))
        paste(frame, sh_, W / 2, cy + 10, scale_in, alpha)
        paste(frame, card, W / 2, cy, scale_in, alpha)


# ------------------------------------------------------------------ graphismes
def make_green_bg():
    y, x = np.mgrid[0:H, 0:W]
    d = np.sqrt((x - W / 2) ** 2 + (y - H * 0.42) ** 2) / (H * 0.75)
    c0, c1 = np.array((32, 88, 58)), np.array((6, 20, 13))
    g = np.clip(d, 0, 1)[..., None]
    arr = (c0 * (1 - g) + c1 * g).astype(np.uint8)
    return Image.fromarray(np.dstack([arr, np.full((H, W), 255, np.uint8)]), "RGBA")


def make_rays(color, size=1700, n=18):
    def draw(d, k, im):
        c = size * k / 2
        for i in range(n):
            a0 = 2 * math.pi * i / n
            a1 = a0 + math.pi / n * 0.55
            d.polygon([(c, c), (c + math.cos(a0) * c, c + math.sin(a0) * c),
                       (c + math.cos(a1) * c, c + math.sin(a1) * c)], fill=color + (255,))
    rays = supersample(size, size, draw, k=1)
    m = radial(size, (255, 255, 255), 255, 1.2).split()[3]
    a = np.array(rays.split()[3]).astype(float) * np.array(m) / 255 * 0.22
    rays.putalpha(Image.fromarray(a.astype(np.uint8)))
    return rays


def make_medal(place, size=430):
    top, bot, txt = METAL[place]

    def draw(d, k, im):
        S = size * k
        # rubans
        d.polygon([(S * .30, S * .00), (S * .46, S * .00), (S * .58, S * .62), (S * .42, S * .62)], fill=(20, 110, 64, 255))
        d.polygon([(S * .70, S * .00), (S * .54, S * .00), (S * .42, S * .62), (S * .58, S * .62)], fill=(16, 84, 50, 255))
    out = supersample(size, size + 120, draw)
    disc_sz = int(size * 0.82)
    disc = Image.new("L", (disc_sz * 3, disc_sz * 3), 0)
    ImageDraw.Draw(disc).ellipse((0, 0, disc_sz * 3 - 1, disc_sz * 3 - 1), fill=255)
    mask = disc.resize((disc_sz, disc_sz), Image.LANCZOS)
    g = np.linspace(0, 1, disc_sz)[:, None, None]
    arr = (np.array(top) * (1 - g) + np.array(bot) * g).repeat(disc_sz, axis=1).astype(np.uint8)
    metal = Image.fromarray(np.dstack([arr, np.array(mask)]), "RGBA")

    def ring(d, k, im):
        s = disc_sz * k
        d.ellipse((s * .09, s * .09, s * .91, s * .91), outline=bot + (255,), width=int(7 * k))
        d.ellipse((s * .03, s * .03, s * .97, s * .97), outline=top + (200,), width=int(4 * k))
    metal.alpha_composite(supersample(disc_sz, disc_sz, ring))
    num = {1: "1", 2: "2", 3: "3"}[place]
    f = font(FONT_PF, int(disc_sz * 0.52), 800)
    t = Image.new("RGBA", metal.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(t)
    bb = td.textbbox((0, 0), num, font=f)
    tx = (disc_sz - (bb[2] - bb[0])) / 2 - bb[0]
    ty = (disc_sz - (bb[3] - bb[1])) / 2 - bb[1]
    td.text((tx + 3, ty + 4), num, font=f, fill=(255, 255, 255, 110))
    td.text((tx, ty), num, font=f, fill=txt + (255,))
    metal.alpha_composite(t)
    # reflet
    hl = radial(disc_sz, (255, 255, 255), 90, 2.5)
    hl = hl.resize((disc_sz // 2, disc_sz // 2))
    metal.alpha_composite(hl, (int(disc_sz * .16), int(disc_sz * .1)))
    out.alpha_composite(metal, ((size - disc_sz) // 2, size + 120 - disc_sz - 4))
    return out


def make_pill(text, size=40, fill=(179, 32, 42), fg=CREAM, wght=600):
    t = text_spr(text, FONT_OS, size, wght, fg, shadow=False)
    pw, ph = t.width + 20, t.height - 14
    box = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=fill + (255,))
    box.alpha_composite(t, ((pw - t.width) // 2, (ph - t.height) // 2))
    return box


def make_caption(text, size=54):
    f = font(FONT_OS, size, 500)
    lines = wrap(text, f, 880)
    body = stack([text_spr(l, FONT_OS, size, 500, CREAM, shadow=False) for l in lines], gap=-30)
    pw, ph = body.width + 30, body.height + 6
    box = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=30, fill=(6, 20, 13, 190))
    ImageDraw.Draw(box).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=30, outline=GOLD + (255,), width=3)
    box.alpha_composite(body, ((pw - body.width) // 2, (ph - body.height) // 2))
    return box


def make_podium():
    steps = [(2, -330, 300), (1, 0, 420), (3, 330, 220)]  # place, x, hauteur
    out = Image.new("RGBA", (W, 900), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    base = 880
    for place, x, h in steps:
        top, bot, txt = METAL[place]
        x0, x1 = W / 2 + x - 150, W / 2 + x + 150
        d.rectangle((x0, base - h, x1, base), fill=(14, 60, 38, 255))
        d.rectangle((x0, base - h, x1, base - h + 16), fill=top + (255,))
        d.rectangle((x0 + 6, base - h + 16, x1 - 6, base - h + 26), fill=bot + (255,))
        num = text_spr(str(place), FONT_PF, 150, 800, CREAM, gold=(place == 1), shadow=True)
        out.alpha_composite(num, (int(W / 2 + x - num.width / 2), int(base - h + 30)))
    return out


class Confetti:
    def __init__(self, n, seed, x0=W / 2, y0=700, spread=1.0):
        rnd = random.Random(seed)
        cols = [GOLD_L, GOLD, (255, 255, 255), (46, 160, 96), (240, 130, 40), (179, 32, 42)]
        self.p = []
        for _ in range(n):
            a = rnd.uniform(-math.pi, 0)
            v = rnd.uniform(600, 1500) * spread
            self.p.append(dict(vx=math.cos(a) * v, vy=math.sin(a) * v, c=rnd.choice(cols),
                               w=rnd.randint(10, 20), h=rnd.randint(18, 34), r0=rnd.uniform(0, 360),
                               vr=rnd.uniform(-500, 500), x0=x0 + rnd.uniform(-40, 40), y0=y0))
        self.cache = {}

    def draw(self, frame, t):
        if t < 0:
            return
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for q in self.p:
            drag = 1 - math.exp(-t * 1.6)
            x = q["x0"] + q["vx"] * drag / 1.6
            y = q["y0"] + q["vy"] * drag / 1.6 + 260 * t * t
            if y > H + 50:
                continue
            ang = math.radians(q["r0"] + q["vr"] * t)
            hw, hh = q["w"] / 2, q["h"] / 2 * abs(math.cos(ang * 1.7))
            ca, sa = math.cos(ang), math.sin(ang)
            pts = [(x + ca * dx - sa * dy, y + sa * dx + ca * dy) for dx, dy in
                   ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
            a = int(255 * clamp(1 - (t - 3.0) / 1.5))
            d.polygon(pts, fill=q["c"] + (a,))
        frame.alpha_composite(layer)


# ------------------------------------------------------------------ la vidéo
class Gala:
    def __init__(self):
        self.green = make_green_bg()
        self.vign = R.make_vignette()
        self.logo = esc_logo(300)
        self.logo_s = esc_logo(150)
        self.ph = {i: Photo(f"photo{i}.jpg") for i in (2, 3, 5, 6, 7)}
        self.ph[1] = Photo("photo1.jpg")
        self.ph[4] = Photo("photo4.jpg")
        self.intro_bg = self.ph[7].bg
        self.rays = {p: make_rays(METAL[p][0]) for p in (1, 2, 3)}
        self.medal = {p: make_medal(p) for p in (1, 2, 3)}
        self.podium = make_podium()
        self.conf = {p: Confetti(140 if p == 1 else 50, p, y0=760) for p in (1, 2, 3)}
        self.conf_pod = Confetti(110, 9, y0=900, spread=0.8)
        # textes
        self.t_tournoi = text_spr("TOURNOI", FONT_OS, 54, 500, CREAM, shadow=True)
        self.t_gala = text_spr("Gala de la", FONT_PF, 104, 700, CREAM, glow=0)
        self.t_soli = text_spr("SOLIDARITÉ", FONT_PF, 140, 800, gold=True, glow=4)
        self.t_ed = make_pill("1re ÉDITION", 46)
        self.t_lieu1 = text_spr("ATAKPAMÉ", FONT_OS, 64, 600, GOLD_L)
        self.t_lieu2 = text_spr("Bar Paola & Hôtel des Voyageurs", FONT_OS, 44, 400, CREAM)
        self.cap = {
            "orga": make_caption("Un tournoi organisé par E.S.C."),
            "lieu": make_caption("1re édition à Atakpamé"),
            "palm": make_caption("Place au palmarès !"),
            "bravo": make_caption("Félicitations aux trois lauréats !"),
            "merci": make_caption("Merci à toutes les équipes et aux bénévoles d'E.S.C."),
        }
        self.t_palm = text_spr("PALMARÈS", FONT_OS, 92, 700, CREAM)
        self.team = {p: text_spr(TEAMS[p], FONT_OS, 132 if p == 1 else 118, 700, CREAM if p != 1 else CREAM,
                                 gold=(p == 1), glow=0) for p in (1, 2, 3)}
        self.place = {p: make_pill(PLACE[p], 44, fill=(14, 60, 38) if p != 1 else (179, 32, 42)) for p in (1, 2, 3)}
        self.ed_small = text_spr("Gala de la Solidarité · 1re édition", FONT_OS, 40, 400, CREAM)
        self.pod_names = {p: text_spr(TEAMS[p], FONT_OS, 48, 600, GOLD_L if p == 1 else CREAM) for p in (1, 2, 3)}
        self.end_bravo = text_spr("Bravo à tous", FONT_PF, 100, 700, CREAM)
        self.end_bravo2 = text_spr("les participants !", FONT_PF, 100, 700, gold=True, glow=4)
        self.end_name = text_spr("EMERGENCE SOCIAL COMMUNITY", FONT_OS, 50, 600, GOLD_L)
        self.end_site = text_spr(SITE, FONT_OS, 40, 400, CREAM)
        self.end_mail = text_spr(R.EMAIL, FONT_OS, 40, 400, CREAM)
        self.end_rdv = text_spr("Rendez-vous pour la prochaine édition", FONT_OS, 44, 500, CREAM)

    # -------------------------------------------------------------
    def frame(self, t):
        f = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        if t < 4.6:
            self.s_intro(f, t)
        elif t < 13.0:
            self.s_photos(f, t)
        elif t < 28.0:
            self.s_rank(f, t)
        elif t < 32.5:
            self.s_podium(f, t - 28.0)
        elif t < 37.0:
            self.s_merci(f, t - 32.5)
        else:
            self.s_end(f, t - 37.0)
        f.alpha_composite(self.vign)
        # fondu au noir initial/final
        k = max(clamp(1 - t / 0.4), clamp((t - (DUR - 0.8)) / 0.8))
        if k > 0:
            f.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * k))))
        return f

    def s_intro(self, f, t):
        f.alpha_composite(self.intro_bg)
        f.alpha_composite(Image.new("RGBA", (W, H), (6, 22, 14, 120)))
        a_out = clamp((4.6 - t) / 0.35)
        paste(f, self.logo, W / 2, 480, ease_back(ramp(t, 0.2, 0.8)), a_out)
        paste(f, self.t_tournoi, W / 2, 720, 1, ramp(t, 0.8, 1.2) * a_out)
        paste(f, self.t_gala, W / 2 - 60 * (1 - ease_out(ramp(t, 1.0, 1.6))), 830, 1, ramp(t, 1.0, 1.5) * a_out)
        paste(f, self.t_soli, W / 2, 970, 0.8 + 0.2 * ease_back(ramp(t, 1.3, 2.0)), ramp(t, 1.3, 1.7) * a_out)
        paste(f, self.t_ed, W / 2, 1120, ease_back(ramp(t, 2.0, 2.5)), a_out)
        paste(f, self.t_lieu1, W / 2, 1270, 1, ramp(t, 2.5, 2.9) * a_out)
        paste(f, self.t_lieu2, W / 2, 1350, 1, ramp(t, 2.7, 3.1) * a_out)

    def s_photos(self, f, t):
        # 4.6-7.4 photo 2 / 7.4-10.2 photo 3 / 10.2-13.0 photo 7
        seq = [(4.6, 7.4, 2, "orga", (1, 0)), (7.4, 10.2, 3, "lieu", (-1, 0)), (10.2, 13.0, 7, "palm", (1, 1))]
        for a, b, idx, cap, pan in seq:
            if a <= t < b:
                p = (t - a) / (b - a)
                ph = self.ph[idx]
                f.alpha_composite(ph.bg)
                # entrée : glisse depuis le bas
                e = ease_out(ramp(t, a, a + 0.45))
                ph.draw(f, p, cy=880 + 160 * (1 - e), pan=pan, alpha=1.0)
                ca = window(t, a + 0.35, b - 0.1, 0.3, 0.25)
                paste(f, self.cap[cap], W / 2, 1500 + 30 * (1 - ease_out(ramp(t, a + 0.35, a + 0.7))), 1, ca)
                paste(f, self.logo_s, W - 110, 140, 1, 1)
                # flash de transition
                fl = clamp(1 - (t - a) / 0.18) if a > 4.6 else 0
                if fl > 0:
                    f.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(200 * fl))))

    def s_rank(self, f, t):
        blocks = [(13.0, 17.8, 3), (17.8, 22.6, 2), (22.6, 28.0, 1)]
        for a, b, place in blocks:
            if a <= t < b:
                lt = t - a
                f.alpha_composite(self.green)
                rays = self.rays[place].rotate(lt * 8, resample=Image.BILINEAR)
                paste(f, rays, W / 2, 760, 1, ramp(lt, 0.1, 0.6))
                paste(f, self.t_palm, W / 2, 250, 1, 0.85)
                paste(f, self.ed_small, W / 2, 340, 1, 0.8)
                self.conf[place].draw(f, lt - 0.55)
                paste(f, self.medal[place], W / 2, 760, ease_back(ramp(lt, 0.25, 0.8)) * (1.0 + 0.02 * math.sin(lt * 3)), 1)
                paste(f, self.place[place], W / 2, 1110, ease_back(ramp(lt, 0.8, 1.2)), 1)
                ts = 0.75 + 0.25 * ease_back(ramp(lt, 1.1, 1.6))
                paste(f, self.team[place], W / 2, 1260, ts, ramp(lt, 1.1, 1.4))
                paste(f, self.logo_s, W - 110, 140, 1, 1)
                fl = clamp(1 - lt / 0.25)
                if fl > 0:
                    f.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(220 * fl))))

    def s_podium(self, f, lt):
        f.alpha_composite(self.green)
        paste(f, self.rays[1].rotate(lt * 6, resample=Image.BILINEAR), W / 2, 900, 1.1, 0.8)
        paste(f, self.t_palm, W / 2, 250, 1, 1)
        paste(f, self.ed_small, W / 2, 340, 1, 0.85)
        # le podium monte
        e = ease_out(ramp(lt, 0.0, 0.7))
        paste(f, self.podium, W / 2, 1050 + 300 * (1 - e), 1, e)
        # médailles et noms : 3, 2, 1
        for i, (place, x, h) in enumerate([(3, 330, 220), (2, -330, 300), (1, 0, 420)]):
            st = 0.6 + i * 0.45
            sc = ease_back(ramp(lt, st, st + 0.45))
            ytop = 1050 + 450 - h  # haut de la marche (podium centré à 1050, base à +430)
            paste(f, self.medal[place], W / 2 + x, ytop - 160 - 20, 0.42 * sc, 1)
            paste(f, self.pod_names[place], W / 2 + x, 1560, 1, ramp(lt, st + 0.2, st + 0.5))
        self.conf_pod.draw(f, lt - 1.6)
        paste(f, self.cap["bravo"], W / 2, 1700, 1, window(lt, 2.0, 4.5, 0.3, 0.2))

    def s_merci(self, f, lt):
        seq = [(0.0, 1.5, 5), (1.5, 3.0, 6), (3.0, 4.5, 4)]
        for a, b, idx in seq:
            if a <= lt < b:
                ph = self.ph[idx]
                f.alpha_composite(ph.bg)
                cy = 860 if idx != 4 else 820
                ph.draw(f, (lt - a) / (b - a) * 0.6 + 0.2, cy=cy, pan=(0, 0))
                fl = clamp(1 - (lt - a) / 0.15)
                if fl > 0:
                    f.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(180 * fl))))
        paste(f, self.cap["merci"], W / 2, 1640, 1, window(lt, 0.2, 4.5, 0.3, 0.2))
        paste(f, self.logo_s, W - 110, 140, 1, 1)

    def s_end(self, f, lt):
        f.alpha_composite(self.green)
        paste(f, self.rays[1].rotate(lt * 5, resample=Image.BILINEAR), W / 2, 560, 1, 0.6)
        paste(f, self.logo, W / 2, 560, ease_back(ramp(lt, 0.0, 0.5)), 1)
        paste(f, self.end_bravo, W / 2, 860, 1, ramp(lt, 0.4, 0.8))
        paste(f, self.end_bravo2, W / 2, 980, 0.9 + 0.1 * ease_back(ramp(lt, 0.6, 1.1)), ramp(lt, 0.6, 0.9))
        paste(f, self.end_rdv, W / 2, 1130, 1, ramp(lt, 1.1, 1.5))
        paste(f, self.end_name, W / 2, 1400, 1, ramp(lt, 1.4, 1.8))
        paste(f, self.end_site, W / 2, 1480, 1, ramp(lt, 1.6, 2.0))
        paste(f, self.end_mail, W / 2, 1545, 1, ramp(lt, 1.7, 2.1))


# ------------------------------------------------------------------ musique
SR = R.SR


def kick():
    n = int(SR * 0.35)
    t = np.arange(n) / SR
    ph = 2 * np.pi * np.cumsum(50 + 110 * np.exp(-t * 30)) / SR
    return np.sin(ph) * np.exp(-t * 9) * 0.9


def snare(seed):
    n = int(SR * 0.22)
    t = np.arange(n) / SR
    nz = R.highpass(R.noise(n, seed)) * np.exp(-t * 18) * 0.5
    return nz + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25) * 0.35


def clap(seed):
    n = int(SR * 0.2)
    t = np.arange(n) / SR
    env = np.exp(-t * 22) + 0.6 * np.exp(-np.maximum(0, t - 0.012) * 40) * (t > 0.012)
    return R.highpass(R.noise(n, seed)) * env * 0.35


def hat(seed, open_=False):
    n = int(SR * (0.25 if open_ else 0.06))
    t = np.arange(n) / SR
    return R.highpass(R.highpass(R.noise(n, seed))) * np.exp(-t * (10 if open_ else 60)) * 0.16


def saw(m, dur, vel, cutoff=10):
    n = int(SR * dur)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for k in range(1, 9):
        s += np.sin(2 * np.pi * R.mtof(m) * k * t) / k * (0.75 ** k)
    env = np.minimum(1, t / 0.01) * np.exp(-t * 3.0)
    return R.lowpass(s, cutoff) * env * vel


def crash(seed):
    n = int(SR * 2.2)
    t = np.arange(n) / SR
    return R.highpass(R.noise(n, seed)) * np.exp(-t * 2.2) * 0.3


def boom():
    n = int(SR * 1.2)
    t = np.arange(n) / SR
    ph = 2 * np.pi * np.cumsum(35 + 60 * np.exp(-t * 8)) / SR
    return np.sin(ph) * np.exp(-t * 3) * 0.9


def riser(dur, seed):
    n = int(SR * dur)
    t = np.arange(n) / SR
    env = (t / dur) ** 2
    nz = R.noise(n, seed)
    out = np.zeros(n)
    # balayage : on mélange un bruit grave puis aigu
    lo = R.lowpass(nz, 30)
    hi = R.highpass(nz)
    out = lo * (1 - t / dur) + hi * (t / dur)
    return out * env * 0.35


def make_music():
    n = int(SR * (DUR + 1))
    buf = np.zeros((n, 2))
    bpm = 118
    beat = 60 / bpm
    bar = beat * 4
    # Do majeur : C – G – Am – F
    prog = [(48, [60, 64, 67]), (43, [59, 62, 67]), (45, [60, 64, 69]), (41, [60, 65, 69])]
    nbar = int(DUR / bar) + 1
    for b in range(nbar):
        t0 = b * bar
        root, ch = prog[b % 4]
        intro = t0 < 2 * bar  # intro plus légère
        for q in range(4):
            tb = t0 + q * beat
            if tb > DUR - 1.0:
                break
            if not intro:
                R.add(buf, kick(), tb)
            if q in (1, 3):
                R.add(buf, clap(b * 4 + q) if not intro else snare(b * 4 + q) * 0.4, tb, pan=0.1)
            for e in range(2):
                R.add(buf, hat(b * 8 + q * 2 + e, open_=(e == 1 and q == 3)), tb + e * beat / 2,
                      pan=-0.3 if e else 0.3)
            # basse en croches
            for e in range(2):
                R.add(buf, saw(root - 12 + (12 if e and q % 2 else 0), beat / 2 * 0.9, 0.22, 14), tb + e * beat / 2)
        # accords « cuivres » syncopés
        if not intro:
            for off in (0, 1.5, 2.5):
                tb = t0 + off * beat
                if tb > DUR - 1.0:
                    continue
                for j, m in enumerate(ch):
                    R.add(buf, saw(m, beat * 0.8, 0.07, 6), tb, pan=(j - 1) * 0.5)
        else:
            for j, m in enumerate(ch):
                R.add(buf, R.tone(m + 12, bar, 0.06, 1.0), t0, pan=(j - 1) * 0.5)
    # effets : intro, transitions, révélations du palmarès
    R.add(buf, crash(1), 0.2)
    R.add(buf, boom(), 0.2)
    for at in (7.4, 10.2):
        R.add(buf, R.lowpass(R.noise(int(SR * 0.5), int(at)), 16) * np.sin(np.pi * np.arange(int(SR * 0.5)) / int(SR * 0.5)) ** 2 * 0.4, at - 0.25)
    for at, place in ((13.0, 3), (17.8, 2), (22.6, 1)):
        R.add(buf, riser(1.6, int(at * 10)), at - 1.6)
        R.add(buf, boom(), at)
        R.add(buf, crash(int(at)), at)
        # petite fanfare
        notes = {3: [72, 76, 79], 2: [72, 76, 79, 84], 1: [72, 76, 79, 84, 88, 91]}[place]
        for i, m in enumerate(notes):
            R.add(buf, saw(m, 0.6, 0.09, 4), at + 0.25 + i * 0.12, pan=(i % 2 - 0.5) * 0.6)
            R.add(buf, R.glock(m + 12, 0.05), at + 0.25 + i * 0.12)
    for i in range(3):  # podium : 3 « pops »
        R.add(buf, R.glock(84 + 3 * i, 0.12), 28.6 + i * 0.45)
    R.add(buf, crash(77), 29.6)
    R.add(buf, boom(), 37.0)
    R.add(buf, crash(78), 37.0)
    # final : accord tenu
    for j, m in enumerate([60, 64, 67, 72]):
        R.add(buf, R.tone(m, 3.5, 0.08, 0.6), 37.0, pan=(j - 1.5) * 0.3)
    # réverbération légère
    irn = int(SR * 1.2)
    ir_t = np.arange(irn) / SR
    out = np.zeros_like(buf)
    nfft = 1 << int(math.ceil(math.log2(n + irn)))
    for c in range(2):
        ir = R.noise(irn, 200 + c) * np.exp(-ir_t * 5)
        ir /= np.sqrt(np.sum(ir ** 2))
        wet = np.fft.irfft(np.fft.rfft(buf[:, c], nfft) * np.fft.rfft(ir, nfft), nfft)[:n]
        out[:, c] = buf[:, c] + 0.18 * wet
    end_i = int(SR * DUR)
    fade = int(SR * 1.5)
    out = out[:end_i]
    out[end_i - fade:] *= np.linspace(1, 0, fade)[:, None]
    out /= max(1e-6, np.abs(out).max()) / 0.89
    return out


# ------------------------------------------------------------------ rendu
def main():
    os.makedirs(OUT, exist_ok=True)
    g = Gala()
    if "--stills" in sys.argv:
        times = [1.0, 3.3, 6.0, 9.0, 11.5, 15.0, 19.8, 25.0, 31.0, 33.5, 36.0, 39.5]
        th = [g.frame(t).convert("RGB").resize((W // 4, H // 4), Image.LANCZOS) for t in times]
        sheet = Image.new("RGB", (W // 4 * 6, H // 4 * 2))
        for i, im in enumerate(th):
            sheet.paste(im, ((i % 6) * W // 4, (i // 6) * H // 4))
        p = os.path.join(HERE, "controle.jpg")
        sheet.save(p, quality=85)
        print("stills ->", p)
        return
    wav = os.path.join(OUT, ".gala.wav")
    R.write_wav(wav, make_music())
    out = os.path.join(OUT, "ESC_Gala-Solidarite_1re-edition_Palmares.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
           "-metadata", "title=Gala de la Solidarité – 1re édition – Palmarès (E.S.C.)", "-t", str(DUR), out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(DUR * FPS)):
        proc.stdin.write(g.frame(i / FPS).convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
    os.remove(wav)
    print("video ->", out)


if __name__ == "__main__":
    main()
