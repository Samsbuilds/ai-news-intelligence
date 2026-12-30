"""Mini-Transformer (type GPT) codé par nous : attention multi-têtes, RoPE, connexions résiduelles."""
import torch
import torch.nn as nn
import torch.nn.functional as F


def rope(x, cos, sin):
    """Rotary Position Embedding : on fait tourner chaque paire (x1, x2) d'un angle lié à la position."""
    x1, x2 = x[..., 0::2], x[..., 1::2]
    return torch.stack((x1 * cos - x2 * sin, x1 * sin + x2 * cos), -1).flatten(-2)


class LoRA(nn.Module):
    """Couche gelée W, plus une petite correction apprise B·A de rang r."""

    def __init__(self, base, r=8, alpha=16):
        super().__init__()
        self.base, self.echelle = base, alpha / r
        self.A = nn.Parameter(torch.randn(r, base.in_features) * 0.02)
        self.B = nn.Parameter(torch.zeros(base.out_features, r))

    def forward(self, x):
        return self.base(x) + (x @ self.A.T @ self.B.T) * self.echelle


class Bloc(nn.Module):
    def __init__(self, d, tetes, dropout):
        super().__init__()
        self.tetes, self.dropout = tetes, dropout
        self.n1, self.n2 = nn.RMSNorm(d, eps=1e-6), nn.RMSNorm(d, eps=1e-6)
        self.q, self.k, self.v, self.o = (nn.Linear(d, d, bias=False) for _ in range(4))
        self.monte, self.descend = nn.Linear(d, 4 * d, bias=False), nn.Linear(4 * d, d, bias=False)

    def forward(self, x, cos, sin):
        b, t, d = x.shape
        h = self.n1(x)
        q, k, v = (f(h).view(b, t, self.tetes, -1).transpose(1, 2) for f in (self.q, self.k, self.v))
        a = F.scaled_dot_product_attention(rope(q, cos, sin), rope(k, cos, sin), v, is_causal=True,
                                           dropout_p=self.dropout if self.training else 0)
        x = x + F.dropout(self.o(a.transpose(1, 2).reshape(b, t, d)), self.dropout, self.training)
        return x + F.dropout(self.descend(F.gelu(self.monte(self.n2(x)), approximate="tanh")),
                             self.dropout, self.training)


class MiniGPT(nn.Module):
    def __init__(self, vocab, d=192, couches=4, tetes=6, contexte=96, dropout=0.15):
        super().__init__()
        self.reglages = dict(vocab=vocab, d=d, couches=couches, tetes=tetes, contexte=contexte)
        self.table = nn.Embedding(vocab, d)
        self.blocs = nn.ModuleList(Bloc(d, tetes, dropout) for _ in range(couches))
        self.norme = nn.RMSNorm(d, eps=1e-6)
        dt = d // tetes
        angles = torch.outer(torch.arange(contexte).float(), 10000 ** (-torch.arange(0, dt, 2) / dt))
        self.register_buffer("cos", angles.cos(), persistent=False)
        self.register_buffer("sin", angles.sin(), persistent=False)
        for n, p in self.named_parameters():
            if p.dim() == 2:
                nn.init.normal_(p, std=0.02 / (2 * couches) ** 0.5 if n.endswith(("o.weight", "descend.weight")) else 0.02)

    def forward(self, ids, cibles=None):
        t = ids.shape[1]
        x = self.table(ids)
        for b in self.blocs:
            x = b(x, self.cos[:t], self.sin[:t])
        logits = self.norme(x) @ self.table.weight.T  # mêmes poids en entrée et en sortie
        return logits if cibles is None else F.cross_entropy(logits.flatten(0, 1), cibles.flatten())
