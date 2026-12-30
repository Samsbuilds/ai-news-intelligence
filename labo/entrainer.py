"""Entraîne le mini-Transformer du Labo, puis une adaptation LoRA, et exporte le tout pour le navigateur.

    python labo/entrainer.py                 (environ 20 min sur un processeur, plus rapide sur Google Colab)

Textes d'entraînement : UD French-GSD, Sequoia et PUD (presse, Wikipédia, blogs) et un extrait
d'Europarl (débats du Parlement européen). LoRA : les articles fictifs de data/sample_articles.json.
"""
import argparse
import base64
import io
import json
import math
import os
import random
import re
import sys
import time
import urllib.request
import zipfile

import numpy as np
import torch

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
from bpe import Tokeniseur, entrainer as entrainer_bpe  # noqa: E402
from modele import LoRA, MiniGPT  # noqa: E402

UD = "https://raw.githubusercontent.com/UniversalDependencies/UD_French-{}/master/{}"
SOURCES = [("GSD", "fr_gsd-ud-train.conllu"), ("Sequoia", "fr_sequoia-ud-train.conllu"), ("PUD", "fr_pud-ud-test.conllu")]
EUROPARL = "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/europarl_raw.zip"
AMORCES = ["Le gouvernement", "Les chercheurs", "Une étude", "La ville", "L'intelligence artificielle"]


