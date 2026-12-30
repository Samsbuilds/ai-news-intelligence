"""Enlève des articles ce qui n'est pas de l'information : boutons, abonnements, partages, crédits."""
import re

PARASITE = re.compile(
    r"être connecté|connectez-vous|se connecter|créer? (?:un|mon|votre) compte|sauvegarder (?:un|cet) article|abonn(?:ez-vous|és? à|ement)|"
    r"réservé aux abonnés|déjà abonné|newsletter|cookies?\b|inscri(?:vez|ption)|javascript|"
    r"partager (?:sur|cet|l.article)|pinterest|whatsapp|copier le lien|lire aussi|à lire aussi|voir aussi|"
    r"cliquez|tous droits réservés|crédits? photo|temps de lecture|dernière mise à jour|mis à jour le|"
    r"^publiée? le|^par .{3,40} le \d|suivez-nous|téléchargez l.application|sign up|subscribe|log ?in\b|all rights reserved",
    re.I)
ABREVIATION = re.compile(r"(?:\b(?:M|MM|Mme|Mlle|Dr|Pr|Me|St|vs|env|cf|art|[A-Z])\.)$")


def nettoyer(texte: str) -> str:
    """Retire les lignes parasites d'une page. Une longue ligne est gardée : le tri se fait ensuite phrase par phrase."""
    return "\n".join(x for x in texte.split("\n") if len(x) > 220 or not PARASITE.search(x))


def phrases_utiles(article: dict) -> list[str]:
    """Phrases complètes et informatives d'un article, sans doublons."""
    gardees, vues, coupee = [], set(), False
    for bloc in (article.get("summary") or "", *(article.get("content") or "").split("\n")):
        for p in re.split(r"(?<=[.!?…])\s+", re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", bloc)).strip()):
            suite, coupee = coupee, bool(ABREVIATION.search(p))
            cle = re.sub(r"\W+", "", p.lower())[:60]
            if (suite or coupee or not 40 <= len(p) <= 330 or p[0].islower() or cle in vues or PARASITE.search(p)
                    or cle.startswith(re.sub(r"\W+", "", article["title"].lower())[:60])):
                continue
            vues.add(cle)
            gardees.append(p if re.search(r"[.!?…]$", p) else p + ".")
        coupee = False
    return gardees
