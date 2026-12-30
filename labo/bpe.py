"""Tokeniseur BPE (Byte Pair Encoding) écrit à la main.

On part des caractères, puis on fusionne sans cesse la paire la plus fréquente.
Les fusions apprises servent ensuite à découper n'importe quel texte.
"""
import re
from collections import Counter, defaultdict

MOTIF = re.compile(r" ?\w+| ?[^\w\s]+|\s")
FIN, INCONNU = "<fin>", "<?>"


def entrainer(textes, taille, frequence_min=20):
    """Renvoie le vocabulaire (liste de morceaux) et les fusions, dans l'ordre d'apprentissage."""
    mots = Counter(m for t in textes for m in MOTIF.findall(t))
    lettres = Counter()
    for m, n in mots.items():
        for c in m:
            lettres[c] += n
    vocab = [FIN, INCONNU] + sorted(c for c, n in lettres.items() if n >= frequence_min)
    decoupe = {m: list(m) for m in mots}
    paires, ou = Counter(), defaultdict(set)
    for m, d in decoupe.items():
        for p in zip(d, d[1:]):
            paires[p] += mots[m]
            ou[p].add(m)
    fusions = []
    while len(vocab) < taille and paires:
        (a, b), n = max(paires.items(), key=lambda x: (x[1], x[0]))
        if n < 2:
            break
        fusions.append([a, b])
        if a + b not in vocab:
            vocab.append(a + b)
        for m in list(ou[(a, b)]):
            ancien = decoupe[m]
            for p in zip(ancien, ancien[1:]):
                paires[p] -= mots[m]
                ou[p].discard(m)
            nouveau, i = [], 0
            while i < len(ancien):
                if ancien[i:i + 2] == [a, b]:
                    nouveau.append(a + b)
                    i += 2
                else:
                    nouveau.append(ancien[i])
                    i += 1
            decoupe[m] = nouveau
            for p in zip(nouveau, nouveau[1:]):
                paires[p] += mots[m]
                ou[p].add(m)
        del paires[(a, b)]
    return vocab, fusions


class Tokeniseur:
    def __init__(self, vocab, fusions):
        self.vocab, self.fusions = vocab, fusions
        self.numero = {m: i for i, m in enumerate(vocab)}
        self.rang = {tuple(f): i for i, f in enumerate(fusions)}
        self.memo = {}

    def _mot(self, mot):
        if mot not in self.memo:
            d = list(mot)
            while len(d) > 1:
                rang, i = min((self.rang.get(p, 1e9), i) for i, p in enumerate(zip(d, d[1:])))
                if rang == 1e9:
                    break
                d[i:i + 2] = [d[i] + d[i + 1]]
            self.memo[mot] = [self.numero.get(x, 1) for x in d]
        return self.memo[mot]

    def coder(self, texte):
        return [n for m in MOTIF.findall(texte) for n in self._mot(m)]

    def decoder(self, numeros):
        return "".join(self.vocab[n] for n in numeros)