def telecharger(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def corpus():
    phrases = []
    for nom, fichier in SOURCES:
        texte = telecharger(UD.format(nom, fichier)).decode("utf-8")
        phrases += [ligne[9:].strip() for ligne in texte.splitlines() if ligne.startswith("# text = ")]
    archive = zipfile.ZipFile(io.BytesIO(telecharger(EUROPARL)))
    for f in sorted(n for n in archive.namelist() if "/french/" in n and n.endswith(".fr")):
        for ligne in archive.read(f).decode("utf-8", "ignore").splitlines():
            ligne = re.sub(r"(\b\w{1,2}|[Qq]u|jusqu|lorsqu|puisqu|aujourd) ?' ", r"\1'", ligne.strip())
            ligne = re.sub(r" ([,.)])", r"\1", ligne).replace("( ", "(")
            if 40 < len(ligne) < 300:
                phrases.append(ligne)
    return [normaliser(p) for p in phrases]


def normaliser(t):
    return re.sub(r"\s+", " ", t.replace("’", "'").replace("\xa0", " ").replace("«", '"').replace("»", '"')).strip()


def en_suite(tok, phrases):
    ids = [0]
    for p in phrases:
        ids += tok.coder(p) + [0]
    return torch.tensor(ids)


def lot(suite, n, t, ou):
    i = torch.randint(len(suite) - t - 1, (n,))
    x = torch.stack([suite[j:j + t] for j in i])
    y = torch.stack([suite[j + 1:j + t + 1] for j in i])
    return x.to(ou), y.to(ou)


@torch.no_grad()
def erreur(modele, suite, ou, t=64):
    """Perte moyenne sur des textes jamais vus, lus en entier."""
    modele.eval()
    t = min(t, len(suite) - 1)
    morceaux = [suite[i:i + t + 1] for i in range(0, len(suite) - t, t)][:300]
    pertes = [modele(m[None, :-1].to(ou), m[None, 1:].to(ou)).item() for m in morceaux]
    modele.train()
    return sum(pertes) / len(pertes)


@torch.no_grad()
def ecrire(modele, tok, debut, ou, n=28, temperature=0.8, top_p=0.9):
    modele.eval()
    ids = [0] + tok.coder(debut)
    for _ in range(n):
        p = (modele(torch.tensor([ids[-90:]], device=ou))[0, -1] / temperature).softmax(-1)
        p, i = p.sort(descending=True)
        p[p.cumsum(0) - p > top_p] = 0
        suivant = i[torch.multinomial(p, 1)].item()
        if suivant == 0:
            break
        ids.append(suivant)
    modele.train()
    return tok.decoder(ids[1:])


def boucle(modele, params, train, val, pas, ou, lr, taille_lot, t, nom, minutes=None):
    opt = torch.optim.AdamW(params, lr=lr, betas=(0.9, 0.95), weight_decay=0.1 if minutes else 0.01)
    courbe, meilleur, debut = [], (9e9, None), time.time()
    chaque = max(pas // 24, 1)
    for i in range(pas + 1):
        # Le temps écoulé pilote aussi le pas d'apprentissage : l'entraînement finit toujours proprement
        fait = max(i / pas, (time.time() - debut) / 60 / minutes if minutes else 0)
        if i % chaque == 0 or fait >= 1:
            v = erreur(modele, val, ou)
            courbe.append([i, round(v, 3)])
            print(f"[{nom}] pas {i} validation {v:.3f} ({time.time() - debut:.0f} s)", flush=True)
            if v < meilleur[0]:
                meilleur = (v, {k: x.detach().clone() for k, x in modele.state_dict().items()})
            if fait >= 1:
                break
        for g in opt.param_groups:
            g["lr"] = lr * min(1, (i + 1) / 100) * (0.05 + 0.95 * (1 + math.cos(math.pi * fait)) / 2)
        perte = modele(*lot(train, taille_lot, t, ou))
        opt.zero_grad()
        perte.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
    modele.load_state_dict(meilleur[1])
    return courbe


def compresser(m):
    """Matrice en entiers 8 bits, avec une échelle par ligne (4 fois plus léger)."""
    m = m.detach().cpu().float().numpy()
    echelle = np.abs(m).max(axis=1, keepdims=True) / 127 + 1e-12
    q = np.round(m / echelle).astype(np.int8)
    b64 = lambda x: base64.b64encode(x.tobytes()).decode()  # noqa: E731
    return {"forme": list(m.shape), "echelles": b64(echelle.astype("<f4")), "q": b64(q)}


def charger(modele, poids):
    """L'inverse de compresser() : remet les poids exportés dans le modèle."""
    for nom, m in poids.items():
        q = np.frombuffer(base64.b64decode(m["q"]), np.int8).reshape(m["forme"])
        w = torch.tensor(q * np.frombuffer(base64.b64decode(m["echelles"]), "<f4")[:, None], dtype=torch.float32)
        if "." in nom:
            i, n = nom.split(".")
            cible = getattr(modele.blocs[int(i)], n).weight
        else:
            cible = getattr(modele, nom).weight
        cible.data.copy_(w.reshape(cible.shape))


def principal():
    p = argparse.ArgumentParser()
    p.add_argument("--pas", type=int, default=6000)
    p.add_argument("--minutes", type=float, default=20)
    p.add_argument("--lot", type=int, default=48)
    p.add_argument("--lora-seul", action="store_true", help="garde le modèle de base et refait seulement LoRA")
    a = p.parse_args()
    torch.manual_seed(0)
    random.seed(0)
    ou = "cuda" if torch.cuda.is_available() else "cpu"

    chemin = os.path.join(RACINE, "static", "labo", "modele.json")
    if a.lora_seul:
        with open(chemin, encoding="utf-8") as f:
            sortie = json.load(f)
        tok, modele = Tokeniseur(sortie["vocab"], sortie["fusions"]), MiniGPT(len(sortie["vocab"])).to(ou)
        charger(modele, sortie["poids"])
    else:
        phrases = corpus()
        random.shuffle(phrases)
        coupe = len(phrases) // 50
        vocab, fusions = entrainer_bpe(phrases[coupe:], 2048)
        tok = Tokeniseur(vocab, fusions)
        val, train = en_suite(tok, phrases[:coupe]), en_suite(tok, phrases[coupe:])
        modele = MiniGPT(len(vocab)).to(ou)
        n_params = sum(x.numel() for x in modele.parameters())
        print(f"{len(phrases)} phrases, {len(train)} tokens, vocabulaire {len(vocab)}, {n_params} paramètres, {ou}", flush=True)
        courbe = boucle(modele, list(modele.parameters()), train, val, a.pas, ou, 1.5e-3, a.lot, 64, "base", a.minutes)
        poids = {"table": compresser(modele.table.weight), "norme": compresser(modele.norme.weight[None])}
        for i, b in enumerate(modele.blocs):
            for n in ("n1", "n2"):
                poids[f"{i}.{n}"] = compresser(getattr(b, n).weight[None])
            for n in ("q", "k", "v", "o", "monte", "descend"):
                poids[f"{i}.{n}"] = compresser(getattr(b, n).weight)
        sortie = {
            "reglages": {**modele.reglages, "echelle_lora": 2.0}, "parametres": n_params,
            "phrases": len(phrases), "tokens": len(train), "appareil": ou,
            "vocab": vocab, "fusions": fusions, "poids": poids, "courbe": courbe,
        }
    avant = {d: ecrire(modele, tok, d, ou) for d in AMORCES}

    # LoRA : on gèle tout et on n'apprend que les petites matrices A et B
    with open(os.path.join(RACINE, "data", "sample_articles.json"), encoding="utf-8") as f:
        articles = json.load(f)
    presse = [normaliser(x) for art in articles for x in (art["title"] + ".", art["summary"], art["content"])]
    # 3 textes par article, 4 articles par événement. Validation : 2 événements entiers, jamais montrés
    est_val = [i // 12 % 6 == 5 for i in range(len(presse))]
    l_val = en_suite(tok, [x for x, v in zip(presse, est_val) if v])
    l_train = en_suite(tok, [x for x, v in zip(presse, est_val) if not v])
    for x in modele.parameters():
        x.requires_grad = False
    for b in modele.blocs:
        b.q, b.v, b.o = LoRA(b.q).to(ou), LoRA(b.v).to(ou), LoRA(b.o).to(ou)
    params = [x for x in modele.parameters() if x.requires_grad]
    courbe_lora = boucle(modele, params, l_train, l_val, 300, ou, 3e-3, 16, 48, "lora")
    lora = {f"{i}.{n}.{m}": compresser(getattr(getattr(b, n), m))
            for i, b in enumerate(modele.blocs) for n in ("q", "v", "o") for m in ("A", "B")}
    apres = {d: ecrire(modele, tok, d, ou) for d in AMORCES}
    for d in AMORCES:
        print("AVANT", avant[d], "\nAPRÈS", apres[d], flush=True)

    # Exemple de référence : sert à vérifier que le calcul JavaScript donne les mêmes résultats
    ids = [0] + tok.coder("Le gouvernement a annoncé une nouvelle")
    with torch.no_grad():
        modele.eval()
        avec = modele(torch.tensor([ids], device=ou))[0, -1]
    sortie |= {
        "parametres_lora": sum(x.numel() for x in params), "lora": lora, "courbe_lora": courbe_lora,
        "controle": {"ids": ids, "top_lora": avec.topk(5).indices.tolist(), "logits_lora": [round(x, 2) for x in avec.topk(5).values.tolist()]},
    }
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(sortie, f, ensure_ascii=False)
    print("Écrit :", chemin, os.path.getsize(chemin) // 1024, "Ko")


if __name__ == "__main__":
    principal()
