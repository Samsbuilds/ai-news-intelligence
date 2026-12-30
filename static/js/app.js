// Interface : relie la galaxie, les fiches, les filtres et le chat.
import { Galaxie, COULEURS } from './galaxie.js';
import { lireEtat, demander, collecter, demo } from './donnees.js';
import { creerRedaction } from './redaction.js';
import { $, h, jourCourt, pluriel, avecCitations } from './outils.js';

let etat, parId, theme = null, jour = null, tour = 0, labo = null;
const galaxie = new Galaxie($('ciel'), $('etiquettes'), {
  auClic: id => {
    if (document.body.dataset.vue !== 'galaxie') return; // un clic sur une étoile ne doit pas quitter la Rédaction
    if (id == null) fermer(); else ouvrirArticle(id);
  },
  auClicEvenement: e => ouvrirEvenement(e),
});

// ---------- Fiches ----------
function fiche(...enfants) {
  $('contenu').replaceChildren(...enfants.filter(Boolean));
  $('fiche').scrollTop = 0;
  if ($('fiche').hidden) $('fiche').hidden = false;
  $('suggestions').hidden = true;
}
function fermer() {
  tour++;
  if ($('fiche').hidden) return;
  $('fiche').hidden = true;
  $('suggestions').hidden = false;
  galaxie.effacerQuestion();
  filtrer();
  galaxie.vue();
}
const ligne = (a, detail) => h('button', { className: 'liste', onclick: () => ouvrirArticle(a.id) },
  h('b', { textContent: a.title }), h('small', { textContent: detail }));

function ouvrirArticle(id) {
  allerA('galaxie');
  tour++;
  const a = parId.get(id);
  if (!a) return; // article retiré de la mémoire depuis
  const e = etat.evenements.find(x => x.articles.includes(id));
  galaxie.effacerQuestion();
  const proches = [id, ...a.voisins.map(v => v[0])];
  galaxie.allumer(proches, [id]);
  galaxie.approcher([id], 48);
  const curseur = h('i');
  curseur.style.left = `${(a.sentiment_score + 1) * 50}%`;
  fiche(
    h('p', { className: 'meta' }, h('b', { textContent: a.source }), ` · ${jourCourt(a.day)} · ${a.category}${a.link.includes('example.com') ? ' · article fictif' : ''}`),
    h('h2', { textContent: a.title }),
    h('p', { textContent: a.summary }),
    a.content && h('p', { textContent: a.content.length > 420 ? `${a.content.slice(0, 420)}…` : a.content }),
    /^https?:/.test(a.link) && !a.link.includes('example.com')
      && h('p', {}, h('a', { href: a.link, target: '_blank', rel: 'noopener', textContent: "Lire l'article complet" })),
    h('div', { className: 'ton' }, curseur),
    h('p', { className: 'meta' }, h('span', { textContent: 'Ton négatif' }), h('span', { textContent: 'positif' })),
    e.articles.length > 1 && h('button', { className: 'liste', onclick: () => ouvrirEvenement(e) },
      h('b', { textContent: "Voir tout l'événement" }), h('small', { textContent: `${pluriel(e.articles.length, 'article')} sur le même sujet` })),
    h('h3', { textContent: 'Les plus proches par le sens' }),
    ...a.voisins.map(([v, s]) => ligne(parId.get(v), `${parId.get(v).source} · similarité ${s.toFixed(2).replace('.', ',')}`)),
  );
}

function ouvrirEvenement(e) {
  tour++;
  const arts = e.articles.map(id => parId.get(id));
  galaxie.effacerQuestion();
  galaxie.allumer(e.articles, e.articles);
  galaxie.approcher(e.articles);
  fiche(
    h('p', { className: 'meta' }, h('b', { textContent: e.categorie }), ` · ${pluriel(arts.length, 'article')}`),
    h('h2', { textContent: e.titre }),
    ...e.divergences.slice(0, 2).map(d => h('p', { className: 'alerte', textContent: d })),
    h('h3', { textContent: 'Ce que disent les journaux' }),
    ...arts.map(a => ligne(a, `${a.source} · ${jourCourt(a.day)} · ton ${a.sentiment}`)),
  );
}

