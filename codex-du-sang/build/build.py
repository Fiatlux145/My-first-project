#!/usr/bin/env python3
"""Construit Le Codex du Sang : PDF mis en page (couverture, sommaire paginé, dos) et DOCX.

Usage : python3 build/build.py   (depuis le dossier codex-du-sang)
"""
import glob, os, re, shutil, subprocess, unicodedata
from bs4 import BeautifulSoup
from pypdf import PdfReader, PdfWriter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
TMP = os.path.join(BUILD, "tmp")
OUT_PDF = os.path.join(ROOT, "LE_CODEX_DU_SANG.pdf")
OUT_DOCX = os.path.join(ROOT, "LE_CODEX_DU_SANG.docx")

TITRE = "Le Codex du Sang"
SOUS_TITRE = ("Traité d'immersion spirituelle, d'astrologie généalogique,<br>"
              "de numérologie vibratoire et de rituels d'activation")
AUTEUR = "FiatluxSpirit"

DOS = """
<p class="lead">LE CODEX DU SANG n'est pas simplement un livre de savoir : c'est un testament vivant
de la mémoire de l'Âme scellée dans la chair.</p>
<p>C'est le guide ultime pour l'initié qui cherche à comprendre son héritage, à purifier sa lignée
et à éveiller sa souveraineté spirituelle. À travers l'alliance de l'Astrologie généalogique,
de la Numérologie vibratoire et des Rituels d'activation sacrés, ce grimoire fournit les clés
pour délier les pactes anciens, soigner les blessures karmiques et activer la force pranique
du Mars alchimique.</p>
<p>Chaque page est une porte ouverte sur le monde invisible, un pas de plus vers la transmutation
du plomb des souffrances héréditaires en l'or d'une conscience libérée.</p>
<p class="fin">Ceci est le dernier traité de la réconciliation. Votre sang s'en souvient.</p>
<p class="sig">FiatluxSpirit</p>
"""


def sh(*cmd):
    subprocess.run(cmd, check=True)


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())


def markdown_files():
    return sorted(glob.glob(os.path.join(ROOT, "texte", "*.md")))


def pandoc_html():
    md = "\n\n".join(open(f, encoding="utf-8").read() for f in markdown_files())
    return subprocess.run(["pandoc", "-f", "markdown", "-t", "html5", "--wrap=none"],
                          input=md, capture_output=True, text=True, check=True).stdout


def enrich(html):
    """Ajoute la structure typographique ; renvoie (html, entrées du sommaire)."""
    soup = BeautifulSoup(html, "html.parser")
    toc = []
    for h in soup.find_all(["h1", "h2"]):
        classes = h.get("class", [])
        text = h.get_text(" ", strip=True)
        if h.name == "h1" and "part" in classes:
            label, _, titre = text.partition(" — ")
            sec = soup.new_tag("section", attrs={"class": "part-page"})
            h.insert_before(sec)
            for cls, content in (("part-label", label),):
                d = soup.new_tag("div", attrs={"class": cls}); d.string = content; sec.append(d)
            o = soup.new_tag("div", attrs={"class": "orn"}); o.string = "✦ ✦ ✦"; sec.append(o)
            h.string = titre
            sec.append(h.extract())
            nxt = sec.find_next_sibling()
            if nxt is not None and "partsub" in (nxt.get("class") or []):
                sec.append(nxt.extract())
            toc.append(("part", f"{label} — {titre}", titre))
        elif h.name == "h1":
            toc.append(("lim", text, text))
        elif h.name == "h2" and text.startswith("Chapitre"):
            label, _, titre = text.partition(" — ")
            h["class"] = classes + ["chapitre"]
            h.clear()
            a = soup.new_tag("span", attrs={"class": "ch-label"}); a.string = label
            b = soup.new_tag("span", attrs={"class": "ch-titre"}); b.string = titre
            h.append(a); h.append(b)
            toc.append(("chap", f"{label} — {titre}", titre))
    for fig in soup.find_all("figure"):
        img = fig.find("img")
        if img is not None and "pleine" in (img.get("class") or []):
            fig["class"] = fig.get("class", []) + ["pleine"]
    return str(soup), toc


def toc_html(toc, pages=None):
    lines = []
    for i, (kind, label, _) in enumerate(toc):
        n = pages[i] if pages else "000"
        lines.append(f'<div class="toc-line {kind}"><span class="t">{label}</span>'
                     f'<span class="dots"></span><span class="n">{n}</span></div>')
    return '<div class="sommaire"><h1>Sommaire</h1>' + "\n".join(lines) + "</div>"


def page_doc(body, extra_head=""):
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>{TITRE}</title><link rel="stylesheet" href="style.css">{extra_head}</head>
<body>{body}</body></html>"""


def title_page():
    return f"""<div class="page-titre"><div class="t1">LE CODEX<br>DU SANG</div>
