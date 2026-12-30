// Interface : relie la galaxie, les fiches, les filtres et le chat.
import { Galaxie, COULEURS } from './galaxie.js';
import { lireEtat, demander, collecter, demo } from './donnees.js';

const $ = id => document.getElementById(id);
// Petit fabricant d'éléments : le texte des articles passe toujours par textContent
const h = (tag, props = {}, ...enfants) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...enfants.filter(x => x != null));
  return e;
};
const jourCourt = j => new Date(`${j}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`;

let etat, parId, theme = null, jour = null, tour = 0;
const galaxie = new Galaxie($('ciel'), $('etiquettes'), {
  auClic: id => (id == null ? fermer() : ouvrirArticle(id)),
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
  tour++;
  const a = parId.get(id), e = etat.evenements.find(x => x.articles.includes(id));
  galaxie.effacerQuestion();
  const proches = [id, ...a.voisins.map(v => v[0])];
  galaxie.allumer(proches, [id]);
  galaxie.approcher([id], 48);
  const curseur = h('i');
  curseur.style.left = `${(a.sentiment_score + 1) * 50}%`;
  fiche(
    h('p', { className: 'meta' }, h('b', { textContent: a.source }), ` · ${jourCourt(a.day)} · ${a.category}`),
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
  try {
    for await (const e of demander(q)) {
      if (moi !== tour) return;
      if (e.type === 'sources') {
        trouvees = e.sources;
        const ids = trouvees.map(s => s.id);
        galaxie.allumer(ids, ids);
        if (ids.length) { galaxie.approcher(ids, 55); galaxie.relier(ids); }
        sources.replaceChildren(...(ids.length ? [h('h3', { textContent: 'Sources utilisées' })] : []),
          ...trouvees.map((s, i) => ligne(s, `[${i + 1}] ${s.source} · ${jourCourt(s.day)}`)));
      } else if (e.type === 'texte') {
        texte += e.texte;
        // Les citations [1] deviennent des boutons qui ouvrent l'article
        reponse.replaceChildren(...texte.split(/(\[\d+\])/).map(m => {
          const s = /^\[\d+\]$/.test(m) && trouvees[m.slice(1, -1) - 1];
          return s ? h('button', { textContent: m.slice(1, -1), title: s.title, onclick: () => ouvrirArticle(s.id) }) : m;
        }));
      } else if (e.type === 'fin') mode.textContent = `Réponse : ${e.mode}`;
    }
  } catch (err) {
    if (moi === tour) reponse.textContent = `Impossible de répondre. ${err.message}`;
  }
  reponse.classList.remove('attente');
}
$('question').onsubmit = e => { e.preventDefault(); const q = $('q').value.trim(); if (q) poser(q); };
$('fermer').onclick = fermer;
addEventListener('keydown', e => { if (e.key === 'Escape' && !$('collecte').open) fermer(); });

// ---------- Filtres ----------
function filtrer() {
  const actifs = etat.articles.filter(a => (!theme || a.category === theme) && (!jour || a.day === jour));
  galaxie.allumer(theme || jour ? actifs.map(a => a.id) : null);
  $('themes').classList.toggle('filtre', !!theme);
  for (const b of $('themes').children) b.setAttribute('aria-pressed', b.dataset.v === theme);
  for (const b of $('jours').children) b.setAttribute('aria-pressed', (b.dataset.v || null) === jour);
}
const choisir = f => { f(); if (!$('fiche').hidden) fermer(); filtrer(); };

function dessinerFiltres() {
  const nb = c => etat.articles.filter(a => a.category === c).length;
  $('themes').replaceChildren(...Object.keys(COULEURS).filter(nb).map(c => {
    const b = h('button', { onclick: () => choisir(() => { theme = theme === c ? null : c; }) },
      h('i'), c, h('span', { textContent: nb(c) }));
    b.dataset.v = c;
    b.style.setProperty('--c', COULEURS[c]);
    return b;
  }));
  const jours = [...new Set(etat.articles.map(a => a.day))].sort();
  $('jours').replaceChildren(...(jours.length > 1 ? ['', ...jours] : []).map(j => {
    const b = h('button', { textContent: j ? jourCourt(j) : 'Tous les jours', onclick: () => choisir(() => { jour = j || null; }) });
    b.dataset.v = j;
    return b;
  }));
}

// ---------- Collecte ----------
async function lancerCollecte(exemple) {
  $('etapes').replaceChildren();
  $('lancer').disabled = $('demo').disabled = true;
  try {
    for await (const e of collecter($('sujet').value.trim() || 'intelligence artificielle', exemple))
      $('etapes').append(h('li', { textContent: e.texte }));
    $('collecte').close();
    await demarrer();
  } catch (err) {
    $('etapes').append(h('li', { textContent: err.message }));
  }
  $('lancer').disabled = $('demo').disabled = false;
}
$('formCollecte').onsubmit = e => { e.preventDefault(); lancerCollecte(false); };
$('demo').onclick = () => lancerCollecte(true);
$('annuler').onclick = () => $('collecte').close();

// ---------- Démarrage ----------
async function demarrer() {
  etat = await lireEtat();
  parId = new Map(etat.articles.map(a => [a.id, a]));
  theme = jour = null;
  tour++;
  $('fiche').hidden = true;
  $('suggestions').hidden = false;
  const n = etat.articles.length, fictif = n && etat.articles.every(a => a.link.includes('example.com'));
  $('resume').replaceChildren(
    n ? `${pluriel(n, 'article')}, ${pluriel(etat.evenements.length, 'événement')}${fictif ? '. Articles fictifs, pour la démonstration.' : ''}` : 'La galaxie est vide.',
    demo ? '' : h('button', { textContent: 'Nouvelle collecte', onclick: () => { $('etapes').replaceChildren(); $('collecte').showModal(); } }));
  galaxie.charger(etat.articles, etat.evenements);
  dessinerFiltres();
  filtrer();
  const idees = fictif
    ? ["Que change la régulation de l'IA ?", "Combien d'habitants ont été évacués ?", "L'IA aide-t-elle à dépister le cancer ?"]
    : etat.evenements.slice(0, 3).map(e => `Que sait-on sur : ${e.titre.slice(0, 48)}${e.titre.length > 48 ? '…' : ''}`);
  $('suggestions').replaceChildren(...idees.map(q => h('button', { textContent: q, onclick: () => poser(q) })));
  if (!n && !demo) $('collecte').showModal();
}
demarrer().catch(err => { $('resume').textContent = `Impossible de charger la galaxie. ${err.message}`; });
