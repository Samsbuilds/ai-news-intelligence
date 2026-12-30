// Le Labo : chaque notion du cours, calculée en direct par notre mini-Transformer.
import { $, h, pause, virgule } from './outils.js';
import { MiniGPT, tourner } from './modele.js';

const s = (tag, a = {}, ...enfants) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(a)) e.setAttribute(k, v);
  e.append(...enfants);
  return e;
};
const visible = m => m.replace(/ /g, '·');
const curseur = (nom, min, max, pas, valeur, lire, change) => {
  const sortie = h('output', { textContent: lire(valeur) });
  const entree = h('input', { type: 'range', min, max, step: pas, value: valeur, id: `r-${nom}`.replace(/\W+/g, '-') });
  entree.oninput = () => { sortie.textContent = lire(+entree.value); change(+entree.value); };
  return h('label', { className: 'reglage' }, h('span', { textContent: nom }), entree, sortie);
};
const choix = (options, actuel, change) => {
  const g = h('div', { className: 'choix', role: 'group' });
  g.append(...options.map(([v, t]) => {
    const b = h('button', { type: 'button', textContent: t, onclick: () => { for (const x of g.children) x.setAttribute('aria-pressed', x === b); change(v); } });
    b.setAttribute('aria-pressed', v === actuel);
    return b;
  }));
  return g;
};
// Bleu = négatif, sombre = zéro, orange = positif
const divergente = x => { const t = Math.min(Math.abs(x), 1), [r, g, b] = x < 0 ? [84, 160, 255] : [255, 150, 60]; return `rgb(${[r, g, b].map((c, i) => Math.round([30, 28, 26][i] + (c - [30, 28, 26][i]) * t))})`; };
const nombre = n => n.toLocaleString('fr-FR');
const section = (id, titre, texte, ...corps) => {
  const e = h('section', { id: `labo-${id}` }, h('h2', { textContent: titre }), h('p', { className: 'chapo', textContent: texte }), ...corps);
  return e;
};

