#!/usr/bin/env python3
"""Construit l'extrait promotionnel : couverture, chapitre 1, sommaire du livre complet, dos.

Usage : python3 build/extrait.py   (depuis le dossier codex-du-sang)
Produit LE_CODEX_DU_SANG_EXTRAIT.pdf et les couvertures en images (dossier promo/).
"""
import os, shutil, subprocess, sys
from pypdf import PdfReader, PdfWriter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as B

OUT_PDF = os.path.join(B.ROOT, "LE_CODEX_DU_SANG_EXTRAIT.pdf")
PROMO = os.path.join(B.ROOT, "promo")


def chapitre_1_md():
    """La page de la Partie I, son introduction et le chapitre 1, jusqu'au chapitre 2."""
    s = open(os.path.join(B.ROOT, "texte", "02_partie1.md"), encoding="utf-8").read()
    return s[: s.index("\n## Chapitre 2 —")]


def md_to_html(md):
    return subprocess.run(["pandoc", "-f", "markdown", "-t", "html5", "--wrap=none"],
                          input=md, capture_output=True, text=True, check=True).stdout


def page_titre_extrait():
    return B.title_page().replace(
        '<div class="aut">',
        '<div class="extrait">Extrait offert<br><span>Chapitre 1</span></div><div class="aut">', 1)


def page_fin(toc_complet):
    """Les neuf parties du livre complet, avec leurs chapitres, sur une seule page."""
    parties = []
    for kind, label, _ in toc_complet:
        if kind == "part":
            parties.append([label, []])
        elif kind == "chap" and parties:
            parties[-1][1].append(int(label.split()[1]))
    lignes = []
    for label, ch in parties:
        num, _, titre = label.partition(" — ")
        rng = f"chapitre {ch[0]}" if len(ch) == 1 else f"chapitres {ch[0]} à {ch[-1]}"
        lignes.append(f'<li><span class="pn">{num}</span><span class="pt">{titre}</span>'
                      f'<span class="pc">{rng}</span></li>')
    return f"""<section class="fin-extrait">
<div class="orn">✦ ✦ ✦</div>
<h1>Fin de l'extrait</h1>
<p class="appel">Vous venez de franchir le premier portail. Le livre complet vous attend :
neuf parties, trente-sept chapitres, les sceaux du zodiaque et des sept planètes,
le Tarot de la Sève illustré de ses vingt et un arcanes, et le grand traité
du Système nerveux et du Sang.</p>
<h2 class="som">Au sommaire du livre complet</h2>
<ul class="parties">{"".join(lignes)}</ul>
<p class="avert">Les enseignements de ce livre relèvent de la tradition ésotérique et spirituelle ;
ils ne constituent en aucun cas un savoir médical et ne remplacent jamais l'avis
d'un professionnel de santé.</p>
</section>"""


CSS_EXTRA = """<style>
.page-titre .extrait{font-family:'Cinzel',serif;color:#7a1218;font-size:12pt;letter-spacing:.18em;
 margin:10mm 0 0;text-transform:uppercase}
.page-titre .extrait span{font-size:9pt;letter-spacing:.12em;color:#8a6d3b}
.fin-extrait{break-before:page;text-align:center;padding-top:6mm}
.fin-extrait .orn{color:#b99c62}
.fin-extrait h1{font-family:'Cinzel',serif;color:#7a1218;font-size:17pt;margin:3mm 0 5mm}
.fin-extrait .appel{text-indent:0;text-align:center;font-style:italic;margin:0 4mm 6mm}
.fin-extrait h2.som{font-family:'Cinzel',serif;color:#7a1218;font-size:10pt;letter-spacing:.08em;
 border:none;margin:0 0 3mm;padding:0}
.fin-extrait h2.som::after{display:none}
.parties{list-style:none;padding:0;margin:0 0 6mm;text-align:left}
.parties li{display:flex;gap:2.5mm;align-items:baseline;padding:1.3mm 0;border-bottom:0.4pt solid #cdbb9a;font-size:9.3pt}
.parties .pn{font-family:'Cinzel',serif;color:#7a1218;font-size:8pt;min-width:17mm}
.parties .pt{flex:1;text-align:left;hyphens:manual}
.fin-extrait h1,.fin-extrait h2.som{text-align:center !important}
.parties .pc{font-style:italic;color:#8a6d3b;font-size:8.4pt;white-space:nowrap}
.fin-extrait .avert{font-size:8.2pt;font-style:italic;text-indent:0;text-align:center;color:#555;margin:0 4mm}
</style>"""


def main():
    os.makedirs(B.TMP, exist_ok=True)
    os.makedirs(PROMO, exist_ok=True)
    # Sommaire du livre complet (titres seulement)
    _, toc_complet = B.enrich(B.pandoc_html())
    content, _ = B.enrich(md_to_html(chapitre_1_md()))
    content = content.replace('src="images/', f'src="file://{B.ROOT}/images/')

    html = os.path.join(B.BUILD, "extrait.html")
    corps = os.path.join(B.TMP, "extrait-corps.pdf")
    open(html, "w", encoding="utf-8").write(
        B.page_doc(page_titre_extrait() + content + page_fin(toc_complet), CSS_EXTRA))
    B.render(html, corps, footer=True)

    front, back = B.cover_pages()
    for name, doc in (("couv", front), ("dos", back)):
        p = os.path.join(B.BUILD, f"{name}.html")
        open(p, "w", encoding="utf-8").write(doc)
        B.render(p, os.path.join(B.TMP, f"{name}.pdf"), footer=False)

    w = PdfWriter()
    for part in ("couv.pdf", "extrait-corps.pdf", "dos.pdf"):
        for pg in PdfReader(os.path.join(B.TMP, part)).pages:
            w.add_page(pg)
    w.add_metadata({"/Title": "Le Codex du Sang — Extrait", "/Author": B.AUTEUR})
    with open(OUT_PDF, "wb") as f:
        w.write(f)

    # Couvertures en images haute définition pour la publicité
    for name, out in (("couv", "couverture"), ("dos", "quatrieme-de-couverture")):
        base = os.path.join(PROMO, out)
        B.sh("pdftoppm", "-png", "-r", "300", "-singlefile",
             os.path.join(B.TMP, f"{name}.pdf"), base)
    shutil.rmtree(B.TMP)
    print("Pages de l'extrait :", len(PdfReader(OUT_PDF).pages))


if __name__ == "__main__":
    main()
