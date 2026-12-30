"""Enlève des articles ce qui n'est pas de l'information : boutons, abonnements, partages, crédits."""
import re

PARASITE = re.compile(
    r"être connecté|connectez-vous|se connecter|créer? (?:un|mon|votre) compte|sauvegarder (?:un|cet) article|abonn(?:ez-vous|és? à|ement)|"
    r"réservé aux abonnés|déjà abonné|newsletter|cookies?\b|inscri(?:vez|ption)|javascript|"
    r"partager (?:sur|cet|l.article)|pinterest|whatsapp|copier le lien|lire aussi|à lire aussi|voir aussi|"
    r"toute l.actu|retrouvez (?:tou|ici|notre|nos)|cliquez|tous droits réservés|crédits? photo|temps de lecture|dernière mise à jour|mis à jour le|"
    r"^publiée? le|^par .{3,40} le \d|suivez-nous|téléchargez l.application|ne manquez (?:rien|pas)|sign up|subscribe|log ?in\b|all rights reserved",
    re.I)
# Adresses, horaires, téléphones et légendes de réseaux sociaux : exacts, mais ce n'est pas une information à publier
PRATIQUE = re.compile(
    r"(?:\d{1,2}\s?h\s?\d{0,2}\b.*){3}|\+?\d{2}(?:[ .]?\d){8,}|\b(?:0\d(?:[ .]\d\d){4})\b|"
    r"voir cette publication|une publication partagée|instagram|tiktok|\bhoraires\b|site web|itinéraire|"
    r"\b\d{1,3}(?: bis| ter)?,? (?:rue|avenue|boulevard|place|quai|allée) |@\w+|https?:|www\.|(?:\s[-–•|]\s.*){4}", re.I)
COUPEE = re.compile(r"(?:\.\.\.|…|\[…\]|\[\.\.\.\])\s*$")
ABREVIATION = re.compile(r"(?:\b(?:M|MM|Mme|Mlle|Dr|Pr|Me|St|vs|env|cf|art|[A-Z])\.)$")


def nettoyer(texte: str) -> str:
    """Retire les lignes parasites d'une page. Une longue ligne est gardée : le tri se fait ensuite phrase par phrase."""
    return "\n".join(x for x in texte.split("\n") if len(x) > 220 or not PARASITE.search(x))


def phrases_utiles(article: dict) -> list[str]:
    """Phrases complètes et informatives d'un article, sans doublons ni passages pratiques."""
    titre = re.sub(r"\s+", " ", article["title"]).strip()
    gardees, vues, coupee = [], set(), False
    for bloc in (article.get("summary") or "", *(article.get("content") or "").split("\n")):
        for p in re.split(r"(?<=[.!?…])\s+", re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", bloc)).strip()):
            if p.lower().startswith(titre.lower()):  # le titre collé devant la première phrase
                p = p[len(titre):].lstrip(" .:–-")
            if not p:
                continue
            suite, coupee = coupee, bool(ABREVIATION.search(p))
            cle = re.sub(r"\W+", "", p.lower())[:60]
            if (suite or coupee or not 40 <= len(p) <= 330 or p[0].islower() or cle in vues or PARASITE.search(p) or PRATIQUE.search(p) or COUPEE.search(p)
                    or cle.startswith(re.sub(r"\W+", "", article["title"].lower())[:60])):
                continue
            vues.add(cle)
            gardees.append(p if re.search(r"[.!?…]$", p) else p + ".")
        coupee = False
    return gardees
