"""Le journal en PDF : une édition à lire, avec ses sources et le travail du vérificateur."""
import os
import re
from datetime import date

import config

JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
POLICES = os.path.join(config.BASE, "data", "polices")
# Alphabets absents de nos polices (arabe, japonais...) : on emprunte celles de l'ordinateur
SECOURS = [("Arial", r"C:\Windows\Fonts\arial.ttf"), ("Gothic", r"C:\Windows\Fonts\msgothic.ttc"),
           ("Malgun", r"C:\Windows\Fonts\malgun.ttf"), ("Symboles", r"C:\Windows\Fonts\seguisym.ttf"),
           ("DejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
           ("ArialMac", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf")]
ENCRE, GRIS, ROUGE = (22, 20, 18), (95, 91, 85), (194, 45, 18)


def jour_long(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{JOURS[d.weekday()].capitalize()} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def journal_pdf(journal: dict) -> bytes:
    from fpdf import FPDF

    class Page(FPDF):
        def footer(self):
            self.set_y(-15)
            self.set_font("Sans", size=8.5)
            self.set_text_color(*GRIS)
            self.cell(0, 6, f"AI News Intelligence, page {self.page_no()} sur {{nb}}", align="C")

    pdf = Page(format="A4")
    pdf.set_margins(22, 20)
    pdf.set_auto_page_break(True, 22)
    for nom, style, fichier in (("Serif", "", "InstrumentSerif.ttf"), ("Sans", "", "InstrumentSans.ttf"),
                                ("Sans", "B", "InstrumentSans-Gras.ttf")):
        pdf.add_font(nom, style, os.path.join(POLICES, fichier))
    presentes = []
    for nom, chemin in SECOURS:
        if os.path.exists(chemin):
            try:
                pdf.add_font(nom, "", chemin)
                presentes.append(nom)
            except Exception as e:
                print(f"[pdf] police {nom} ignorée : {e}")
    pdf.set_fallback_fonts(presentes, exact_match=False)
    try:
        pdf.set_text_shaping(True)  # nécessaire pour attacher les lettres arabes
    except Exception:
        pass
    pdf.set_title("L'Édition du jour")
    pdf.set_lang("fr")
    pdf.add_page()

    def ecrire(texte, police="Sans", style="", taille=11, couleur=ENCRE, interligne=1.45, **k):
        pdf.set_font(police, style, taille)
        pdf.set_text_color(*couleur)
        pdf.multi_cell(0, taille * 0.3528 * interligne, texte, new_x="LMARGIN", new_y="NEXT", **{"align": "L", **k})

    def filet():
        pdf.set_draw_color(*ENCRE)
        pdf.set_line_width(0.25)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())

    articles = journal["articles"]
    fictif = all("example.com" in s["link"] for a in articles for s in a["sources"])
    ecrire(jour_long(journal["date"]) + (". Articles d'exemple, fictifs" if fictif else ""), taille=9.5, couleur=GRIS)
    pdf.ln(1.5)
    filet()
    pdf.ln(5)
    ecrire("L'Édition du jour", "Serif", taille=46, interligne=1, align="C")
    pdf.ln(5)
    filet()
    for a in articles:
        pdf.ln(9)
        if pdf.get_y() > pdf.h - 85:  # pas de titre seul en bas de page
            pdf.add_page()
        ecrire(a["categorie"], style="B", taille=9.5, couleur=ROUGE)
        pdf.ln(1)
        ecrire(a["titre"], "Serif", taille=22, interligne=1.12)
        pdf.ln(3)
        ecrire(a["texte"])
        pdf.ln(3)
        controle = (f"{a['corrections']} correction{'s' * (a['corrections'] > 1)} avant publication" if a["corrections"]
                    else "validé au premier jet")
        ecrire(f"Fidélité aux sources : {round(a['fidelite'] * 100)} %, {controle}.", taille=9, couleur=GRIS)
        pdf.ln(3)
        ecrire("Sources", style="B", taille=9.5)
        for i, s in enumerate(a["sources"], 1):
            lien = s["link"] if re.match(r"https?://", s["link"]) else ""
            ecrire(f"[{i}] {s['title']}. {s['source']}, {s['day'][8:10]}/{s['day'][5:7]}/{s['day'][:4]}", taille=9,
                   couleur=GRIS, link=lien)
    pdf.ln(9)
    filet()
    pdf.ln(3)
    mode = f"Agents pilotés par {journal['mode']}." if journal.get("mode") else \
        "Sans LLM : les phrases sont recopiées des articles cités."
    ecrire("Comment ce journal a été fait", style="B", taille=9.5)
    ecrire("Un rédacteur en chef choisit les sujets, un reporter cherche les articles en mémoire, un rédacteur écrit et un "
           f"vérificateur compare chaque phrase aux sources. {mode} La fidélité est la part des phrases dont les mots "
           "se retrouvent dans les sources. Un clic sur une source ouvre l'article.", taille=9, couleur=GRIS)
    return bytes(pdf.output())
