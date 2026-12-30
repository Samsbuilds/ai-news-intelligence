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
ARABE = re.compile(r"[\u0600-\u06ff]{3}")
ENCRE, GRIS, ROUGE = (22, 20, 18), (95, 91, 85), (194, 45, 18)


def jour_long(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{JOURS[d.weekday()].capitalize()} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def journal_pdf(journal: dict) -> bytes:
    """Met en page le journal, ou un dossier (qui a en plus un titre, un résumé et des articles à lire aussi)."""
    dossier = bool(journal.get("titre"))
    seul = journal.get("seul")  # un article ou une réponse ouverts dans la galaxie
    nom = "AI News Intelligence" if seul else journal.get("titre") or "L'Édition du jour"
    theme = "" if dossier or not journal.get("sujet") else f". Sujet : {journal['sujet']}"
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
    for police, style, fichier in (("Serif", "", "InstrumentSerif.ttf"), ("Sans", "", "InstrumentSans.ttf"),
                                ("Sans", "B", "InstrumentSans-Gras.ttf")):
        pdf.add_font(police, style, os.path.join(POLICES, fichier))
    presentes = []
    for police, chemin in SECOURS:
        if os.path.exists(chemin):
            try:
                pdf.add_font(police, "", chemin)
                presentes.append(police)
            except Exception as e:
                print(f"[pdf] police {police} ignorée : {e}")
    pdf.set_fallback_fonts(presentes, exact_match=False)
    try:
        pdf.set_text_shaping(True)  # nécessaire pour attacher les lettres arabes
    except Exception:
        pass
    pdf.set_title(nom)
    pdf.set_lang("fr")
    pdf.add_page()

    def ecrire(texte, police="Sans", style="", taille=11, couleur=ENCRE, interligne=1.45, **k):
        pdf.set_font(police, style, taille)
        pdf.set_text_color(*couleur)
        if ARABE.search(texte):
            k["align"] = "R"
        pdf.multi_cell(0, taille * 0.3528 * interligne, texte, new_x="LMARGIN", new_y="NEXT", **{"align": "L", **k})

    def filet():
        pdf.set_draw_color(*ENCRE)
        pdf.set_line_width(0.25)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())

    articles = journal["articles"]
    fictif = all("example.com" in s["link"] for a in articles for s in a["sources"])
    ecrire(jour_long(journal["date"]) + theme + (". Articles d'exemple, fictifs" if fictif else ""), taille=9.5, couleur=GRIS)
    pdf.ln(1.5)
    filet()
    pdf.ln(5)
    ecrire(nom, "Serif", taille=46 if len(nom) < 24 else 30, interligne=1, align="C")
    pdf.ln(5)
    filet()
    if dossier:
        pdf.ln(4)
        ecrire(f"Article préparé avec {journal['bilan']}.", taille=9.5, couleur=GRIS)
    if journal.get("bref"):
        pdf.ln(4)
        ecrire("En bref", style="B", taille=9.5, couleur=ROUGE)
        ecrire(journal["bref"], taille=12.5)
    if journal.get("chiffres"):
        pdf.ln(4)
        for x in journal["chiffres"]:
            ecrire(f"{x['nom']} : {x['articles']} articles de {x['journaux']} journaux. Ton : {x['ton']}. Thèmes : {x['themes']}.", taille=11.5)
            pdf.ln(1)
    for a in articles:
        pdf.ln(9)
        if pdf.get_y() > pdf.h - 85:  # pas de titre seul en bas de page
            pdf.add_page()
        ecrire(a["categorie"], style="B", taille=9.5, couleur=ROUGE)
        pdf.ln(1)
        ecrire(a["titre"], "Serif", taille=22, interligne=1.12)
        pdf.ln(3)
        for k, paragraphe in enumerate(a["texte"].split("\n\n")):
            pdf.ln(2.5 * (k > 0))
            ecrire(paragraphe)
        pdf.ln(3)
        for d in a.get("divergences", []):
            ecrire(f"Les journaux ne disent pas la même chose. {d}", taille=10, couleur=ROUGE)
            pdf.ln(2)
        controle = (f"{a['corrections']} correction{'s' * (a['corrections'] > 1)} avant publication" if a["corrections"]
                    else "validé au premier jet")
        if not dossier and not seul:
            sens = f" Dans le sujet : {round(a['coherence'] * 100)} %." if a.get("coherence") is not None else ""
            fidele = f"Fidélité aux sources : {round(a['fidelite'] * 100)} %." if a.get("fidelite") is not None else ""
            ecrire(f"{fidele}{sens} {controle.capitalize()}.".strip(), taille=9, couleur=GRIS)
            pdf.ln(3)
        ecrire("Sources", style="B", taille=9.5)
        for i, s in enumerate(a["sources"], 1):
            lien = s["link"] if re.match(r"https?://", s["link"]) else ""
            ecrire(f"[{i}] {s['title']}. {s['source']}, {s['day'][8:10]}/{s['day'][5:7]}/{s['day'][:4]}", taille=9,
                   couleur=GRIS, link=lien)
    if journal.get("autres"):
        pdf.ln(9)
        ecrire("À lire aussi", "Serif", taille=18, interligne=1.2)
        for s in journal["autres"]:
            ecrire(f"{s['title']}. {s['source']}, {s['day'][8:10]}/{s['day'][5:7]}/{s['day'][:4]}", taille=9, couleur=GRIS,
                   link=s["link"] if re.match(r"https?://", s["link"]) else "")
    if seul:
        return bytes(pdf.output())
    pdf.ln(9)
    filet()
    pdf.ln(3)
    mode = f"Textes rédigés par {journal['mode']}." if journal.get("mode") else \
        "Sans LLM : les phrases sont recopiées des articles cités."
    ecrire(f"Comment {'cet article' if dossier else 'ce journal'} a été fait", style="B", taille=9.5)
    methode = ("Les articles du sujet sont regroupés par actualité, les plus couvertes et les plus récentes d'abord. " + mode
               if dossier else
               "Un rédacteur en chef choisit les sujets, un reporter cherche les articles en mémoire, un rédacteur écrit et un "
               f"vérificateur compare chaque phrase aux sources. {mode} La fidélité est la part des phrases dont les mots "
               "se retrouvent dans les sources.")
    ecrire(f"{methode} Un clic sur une source ouvre l'article.", taille=9, couleur=GRIS)
    return bytes(pdf.output())