// ---------- Question ----------
async function poser(q) {
  const moi = ++tour;
  $('q').value = q;
  $('q').blur();
  const reponse = h('p', { className: 'reponse attente' }), sources = h('div'), mode = h('p', { className: 'meta' });
  fiche(h('p', { className: 'meta', textContent: 'Ta question' }), h('h2', { textContent: q }), reponse, mode, sources);
  let texte = '', trouvees = [];
  const montrer = () => {
    const ids = trouvees.filter(Boolean).map(s => s.id);
    galaxie.allumer(ids, ids);
    galaxie.approcher(ids, 55);
    galaxie.relier(ids);
  };
  const etapes = h('p', { className: 'meta' });
  reponse.before(etapes);
  try {
    for await (const e of demander(q)) {
      if (moi !== tour) return;
      if (e.type === 'etape') etapes.textContent = e.texte;
      else if (e.type === 'alerte') etapes.textContent = `${e.texte} Voici ce que j'ai déjà en mémoire.`;
      else if (e.type === 'galaxie') {
        etat = await lireEtat();
        if (moi !== tour) return;
        etapes.textContent = '';
        afficherEtat();
      } else if (e.type === 'sources') {
        trouvees = e.sources;
        if (trouvees.some(Boolean)) montrer();
        sources.replaceChildren(...(trouvees.some(Boolean) ? [h('h3', { textContent: 'Sources utilisées' })] : []),
          ...trouvees.map((s, i) => s && ligne(s, `[${i + 1}] ${s.source} · ${jourCourt(s.day)}`)).filter(Boolean));
        if (texte) reponse.replaceChildren(...avecCitations(texte, trouvees, ouvrirArticle));
      } else if (e.type === 'vide') {
        reponse.textContent = "Aucun article de la démonstration n'en parle. Voici ce que tu peux explorer :";
        galaxie.allumer(null);
        galaxie.vue();
        sources.replaceChildren(...etat.evenements.map(ev => h('button', { className: 'liste', onclick: () => ouvrirEvenement(ev) },
          h('b', { textContent: ev.titre }), h('small', { textContent: `${ev.categorie} · ${pluriel(ev.articles.length, 'article')}` }))));
      } else if (e.type === 'texte') {
        texte += e.texte;
        reponse.replaceChildren(...avecCitations(texte, trouvees, ouvrirArticle));
      } else if (e.type === 'fin') mode.textContent = `Réponse : ${e.mode}`;
    }
  } catch (err) {
    if (moi === tour) reponse.textContent = `Impossible de répondre. ${err.message}`;
  }
  reponse.classList.remove('attente');
  if (moi === tour && !etat.articles.length) etapes.textContent = '';
}
$('question').onsubmit = e => { e.preventDefault(); const q = $('q').value.trim(); if (q) poser(q); };
$('fermer').onclick = fermer;
addEventListener('keydown', e => { if (e.key === 'Escape' && !$('collecte').open) fermer(); });

// ---------- Filtres ----------
let sujet = null; // un sujet cherché ou collecté par l'utilisateur
const cleSujet = a => (a.topic || '').trim().toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
function filtrer() {
  const actifs = etat.articles.filter(a => (!theme || a.category === theme) && (!jour || a.day === jour) && (!sujet || cleSujet(a) === sujet));
  galaxie.allumer(theme || jour || sujet ? actifs.map(a => a.id) : null);
  $('themes').classList.toggle('filtre', !!(theme || sujet));
  for (const b of $('themes').querySelectorAll('button')) b.setAttribute('aria-pressed', b.dataset.sujet ? b.dataset.sujet === sujet : b.dataset.v === theme);
  for (const b of $('jours').children) b.setAttribute('aria-pressed', (b.dataset.v || null) === jour);
}
const choisir = f => { f(); if (!$('fiche').hidden) fermer(); filtrer(); };

function dessinerFiltres() {
  const nb = c => etat.articles.filter(a => a.category === c).length;
  $('themes').replaceChildren(...Object.keys(COULEURS).filter(nb).map(c => {
    const b = h('button', { onclick: () => choisir(() => { theme = theme === c ? null : c; sujet = null; }) },
      h('i'), c, h('span', { textContent: nb(c) }));
    b.dataset.v = c;
    b.style.setProperty('--c', COULEURS[c]);
    return b;
  }));
  // Les derniers sujets cherchés, par leur nom : un clic allume leurs étoiles
  const sujets = new Map();
  if (!estFictif()) for (const a of [...etat.articles].sort((x, y) => y.id - x.id)) {
    const s = sujets.get(cleSujet(a)) || { nom: a.topic, ids: [] };
    s.ids.push(a.id);
    sujets.set(cleSujet(a), s);
  }
  sujets.delete('');
  if (sujets.size) $('themes').append(h('p', { textContent: 'Mes sujets' }), ...[...sujets].slice(0, 7).map(([cle, s]) => {
    const b = h('button', { className: 'sujet', title: `${s.nom} : ${pluriel(s.ids.length, 'article')}`, onclick: () => {
      choisir(() => { sujet = sujet === cle ? null : cle; theme = jour = null; });
      if (sujet) galaxie.approcher(s.ids, 55, false); else galaxie.vue();
    } }, h('i'), h('b', { textContent: s.nom }), h('span', { textContent: s.ids.length }));
    b.dataset.sujet = cle;
    return b;
  }));
  const jours = [...new Set(etat.articles.map(a => a.day))].sort().slice(-7);
  $('jours').replaceChildren(...(jours.length > 1 ? ['', ...jours] : []).map(j => {
    const b = h('button', { textContent: j ? jourCourt(j) : 'Tous les jours', onclick: () => choisir(() => { jour = j || null; sujet = null; }) });
    b.dataset.v = j;
    return b;
  }));
}

