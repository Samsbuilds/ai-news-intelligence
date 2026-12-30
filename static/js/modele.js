// Notre mini-Transformer, exécuté dans le navigateur. Mêmes calculs que labo/modele.py,
// avec les poids appris par labo/entrainer.py (static/labo/modele.json).
const octets = b64 => Uint8Array.from(atob(b64), c => c.charCodeAt(0));

function matrice({ forme: [l, c], echelles, q }) {
  const e = new Float32Array(octets(echelles).buffer), n = new Int8Array(octets(q).buffer), m = new Float32Array(l * c);
  for (let i = 0; i < l; i++) for (let j = 0; j < c; j++) m[i * c + j] = n[i * c + j] * e[i];
  return { l, c, m };
}
function produit(W, x) { // y = W x
  const y = new Float32Array(W.l);
  for (let i = 0, k = 0; i < W.l; i++) {
    let s = 0;
    for (let j = 0; j < W.c; j++, k++) s += W.m[k] * x[j];
    y[i] = s;
  }
  return y;
}
function rms(x, w) {
  let s = 0;
  for (const a of x) s += a * a;
  s = 1 / Math.sqrt(s / x.length + 1e-6);
  return x.map((a, i) => a * s * w.m[i]);
}
export function softmax(x, t = 1) {
  const max = Math.max(...x), e = Array.from(x, a => Math.exp((a - max) / t)), s = e.reduce((a, b) => a + b, 0);
  return e.map(a => a / s);
}
// RoPE : chaque paire (x1, x2) tourne d'un angle qui dépend de la position
export function tourner(v, pos) {
  const r = new Float32Array(v.length);
  for (let i = 0; i < v.length; i += 2) {
    const a = pos * 10000 ** (-i / v.length), c = Math.cos(a), s = Math.sin(a);
    r[i] = v[i] * c - v[i + 1] * s;
    r[i + 1] = v[i] * s + v[i + 1] * c;
  }
  return r;
}

export class MiniGPT {
  constructor(d) {
    Object.assign(this, d.reglages);
    this.infos = d;
    this.vocab = d.vocab;
    this.numero = new Map(d.vocab.map((m, i) => [m, i]));
    this.rang = new Map(d.fusions.map(([a, b], i) => [`${a}\u0001${b}`, i]));
    const p = Object.fromEntries(Object.entries(d.poids).map(([k, v]) => [k, matrice(v)]));
    this.table = p.table;
    this.norme = p.norme;
    const couche = (i, avecLora) => {
      const c = Object.fromEntries(['n1', 'n2', 'q', 'k', 'v', 'o', 'monte', 'descend'].map(n => [n, p[`${i}.${n}`]]));
      if (avecLora) for (const n of ['q', 'v', 'o']) { // W + B·A
        const A = matrice(d.lora[`${i}.${n}.A`]), B = matrice(d.lora[`${i}.${n}.B`]), W = c[n], m = Float32Array.from(W.m);
        for (let l = 0; l < W.l; l++) for (let r = 0; r < A.l; r++) {
          const f = B.m[l * B.c + r] * d.reglages.echelle_lora;
          for (let j = 0; j < W.c; j++) m[l * W.c + j] += f * A.m[r * A.c + j];
        }
        c[n] = { ...W, m };
      }
      return c;
    };
    const n = Array.from({ length: this.couches }, (_, i) => i);
    this.versions = { base: n.map(i => couche(i, false)), lora: n.map(i => couche(i, true)) };
  }

  // ---------- Tokenisation BPE (labo/bpe.py) ----------
  decouper(texte, nbFusions = Infinity) {
    const propre = texte.replace(/’/g, "'").replace(/[«»]/g, '"').replace(/\s+/g, ' ');
    return (propre.match(/ ?[\p{L}\p{N}_]+| ?[^\p{L}\p{N}_\s]+|\s/gu) || []).flatMap(mot => {
      const d = [...mot];
      for (;;) {
        let mieux = nbFusions, i = -1;
        for (let k = 0; k + 1 < d.length; k++) { const r = this.rang.get(`${d[k]}\u0001${d[k + 1]}`); if (r < mieux) { mieux = r; i = k; } }
        if (i < 0) return d;
        d.splice(i, 2, d[i] + d[i + 1]);
      }
    });
  }
  coder(texte) { return this.decouper(texte).map(m => this.numero.get(m) ?? 1); }