export async function ouvrirLabo() {
  $('labo').replaceChildren(h('p', { className: 'charge', textContent: 'Chargement du mini-Transformer' }));
  const r = await fetch('labo/modele.json');
  if (!r.ok) throw new Error('Le fichier du modèle est introuvable.');
  const d = await r.json(), M = new MiniGPT(d);
  if (new URLSearchParams(location.search).has('test')) self.MODELE = M; // pour les tests automatiques

  let phrase = "Le gouvernement a présenté une nouvelle loi pour protéger les citoyens", ids = [], lecture;
  const abonnes = [];
  const entree = h('input', { id: 'phrase', value: phrase, maxLength: 160, autocomplete: 'off' });
  entree.oninput = () => { if (entree.value.trim()) { phrase = entree.value; recalculer(); } };
  const recalculer = () => { ids = M.coder(phrase).slice(0, 60); lecture = M.lire([0, ...ids], 'base'); abonnes.forEach(f => f()); };

  // ---------- 1. Tokenisation ----------
  const jetons = h('div', { className: 'jetons' }), bilan = h('p', { className: 'bilan' });
  let nbFusions = d.fusions.length;
  const tokeniser = () => {
    const m = M.decouper(phrase, nbFusions);
    jetons.replaceChildren(...m.map(x => h('span', {}, visible(x), h('small', { textContent: M.numero.get(x) ?? '?' }))));
    bilan.textContent = `${[...phrase].length} caractères, ${m.length} tokens. ${nbFusions === 0 ? 'Aucune fusion : une case par lettre.' : `Dernière fusion apprise : « ${visible(d.fusions[nbFusions - 1][0])} » + « ${visible(d.fusions[nbFusions - 1][1])} ».`}`;
  };
  abonnes.push(tokeniser);

  // ---------- 2. Embeddings ----------
  const selecteur = h('div', { className: 'mots' }), bande = h('canvas', { className: 'bande', width: M.d, height: 1 }), proches = h('div', { className: 'barres' });
  let choisi = 1;
  const embeddings = () => {
    choisi = Math.min(choisi, ids.length - 1);
    selecteur.replaceChildren(...ids.map((id, i) => {
      const b = h('button', { type: 'button', textContent: visible(M.vocab[id]), onclick: () => { choisi = i; embeddings(); } });
      b.setAttribute('aria-pressed', i === choisi);
      return b;
    }));
    const v = M.vecteur(ids[choisi]), max = Math.max(...v.map(Math.abs)), x = bande.getContext('2d');
    v.forEach((a, i) => { x.fillStyle = divergente(a / max); x.fillRect(i, 0, 1, 1); });
    proches.replaceChildren(...M.voisins(ids[choisi]).map(([c, i]) => barre(visible(M.vocab[i]), c, virgule(c))));
  };
  const barre = (nom, part, valeur, classe = '') => {
    const trait = h('i');
    trait.style.width = `${Math.max(part, 0) * 100}%`;
    return h('div', { className: classe, title: `${nom} : ${valeur}` }, h('b', { textContent: nom }), h('span', {}, trait), h('small', { textContent: valeur }));
  };
  abonnes.push(embeddings);

  // ---------- 3. Positions ----------
  const zone = h('div'), regPos = h('div');
  const sinus = () => {
    const P = 60, D = 96, c = h('canvas', { className: 'carte', width: D, height: P }), x = c.getContext('2d');
    const val = (p, i) => (i % 2 ? Math.cos : Math.sin)(p / 10000 ** ((i - (i % 2)) / D));
    const info = h('p', { className: 'bilan', textContent: 'Une ligne = une position. Une colonne = une dimension. Passe sur une case.' });
    const dessiner = ligne => { for (let p = 0; p < P; p++) for (let i = 0; i < D; i++) { x.fillStyle = divergente(val(p, i) * (ligne == null || ligne === p ? 1 : 0.35)); x.fillRect(i, p, 1, 1); } };
    c.onpointermove = e => { const b = c.getBoundingClientRect(), i = Math.floor((e.clientX - b.left) / b.width * D), p = Math.floor((e.clientY - b.top) / b.height * P); if (p < 0 || p >= P || i < 0 || i >= D) return; dessiner(p); info.textContent = `Position ${p}, dimension ${i} : ${virgule(val(p, i))}`; };
    c.onpointerleave = () => dessiner();
    dessiner();
    zone.replaceChildren(c, info);
    regPos.replaceChildren(h('p', { className: 'formule', textContent: 'PE(pos, 2i) = sin(pos / 10000^(2i/d))' }), h('p', { textContent: "À gauche, les dimensions changent vite. À droite, très lentement. Chaque position a donc une signature unique, que l'on additionne au vecteur du mot." }));
  };
  const rope = () => {
    let debut = 3, ecart = 4;
    const paires = [0, 6, 12, 18], base = 32, g = paires.map(() => s('svg', { viewBox: '-60 -60 120 120', class: 'cadran' })), info = h('p', { className: 'bilan' });
    const a0 = Float32Array.from({ length: base }, (_, i) => Math.sin(i * 1.7 + 1)), b0 = Float32Array.from({ length: base }, (_, i) => Math.cos(i * 1.1 + 0.4));
    const dessiner = () => {
      paires.forEach((p, n) => {
        const theta = 10000 ** (-p / base), fleche = (pos, classe) => { const t = pos * theta - Math.PI / 2; return s('line', { x1: 0, y1: 0, x2: Math.cos(t) * 48, y2: Math.sin(t) * 48, class: classe }); };
        g[n].replaceChildren(s('circle', { r: 50 }), fleche(debut, 'a'), fleche(debut + ecart, 'b'));
      });
      const A = tourner(a0, debut), B = tourner(b0, debut + ecart);
      info.textContent = `Score entre les deux mots : ${virgule(A.reduce((t, x, i) => t + x * B[i], 0), 3)}`;
    };
    zone.replaceChildren(h('div', { className: 'cadrans' }, ...g), h('p', { className: 'cle' }, h('i', { className: 'a' }), 'mot A', h('i', { className: 'b' }), 'mot B'), info);
    regPos.replaceChildren(
      curseur('Décaler toute la phrase', 0, 40, 1, debut, v => `position ${v}`, v => { debut = v; dessiner(); }),
      curseur('Distance entre A et B', 0, 20, 1, ecart, v => `${v} token${v > 1 ? 's' : ''}`, v => { ecart = v; dessiner(); }),
      h('p', { textContent: 'RoPE fait tourner les vecteurs. Décale toute la phrase : les aiguilles tournent, mais le score ne bouge pas. Change la distance : il change. Le modèle voit donc la distance entre les mots.' }));
    dessiner();
  };

  // ---------- 4. Attention ----------
  let couche = 1, tete = 0, regarde = null;
  const arcs = s('svg', { class: 'arcs' }), rangee = h('div', { className: 'mots regard' }), detail = h('p', { className: 'bilan' });
  const attention = () => {
    const noms = ['début', ...ids.map(i => visible(M.vocab[i]))];
    if (regarde == null || regarde >= noms.length) regarde = noms.length - 1;
    const w = lecture.etat.attention[regarde][couche][tete];
    rangee.replaceChildren(...noms.map((n, i) => {
      const b = h('button', { type: 'button', textContent: n, onclick: () => { regarde = i; attention(); } });
      b.setAttribute('aria-pressed', i === regarde);
      b.style.setProperty('--w', w[i] ?? 0);
      b.title = i <= regarde ? `${Math.round(w[i] * 100)} %` : 'mot futur, caché';
      if (i > regarde) b.classList.add('futur');
      return b;
    }));
    const m = w.map((x, i) => [x, noms[i]]).sort((a, b) => b[0] - a[0]).slice(0, 3);
    detail.textContent = `« ${noms[regarde]} » regarde surtout ${m.map(([x, n]) => `« ${n} » (${Math.round(x * 100)} %)`).join(', ')}.`;
    requestAnimationFrame(() => {
      const o = rangee.getBoundingClientRect(), b = [...rangee.children].map(e => e.getBoundingClientRect()), c = b[regarde];
      if (!o.width) return;
      arcs.setAttribute('viewBox', `0 0 ${o.width} ${o.height}`);
      arcs.replaceChildren(...w.map((x, i) => {
        if (i === regarde || x < 0.03) return '';
        const x1 = c.left + c.width / 2 - o.left, y1 = c.top - o.top, x2 = b[i].left + b[i].width / 2 - o.left, y2 = b[i].top - o.top;
        return s('path', { d: `M${x1} ${y1} Q${(x1 + x2) / 2} ${Math.min(y1, y2) - 16 - Math.abs(x1 - x2) * 0.12} ${x2} ${y2}`, 'stroke-width': 1 + x * 7, opacity: 0.25 + x * 0.75 });
      }).filter(Boolean));
    });
  };
  abonnes.push(attention);
  addEventListener('resize', attention);

  // ---------- 5. Génération ----------
  let temperature = 0.8, topP = 0.9, suite = [], etatGen, logits, occupe = false;
  const amorce = h('input', { id: 'amorce', value: 'Le gouvernement', maxLength: 80, autocomplete: 'off' }), ecrit = h('p', { className: 'ecrit' }), barres = h('div', { className: 'barres proba' }), resteP = h('p', { className: 'bilan' });
  const montrerChoix = () => {
    const c = M.choix(logits, temperature, topP), max = c[0].p, nb = c.filter(x => x.garde).length;
    barres.replaceChildren(...c.slice(0, 12).map(x => barre(visible(M.vocab[x.id]), x.p / max, `${virgule(x.p * 100, 1)} %`, x.garde ? '' : 'coupe')));
    resteP.textContent = `${nombre(nb)} token${nb > 1 ? 's' : ''} possible${nb > 1 ? 's' : ''} sur ${nombre(M.vocab.length)}.`;
    ecrit.replaceChildren(amorce.value, h('mark', { textContent: suite.map(i => M.vocab[i]).join('') }));
    return c;
  };
  const recommencer = () => { suite = []; const l = M.lire([0, ...M.coder(amorce.value || 'Le')], 'base'); etatGen = l.etat; logits = l.logits; montrerChoix(); };
  const unDePlus = () => {
    const id = M.tirer(M.choix(logits, temperature, topP));
    if (id === 0 || etatGen.t >= M.contexte - 1) return false;
    suite.push(id);
    logits = M.avancer(etatGen, id);
    montrerChoix();
    return true;
  };
  const ecrire = h('button', { type: 'button', className: 'plein', textContent: 'Écrire la suite' });
  ecrire.onclick = async () => {
    if (occupe) { occupe = false; return; }
    occupe = true;
    ecrire.textContent = 'Arrêter';
    recommencer();
    for (let i = 0; i < 40 && occupe; i++) { await pause(110); if (!occupe || !unDePlus()) break; }
    occupe = false;
    ecrire.textContent = 'Écrire la suite';
  };
  amorce.oninput = () => { occupe = false; recommencer(); };

  // ---------- 6. LoRA ----------
  const debutLora = h('input', { id: 'debutLora', value: "Le modèle", maxLength: 60, autocomplete: 'off' }), avant = h('p', { className: 'ecrit' }), apres = h('p', { className: 'ecrit' });
  const comparer = h('button', { type: 'button', className: 'plein', textContent: 'Comparer' });
  let essai = 0;
  comparer.onclick = async () => {
    const moi = ++essai, debut = debutLora.value || 'Le';
    await Promise.all([['base', avant], ['lora', apres]].map(async ([v, ou]) => {
      let { etat, logits: l } = M.lire([0, ...M.coder(debut)], v), t = '';
      ou.replaceChildren(debut);
      for (let i = 0; i < 34; i++) {
        await pause(60);
        if (moi !== essai) return;
        const id = M.tirer(M.choix(l, 0.6, 0.9));
        if (id === 0) break;
        t += M.vocab[id];
        ou.replaceChildren(debut, h('mark', { textContent: t }));
        l = M.avancer(etat, id);
      }
    }));
  };
  const L = d.courbe_lora, B = d.courbe, mieux = c => Math.min(...c.map(x => x[1]));

  // ---------- Courbe d'apprentissage ----------
  const courbe = (points, titre) => {
    const l = 520, H = 210, g = 40, x = p => g + p / points.at(-1)[0] * (l - g - 14), haut = Math.max(...points.map(p => p[1])), bas = Math.min(...points.map(p => p[1])), marge = (haut - bas) * 0.12 || 1;
    const y = v => 12 + (haut + marge - v) / (haut - bas + 2 * marge) * (H - 40), svg = s('svg', { viewBox: `0 0 ${l} ${H}`, class: 'courbe', role: 'img', 'aria-label': `${titre} : de ${virgule(points[0][1])} à ${virgule(bas)}` });
    for (const v of [haut, (haut + bas) / 2, bas]) { const t = s('text', { x: g - 8, y: y(v) + 4, 'text-anchor': 'end' }); t.textContent = virgule(v, 1 + (haut - bas < 2)); svg.append(s('line', { x1: g, x2: l - 14, y1: y(v), y2: y(v), class: 'grille' }), t); }
    const fin = s('text', { x: l - 14, y: H - 6, 'text-anchor': 'end' }); fin.textContent = `${nombre(points.at(-1)[0])} pas`;
    svg.append(fin, s('polyline', { points: points.map(p => `${x(p[0])},${y(p[1])}`).join(' ') }));
    for (const p of points) { const c = s('circle', { cx: x(p[0]), cy: y(p[1]), r: 9, class: 'point' }), t = s('title'); t.textContent = `Pas ${nombre(p[0])} : ${virgule(p[1])}`; c.append(t); svg.append(c); }
    return h('figure', {}, h('figcaption', { textContent: titre }), svg);
  };
  const chiffre = (v, t) => h('div', {}, h('b', { textContent: v }), h('span', { textContent: t }));

  const sections = [
    section('tokens', 'Découper en tokens', "Un modèle ne lit pas des mots, mais des morceaux appelés tokens. Nous avons appris ce découpage (BPE) sur nos textes : on part des lettres et on fusionne sans cesse la paire la plus fréquente.",
      jetons, curseur('Fusions apprises', 0, d.fusions.length, 1, nbFusions, nombre, v => { nbFusions = v; tokeniser(); }), bilan),
    section('embeddings', 'Donner un sens aux tokens', `Chaque token devient un vecteur de ${M.d} nombres. Après l'entraînement, les tokens utilisés dans les mêmes contextes se ressemblent. Touche un token.`,
      selecteur, bande, h('p', { className: 'bilan', textContent: `Les ${M.d} nombres de ce token : bleu négatif, orange positif.` }), h('h3', { textContent: 'Tokens les plus proches (cosinus)' }), proches),
    section('positions', "Retenir l'ordre des mots", "Sans position, « le chien mord l'homme » et « l'homme mord le chien » seraient identiques. Notre modèle utilise RoPE.",
      choix([['rope', 'RoPE'], ['sinus', 'Sinus et cosinus']], 'rope', v => (v === 'rope' ? rope() : sinus())), h('div', { className: 'deux' }, zone, regPos)),
    section('attention', "Regarder les bons mots", "Pour chaque token, l'attention décide quels tokens précédents sont utiles. Les mots futurs sont cachés. Touche un token pour voir où il regarde.",
      h('div', { className: 'ligne' }, h('div', { className: 'duo' }, h('span', { textContent: 'Couche' }), choix(Array.from({ length: M.couches }, (_, i) => [i, i + 1]), couche, v => { couche = v; attention(); })), h('div', { className: 'duo' }, h('span', { textContent: 'Tête' }), choix(Array.from({ length: M.tetes }, (_, i) => [i, i + 1]), tete, v => { tete = v; attention(); }))),
      h('div', { className: 'scene' }, arcs, rangee), detail, h('p', { className: 'formule', textContent: 'Attention(Q, K, V) = softmax(Q·Kᵀ / √d) · V' })),
    section('generation', 'Écrire token par token', "À chaque étape, le modèle donne une probabilité à chaque token, puis on en tire un au hasard. Bouge les réglages et regarde les barres changer.",
      h('label', { className: 'champ' }, h('span', { textContent: 'Début du texte' }), amorce), ecrit,
      h('div', { className: 'ligne' }, ecrire, h('button', { type: 'button', textContent: 'Un token de plus', onclick: () => { occupe = false; unDePlus(); } }), h('button', { type: 'button', textContent: 'Effacer', onclick: () => { occupe = false; recommencer(); } })),
      h('div', { className: 'deux' }, h('div', {}, barres, resteP), h('div', {},
        curseur('Température', 0.1, 2, 0.05, temperature, v => virgule(v), v => { temperature = v; montrerChoix(); }),
        curseur('Top-p', 0.05, 1, 0.05, topP, v => virgule(v), v => { topP = v; montrerChoix(); }),
        h('p', { textContent: 'Température basse : prudent et répétitif. Haute : surprenant, puis absurde. Top-p garde seulement les tokens les plus probables ; les barres grises sont exclues.' })))),
    section('lora', 'Adapter le modèle avec LoRA', `On gèle le modèle et on apprend seulement une petite correction B·A. Ici, on lui apprend le style de nos articles d'exemple. Avec si peu de textes, l'erreur remonte vite : on garde le meilleur moment.`,
      h('div', { className: 'chiffres' }, chiffre(nombre(d.parametres_lora), `paramètres appris, soit ${virgule(d.parametres_lora / d.parametres * 100, 1)} % du modèle`), chiffre(`${virgule(L[0][1])} → ${virgule(mieux(L))}`, 'erreur sur des articles jamais vus, avant et après')),
      h('div', { className: 'ligne' }, h('label', { className: 'champ' }, h('span', { textContent: 'Même début pour les deux' }), debutLora), comparer),
      h('div', { className: 'deux' }, h('div', {}, h('h3', { textContent: 'Avant' }), avant), h('div', {}, h('h3', { textContent: 'Après LoRA' }), apres))),
    section('entrainement', "Comment il a appris", `Le modèle devine le token suivant, se trompe, et corrige ses poids. Il est tout petit : il apprend la forme du français, mais ce qu'il écrit n'est pas une information.`,
      h('div', { className: 'chiffres' }, chiffre(nombre(d.parametres), 'paramètres'), chiffre(nombre(d.phrases), 'phrases en français'), chiffre(nombre(d.tokens), 'tokens lus à chaque passage'), chiffre(virgule(mieux(B)), `erreur finale, contre ${virgule(Math.log(M.vocab.length))} au hasard`)),
      h('div', { className: 'deux' }, courbe(B, 'Erreur de validation, mini-Transformer'), courbe(L, 'Erreur de validation, LoRA')),
      h('p', { className: 'bilan', textContent: 'Textes : UD French-GSD, Sequoia et PUD (presse, Wikipédia, blogs) et un extrait d’Europarl (débats du Parlement européen).' })),
    section('cours', 'Le cours dans le projet', 'Où chaque notion est utilisée.',
      h('dl', {}, ...[
        ['Embeddings de phrases', 'Position des étoiles, voisins, thèmes (zero-shot)', '#galaxie'],
        ['t-SNE et clustering', 'Forme de la galaxie et événements', '#galaxie'],
        ['RAG hybride', 'Réponse avec sources : BM25, vecteurs, fusion RRF', '#galaxie'],
        ['Prompts et sorties JSON', 'Consignes données à chaque agent', '#redaction'],
        ['Agents et outils', 'Reporter, rédacteur, vérificateur, chef', '#redaction'],
        ['Résumé multi-documents', "Articles de l'Édition du jour", '#redaction'],
        ['Évaluation et hallucinations', 'Vérificateur et score de fidélité', '#redaction'],
      ].map(([a, b, c]) => h('div', {}, h('dt', { textContent: a }), h('dd', {}, h('a', { href: c, textContent: b })))))),
  ];
  const plan = h('nav', { className: 'plan', ariaLabel: 'Chapitres du Labo' }, ...sections.map(e => h('button', { type: 'button', textContent: e.firstChild.textContent, onclick: () => e.scrollIntoView({ behavior: 'smooth' }) })));
  $('labo').replaceChildren(plan, h('div', { className: 'chapitres' },
    h('header', { className: 'titreLabo' }, h('h1', { textContent: 'Dans la tête du modèle' }), h('p', { textContent: `Un vrai Transformer de ${virgule(d.parametres / 1e6, 1)} millions de paramètres, codé et entraîné pour ce projet. Il calcule ici, dans ton navigateur.` }),
      h('label', { className: 'champ' }, h('span', { textContent: 'Ta phrase' }), entree)), ...sections));
  recalculer();
  rope();
  recommencer();
  comparer.click();
}
