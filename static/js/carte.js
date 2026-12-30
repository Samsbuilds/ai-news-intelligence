// Calcule la galaxie dans le navigateur, pour la page en ligne (même méthode que src/carte.py et
// src/clustering.py). Vecteurs : hachage de n-grammes de lettres, comme le repli sans Transformer.
const VIDES = new Set(('le la les un une des de du et ou à au aux en dans sur pour par avec est sont a ont qui que '
  + 'ce cette ces son sa ses leur leurs il elle ils elles on se ne pas plus d l s n qu c').split(' '));
export const sansAccents = t => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
export const mots = t => (t.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).filter(m => !VIDES.has(m) && m.length > 1)
  .map(m => sansAccents(m).slice(0, 6));

function vecteur(texte, dim = 1024) {
  const v = new Float32Array(dim);
  for (const m of sansAccents(texte).match(/[a-z0-9]+/g) || []) {
    if (VIDES.has(m)) continue;
    const s = ` ${m} `;
    for (let n = 3; n <= 5; n++) for (let i = 0; i + n <= s.length; i++) {
      let x = 2166136261;
      for (let j = i; j < i + n; j++) x = Math.imul(x ^ s.charCodeAt(j), 16777619);
      v[(x >>> 1) % dim] += x & 1 ? 1 : -1;
    }
  }
  const norme = Math.hypot(...v) || 1;
  return v.map(x => x / norme);
}

// t-SNE en 3 dimensions : on cherche des positions dont les voisinages ressemblent à ceux des vecteurs
function tsne(D, n, perplexite) {
  const P = new Float64Array(n * n);
  for (let i = 0; i < n; i++) {
    let bas = 0, haut = Infinity, beta = 1, ligne;
    for (let essai = 0; essai < 40; essai++) {
      let somme = 0, h = 0;
      ligne = Array.from({ length: n }, (_, j) => (j === i ? 0 : Math.exp(-D[i * n + j] * beta)));
      for (const p of ligne) somme += p;
      somme ||= 1e-12;
      for (let j = 0; j < n; j++) { ligne[j] /= somme; if (ligne[j] > 1e-12) h -= ligne[j] * Math.log(ligne[j]); }
      if (h > Math.log(perplexite)) { bas = beta; beta = haut === Infinity ? beta * 2 : (beta + haut) / 2; } else { haut = beta; beta = (beta + bas) / 2; }
    }
    for (let j = 0; j < n; j++) { P[i * n + j] += ligne[j] / (2 * n); P[j * n + i] += ligne[j] / (2 * n); }
  }
  let graine = 7;
  const hasard = () => ((graine = (graine * 16807) % 2147483647) / 2147483647 - 0.5) * 1e-2;
  const Y = Float64Array.from({ length: n * 3 }, hasard), V = new Float64Array(n * 3), G = new Float64Array(n * 3).fill(1);
  const Q = new Float64Array(n * n), pas = Math.max(10, n / 5);
  for (let t = 0; t < 700; t++) {
    const ex = t < 200 ? 12 : 1;
    let somme = 1e-12;
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const q = 1 / (1 + (Y[i * 3] - Y[j * 3]) ** 2 + (Y[i * 3 + 1] - Y[j * 3 + 1]) ** 2 + (Y[i * 3 + 2] - Y[j * 3 + 2]) ** 2);
      Q[i * n + j] = Q[j * n + i] = q;
      somme += 2 * q;
    }
    const grad = new Float64Array(n * 3);
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      if (i === j) continue;
      const q = Q[i * n + j], f = 4 * (ex * P[i * n + j] - q / somme) * q;
      for (let d = 0; d < 3; d++) grad[i * 3 + d] += f * (Y[i * 3 + d] - Y[j * 3 + d]);
    }
    for (let k = 0; k < n * 3; k++) {
      G[k] = Math.max((grad[k] > 0) === (V[k] > 0) ? G[k] * 0.8 : G[k] + 0.2, 0.01);
      V[k] = (t < 200 ? 0.5 : 0.8) * V[k] - pas * G[k] * grad[k];
      Y[k] += V[k];
    }
  }
  return Y;
}

// Clustering hiérarchique, liaison moyenne : on fusionne tant que deux groupes se ressemblent assez
function regrouper(S, n, seuil) {
  let groupes = Array.from({ length: n }, (_, i) => [i]);
  for (;;) {
    let mieux = seuil, paire = null;
    for (let a = 0; a < groupes.length; a++) for (let b = a + 1; b < groupes.length; b++) {
      let s = 0;
      for (const i of groupes[a]) for (const j of groupes[b]) s += S[i * n + j];
      s /= groupes[a].length * groupes[b].length;
      if (s > mieux) { mieux = s; paire = [a, b]; }
    }
    if (!paire) return groupes;
    groupes[paire[0]] = groupes[paire[0]].concat(groupes[paire[1]]);
    groupes.splice(paire[1], 1);
  }
}

export function calculer(articles) {
  const n = articles.length, v = articles.map(a => vecteur(`${a.title}. ${a.summary}`));
  const S = new Float64Array(n * n), D = new Float64Array(n * n);
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    let s = 0;
    for (let k = 0; k < v[i].length; k++) s += v[i][k] * v[j][k];
    // Deux articles trouvés pour la même recherche se rapprochent un peu
    S[i * n + j] = s;
    D[i * n + j] = 1 - s - (articles[i].topic === articles[j].topic ? 0.12 : 0);
  }
  if (n < 5) articles.forEach((a, i) => { a.pos = [(i - (n - 1) / 2) * 26, (i % 2) * 12, 0]; });
  else {
    const Y = tsne(D, n, Math.min(30, Math.max(3, n / 12)));
    const c = [0, 1, 2].map(d => { let s = 0; for (let i = 0; i < n; i++) s += Y[i * 3 + d]; return s / n; });
    const e = c.map((m, d) => { let s = 0; for (let i = 0; i < n; i++) s += (Y[i * 3 + d] - m) ** 2; return Math.sqrt(s / n) || 1; });
    const p = articles.map((_, i) => c.map((m, d) => (Y[i * 3 + d] - m) / e[d]));
    const r = p.map(x => Math.hypot(...x)).sort((a, b) => a - b)[Math.floor(n * 0.95)] || 1;
    articles.forEach((a, i) => { a.pos = p[i].map(x => x * 60 / r); });
  }
  articles.forEach((a, i) => {
    a.voisins = articles.map((b, j) => [b.id, Math.round(S[i * n + j] * 100) / 100, j]).filter(x => x[2] !== i)
      .sort((x, y) => y[1] - x[1]).slice(0, 4).map(x => x.slice(0, 2));
  });
  const evenements = regrouper(S, n, 0.17).map((g, id) => {
    g.forEach(i => { articles[i].groupe = id; });
    const central = g.map(i => [g.reduce((s, j) => s + S[i * n + j], 0), i]).sort((a, b) => b[0] - a[0])[0][1];
    const themes = g.map(i => articles[i].category);
    return { id, titre: articles[central].title, articles: g.map(i => articles[i].id), divergences: [],
      categorie: themes.sort((a, b) => themes.filter(x => x === b).length - themes.filter(x => x === a).length)[0] };
  }).sort((a, b) => b.articles.length - a.articles.length);
  return { articles, evenements };
}