  // ---------- Calcul d'un token de plus, en gardant les clés et valeurs déjà calculées ----------
  nouveau(version = 'base') { return { version, t: 0, K: this.versions.base.map(() => []), V: this.versions.base.map(() => []), attention: [] }; }
  avancer(etat, id) {
    const { d, tetes } = this, dt = d / tetes, pos = etat.t++;
    let x = this.table.m.slice(id * d, id * d + d);
    const att = [];
    this.versions[etat.version].forEach((c, n) => {
      const h = rms(x, c.n1), q = produit(c.q, h), k = produit(c.k, h), v = produit(c.v, h), sortie = new Float32Array(d);
      const kr = new Float32Array(d), qr = new Float32Array(d);
      for (let a = 0; a < tetes; a++) {
        kr.set(tourner(k.subarray(a * dt, a * dt + dt), pos), a * dt);
        qr.set(tourner(q.subarray(a * dt, a * dt + dt), pos), a * dt);
      }
      etat.K[n].push(kr);
      etat.V[n].push(v);
      att.push(Array.from({ length: tetes }, (_, a) => {
        const scores = etat.K[n].map(cle => { let s = 0; for (let j = a * dt; j < a * dt + dt; j++) s += qr[j] * cle[j]; return s / Math.sqrt(dt); });
        const poids = softmax(scores);
        poids.forEach((w, t) => { const val = etat.V[n][t]; for (let j = a * dt; j < a * dt + dt; j++) sortie[j] += w * val[j]; });
        return poids;
      }));
      const o = produit(c.o, sortie);
      x = x.map((a, i) => a + o[i]);
      const m = produit(c.monte, rms(x, c.n2)).map(a => 0.5 * a * (1 + Math.tanh(Math.sqrt(2 / Math.PI) * (a + 0.044715 * a ** 3))));
      const r = produit(c.descend, m);
      x = x.map((a, i) => a + r[i]);
    });
    etat.attention.push(att); // attention[position][couche][tête] = poids vers chaque token précédent
    return produit(this.table, rms(x, this.norme)); // un score par mot du vocabulaire
  }
  lire(ids, version) {
    const etat = this.nouveau(version);
    let logits;
    for (const id of ids.slice(-(this.contexte - 1))) logits = this.avancer(etat, id);
    return { etat, logits };
  }

  // Probabilités du prochain token après température et top-p (les autres sont mises à zéro)
  choix(logits, temperature, topP) {
    const p = softmax(logits, temperature), ordre = p.map((x, i) => [x, i]).sort((a, b) => b[0] - a[0]);
    let cumul = 0;
    return ordre.map(([x, i]) => { const garde = cumul < topP; cumul += x; return { id: i, p: x, garde }; });
  }
  tirer(choix, hasard = Math.random()) {
    const gardes = choix.filter(c => c.garde), total = gardes.reduce((s, c) => s + c.p, 0);
    let r = hasard * total;
    for (const c of gardes) { r -= c.p; if (r <= 0) return c.id; }
    return gardes[0].id;
  }

  voisins(id, k = 8) {
    const { d } = this, e = i => this.table.m.subarray(i * d, i * d + d), v = e(id), nv = Math.hypot(...v), r = [];
    for (let i = 2; i < this.vocab.length; i++) {
      if (i === id) continue;
      const w = e(i);
      let s = 0;
      for (let j = 0; j < d; j++) s += v[j] * w[j];
      r.push([s / (nv * Math.hypot(...w) || 1), i]);
    }
    return r.sort((a, b) => b[0] - a[0]).slice(0, k);
  }
  vecteur(id) { return this.table.m.slice(id * this.d, id * this.d + this.d); }
}