// ---------- Collecte ----------
async function lancerCollecte(exemple) {
  $('etapes').replaceChildren();
  $('lancer').disabled = $('demo').disabled = true;
  try {
    let bilan;
    for await (const e of collecter($('sujet').value.trim() || 'intelligence artificielle', exemple)) {
      if (e.type === 'bilan') bilan = e;
      else $('etapes').append(h('li', { textContent: e.texte }));
    }
    await demarrer();
    $('collecte').close();
    if (bilan && !exemple) montrerCollecte(bilan);
  } catch (err) {
    $('etapes').append(h('li', { textContent: err.message }));
  }
  $('lancer').disabled = $('demo').disabled = false;
}
// Après une collecte : combien d'articles, et où ils sont dans la galaxie
function montrerCollecte({ sujet, nouveaux, total, ids }) {
  const arts = ids.map(id => parId.get(id)).filter(Boolean);
  galaxie.allumer(ids, ids);
  galaxie.approcher(ids, 55);
  fiche(
    h('p', { className: 'meta', textContent: 'Nouvelle collecte' }),
    h('h2', { textContent: nouveaux ? `${pluriel(nouveaux, 'article')} sur « ${sujet} »` : `Rien de nouveau sur « ${sujet} »` }),
    h('p', { textContent: nouveaux
      ? `Ils sont ajoutés et leurs étoiles sont allumées. Ta galaxie contient maintenant ${pluriel(total, 'article')}.`
      : `Les ${arts.length} articles trouvés étaient déjà dans ta galaxie. Les voici.` }),
    ...arts.map(a => ligne(a, `${a.source} · ${jourCourt(a.day)}`)));
}
$('formCollecte').onsubmit = e => { e.preventDefault(); lancerCollecte(false); };
$('demo').onclick = () => lancerCollecte(true);
$('annuler').onclick = () => $('collecte').close();

// ---------- Pages : galaxie, rédaction, labo ----------
const redaction = creerRedaction({
  galaxie, ouvrirArticle, estFictif: () => estFictif(), pret: () => chargement,
});
function allerA(vue) {
  if (document.body.dataset.vue === vue) return;
  document.body.dataset.vue = vue;
  if (location.hash.slice(1) !== vue) location.hash = vue;
  for (const a of $('menu').children) a.toggleAttribute('aria-current', a.hash === `#${vue}`);
  if (vue === 'redaction') redaction.revenir(); else redaction.quitter();
  galaxie.enPause = vue === 'labo';
  if (etat) fermer();
  if (vue === 'redaction' && etat) { theme = jour = sujet = null; filtrer(); galaxie.vue(); redaction.revenir(); }
  if (vue === 'labo' && !labo) labo = import('./labo.js').then(m => m.ouvrirLabo()).catch(err => { $('labo').textContent = `Le Labo n'a pas pu s'ouvrir. ${err.message}`; });
}
const suivreAdresse = () => allerA(['redaction', 'labo'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'galaxie');
addEventListener('hashchange', suivreAdresse);

// ---------- Démarrage ----------
function afficherEtat() {
  parId = new Map(etat.articles.map(a => [a.id, a]));
  theme = jour = sujet = null;
  redaction.memoireChangee();
  const n = etat.articles.length, fictif = n && estFictif();
  $('resume').replaceChildren(
    n ? `${pluriel(n, 'article')}, ${pluriel(etat.evenements.length, 'événement')}${fictif ? '. Exemples fictifs : cherche un sujet pour avoir de vrais articles.' : ''}` : 'La galaxie est vide.',
    demo ? '' : h('button', { textContent: 'Nouvelle collecte', onclick: () => { $('etapes').replaceChildren(); $('demo').hidden = n && !fictif; $('collecte').showModal(); $('sujet').select(); } }));
  galaxie.charger(etat.articles, etat.evenements);
  dessinerFiltres();
  filtrer();
  const idees = ['Intelligence artificielle', 'Football', 'Maroc', 'Climat', 'Cinéma'];
  $('suggestions').replaceChildren(...idees.map(q => h('button', { textContent: q, onclick: () => poser(q) })));
}
const estFictif = () => etat.articles.every(a => a.link.includes('example.com'));
async function demarrer() {
  etat = await lireEtat();
  tour++;
  $('fiche').hidden = true;
  $('suggestions').hidden = false;
  afficherEtat();
}
suivreAdresse();
const chargement = demarrer().catch(err => { $('resume').textContent = `Impossible de charger la galaxie. ${err.message}`; });