<div class="orn">✦ ✦ ✦</div><div class="t2">{SOUS_TITRE}</div>
<div class="aut">{AUTEUR}</div></div>"""


def render(html_path, pdf_path, footer):
    sh("node", os.path.join(BUILD, "render.js"), html_path, pdf_path,
       "footer" if footer else "nofooter")


def find_pages(pdf_path, toc, start_page):
    reader = PdfReader(pdf_path)
    texts = []
    for i in range(len(reader.pages)):
        out = subprocess.run(["pdftotext", "-f", str(i + 1), "-l", str(i + 1), pdf_path, "-"],
                             capture_output=True, text=True).stdout
        texts.append(norm(out))
    pages, cur = [], start_page
    for kind, _, titre in toc:
        key = norm(titre)[:28]
        for p in range(cur, len(texts)):
            if key in texts[p]:
                pages.append(p + 1); cur = p; break
        else:
            raise SystemExit(f"Titre introuvable dans le PDF : {titre}")
    return pages


def cover_pages():
    img = lambda n: f"file://{ROOT}/images/{n}"
    css = """<style>@page{size:148mm 210mm;margin:0} html,body{margin:0;padding:0}
.full{width:148mm;height:210mm;overflow:hidden;position:relative;background:#1a0c0a;break-after:page}
.full img{width:100%;height:100%;object-fit:cover;display:block}
.txt{position:absolute;left:19mm;right:19mm;top:111mm;bottom:22mm;padding:3.5mm 5mm;
 background:rgba(25,8,6,.55);border-radius:2mm;color:#ecd9b0;font-family:'EB Garamond',serif;
 font-size:9.2pt;line-height:1.36;text-align:center;display:flex;flex-direction:column;justify-content:center}
.txt p{margin:0 0 2.2mm;text-indent:0;text-align:center;hyphens:manual}
.txt .lead{font-size:9.6pt}.txt .fin{font-style:italic;color:#f3e3bd}
.txt .sig{font-family:'Cinzel',serif;font-size:8.6pt;letter-spacing:.12em;color:#d8b45e;margin:1.5mm 0 0}
</style>"""
    front = page_doc(f'<div class="full"><img src="{img("couverture.jpg")}"></div>', css)
    back = page_doc(f'<div class="full"><img src="{img("dos-fond.jpg")}"><div class="txt">{DOS}</div></div>', css)
    return front, back


def main():
    os.makedirs(TMP, exist_ok=True)
    content, toc = enrich(pandoc_html())
    content = content.replace('src="images/', f'src="file://{ROOT}/images/')

    body_html = os.path.join(BUILD, "livre.html")
    body_pdf = os.path.join(TMP, "corps.pdf")
    # Passe 1 : numéros fictifs pour mesurer la pagination
    open(body_html, "w", encoding="utf-8").write(page_doc(title_page() + toc_html(toc) + content))
    render(body_html, body_pdf, footer=True)
    # le sommaire commence page 2 ; on cherche les titres après lui
    texts_first = [norm(subprocess.run(["pdftotext", "-f", str(i), "-l", str(i), body_pdf, "-"],
                   capture_output=True, text=True).stdout) for i in range(2, 8)]
    toc_pages = sum(1 for t in texts_first if "000" in t)
    pages = find_pages(body_pdf, toc, start_page=1 + toc_pages)
    # Passe 2 : vrais numéros
    open(body_html, "w", encoding="utf-8").write(page_doc(title_page() + toc_html(toc, pages) + content))
    render(body_html, body_pdf, footer=True)
    assert find_pages(body_pdf, toc, start_page=1 + toc_pages) == pages, "pagination instable"

    front, back = cover_pages()
    for name, doc in (("couv", front), ("dos", back)):
        p = os.path.join(BUILD, f"{name}.html")
        open(p, "w", encoding="utf-8").write(doc)
        render(p, os.path.join(TMP, f"{name}.pdf"), footer=False)

    w = PdfWriter()
    for part in ("couv.pdf", "corps.pdf", "dos.pdf"):
        for pg in PdfReader(os.path.join(TMP, part)).pages:
            w.add_page(pg)
    w.add_metadata({"/Title": "Le Codex du Sang", "/Author": AUTEUR})
    with open(OUT_PDF, "wb") as f:
        w.write(f)

    # DOCX éditable
    md_all = os.path.join(TMP, "livre.md")
    with open(md_all, "w", encoding="utf-8") as f:
        f.write(f"---\ntitle: \"Le Codex du Sang\"\nsubtitle: \"Traité d'immersion spirituelle, "
                f"d'astrologie généalogique, de numérologie vibratoire et de rituels d'activation\"\n"
                f"author: \"{AUTEUR}\"\nlang: fr-FR\ntoc-title: \"Sommaire\"\n---\n\n")
        f.write("![](images/couverture.jpg)\n\n")
        f.write("\n\n".join(open(x, encoding="utf-8").read() for x in markdown_files()))
    sh("pandoc", md_all, "-o", OUT_DOCX, "--toc", "--toc-depth=2",
       f"--resource-path={ROOT}", "-f", "markdown")
    shutil.rmtree(TMP)
    print("Pages du corps :", len(PdfReader(OUT_PDF).pages))
    for (k, lab, _), p in zip(toc, pages):
        print(f"  {p:>4}  {lab}")


if __name__ == "__main__":
    main()
