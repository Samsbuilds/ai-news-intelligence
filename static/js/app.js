// Interface : relie la galaxie, les fiches, les filtres et le chat.
import { Galaxie, COULEURS } from './galaxie.js';
import { lireEtat, demander, demo, collecter } from './donnees.js';
import { creerRedaction } from './redaction.js';
import { choisirArticle, afficherDossier, quitterDossier } from './dossier.js';
import { lecteur, taire } from './lecteur.js';
import { ouvrirCollectes, suivreCollectes } from './collectes.js';
import { brancherMicro } from './micro.js';
import { brancherExplications } from './expliquer.js';
import { ouvrirIa } from './ia.js';
import { ouvrirHistorique } from './historique.js';
import { $, h, jourCourt, pluriel, avecCitations, cleSujet, croix, docSeul, nomFichier } from './outils.js';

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
  taire();
  if ($('fiche').hidden) return;
  $('fiche').hidden = true;
  $('suggestions').hidden = false;
  galaxie.effacerQuestion();
  filtrer();
  galaxie.vue();
  // Un article ouvert depuis le journal ou un dossier : la croix y ramène
  const retour = depuis;
  depuis = null;
  if (retour) allerA(retour);
}
let depuis = null;
const outils = (doc, quoi) => lecteur(doc, quoi, nomFichier(doc.titre), doc.genre, doc.titre);
const ligne = (a, detail) => h('button', { className: 'liste', onclick: () => ouvrirArticle(a.id) },
  h('b', { textContent: a.title }), h('small', { textContent: detail }));

// Le contenu d'une page commence souvent par le chapeau : on ne le répète pas
const texteEntier = a => (a.content && a.summary && a.content.includes(a.summary.slice(0, 60)) ? a.content : [a.summary, a.content].filter(Boolean).join('\n\n')) || a.title;

function ouvrirArticle(id) {
  const venuDe = document.body.dataset.vue;
  allerA('galaxie');
  if (venuDe !== 'galaxie') depuis = venuDe;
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
    depuis && h('button', { className: 'retour', textContent: depuis === 'redaction' ? 'Retour au journal' : 'Retour', onclick: fermer }),
    h('p', { className: 'meta' }, h('b', { textContent: a.source }), ` · ${jourCourt(a.day)} · ${a.category}${a.link.includes('example.com') ? ' · article fictif' : ''}`),
    h('h2', { textContent: a.title }),
    outils(docSeul(a.title, a.category, texteEntier(a), [a]), "l'article"),
    h('p', { textContent: a.summary }),
    a.content && h('p', { textContent: a.content.length > 2400 ? `${a.content.slice(0, 2400)}…` : a.content, className: 'long' }),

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
// « Réseaux sociaux » est un thème : on écrit l'article complet. « Qui a gagné ? » est une question : on répond.
const estUnTheme = q => / (contre|vs\.?) /i.test(q) || !q.includes('?') && q.split(/\s+/).length <= 5 && !/^(qui|que|quoi|quel|quelle|quels|quelles|comment|pourquoi|quand|combien|où|est-ce|c'est|qu['’])/i.test(q);
const chercher = q => { $('q').value = q; if (!demo && estUnTheme(q)) lireDossier(q); else { allerA('galaxie'); poser(q); } };
async function poser(q) {
  if (!etat) { // question posée avant l'arrivée des étoiles : on la garde, et on répond dès que la galaxie est là
    const attente = ++tour, message = h('p', { className: 'reponse', textContent: 'La galaxie se charge. Ta réponse arrive.' });
    fiche(h('p', { className: 'meta', textContent: 'Ta question' }), h('h2', { textContent: q }), message);
    await chargement;
    if (!etat) message.textContent = "La galaxie n'a pas pu se charger. Recharge la page.";
    if (!etat || tour !== attente + 1) return; // le chargement compte pour un tour : au-delà, la fiche a été fermée ou remplacée
  }
  const moi = ++tour;
  $('q').value = q;
  $('q').blur();
  const reponse = h('p', { className: 'reponse attente' }), sources = h('div'), mode = h('p', { className: 'meta' });
  const dossier = h('button', { className: 'dossier', textContent: 'Lire l\'article complet sur ce sujet', hidden: true });
  fiche(h('p', { className: 'meta', textContent: 'Ta question' }), h('h2', { textContent: q }), reponse, mode, dossier, sources);
  dossier.onclick = () => lireDossier(q);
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
      } else if (e.type === 'fin') { mode.textContent = `Réponse : ${e.mode}`; dossier.hidden = demo || !trouvees.some(Boolean); if (trouvees.some(Boolean)) reponse.before(outils(docSeul(q, 'Réponse', texte, trouvees.map(s => parId.get(s.id) || s), 'reponse'), 'la réponse')); }
    }
  } catch (err) {
    if (moi === tour) reponse.textContent = `Impossible de répondre. ${err.message}`;
  }
  reponse.classList.remove('attente');
  if (moi === tour && !etat.articles.length) etapes.textContent = '';
}
$('question').onsubmit = e => { e.preventDefault(); const q = $('q').value.trim(); if (q) chercher(q); };
brancherMicro($('micro'), $('q'), $('messageMicro'), q => chercher(q));
brancherExplications();
$('fermer').onclick = fermer;
addEventListener('keydown', e => { if (e.key === 'Escape' && !document.querySelector('dialog[open]')) fermerPage(); });
function fermerPage() {
  const vue = document.body.dataset.vue;
  if (vue === 'galaxie') fermer();
  else if (vue === 'dossier') pourDossier.retour();
  else if (vue !== 'redaction' || !redaction.fermer()) allerA('galaxie');
}

// ---------- Filtres ----------
let sujet = null; // un sujet cherché ou collecté par l'utilisateur
const cleDe = a => cleSujet(a.topic);
function filtrer() {
  if (!etat) return;
  const actifs = etat.articles.filter(a => (!theme || a.category === theme) && (!jour || a.day === jour) && (!sujet || cleDe(a) === sujet));
  galaxie.allumer(theme || jour || sujet ? actifs.map(a => a.id) : null);
  $('themes').classList.toggle('filtre', !!(theme || sujet));
  for (const b of $('themes').querySelectorAll('button')) b.setAttribute('aria-pressed', !!b.dataset.v && b.dataset.v === theme);
  for (const b of $('jours').children) b.setAttribute('aria-pressed', (b.dataset.v || null) === jour);
}
const choisir = f => { f(); if (!$('fiche').hidden) fermer(); filtrer(); };

// Les sujets cherchés, du plus récent au plus ancien
function mesSujets() {
  const sujets = new Map();
  if (etat && !estFictif()) for (const a of [...etat.articles].sort((x, y) => y.id - x.id)) {
    const s = sujets.get(cleDe(a)) || { cle: cleDe(a), nom: a.topic, ids: [] };
    s.ids.push(a.id);
    sujets.set(s.cle, s);
  }
  sujets.delete('');
  return [...sujets.values()];
}
function voirSujet(cle) {
  choisir(() => { sujet = cle; theme = jour = null; });
  const s = mesSujets().find(x => x.cle === cle);
  if (s) galaxie.approcher(s.ids, 55, false); else galaxie.vue();
}

const nouvelleCollecte = () => { voirCollecte(null); document.querySelector('#collectes input').focus(); };
let mesCollectes = [], collecteOuverte = null;
const voirCollecte = id => { collecteOuverte = id; allerA('collectes'); };

function dessinerFiltres() {
  const nb = c => etat.articles.filter(a => a.category === c).length;
  $('themes').replaceChildren(...Object.keys(COULEURS).filter(nb).map(c => {
    const b = h('button', { onclick: () => choisir(() => { theme = theme === c ? null : c; sujet = null; }) },
      h('i'), c, h('span', { textContent: nb(c) }));
    b.dataset.v = c;
    b.style.setProperty('--c', COULEURS[c]);
    return b;
  }));
  // Mes collectes, au-dessus des thèmes : un clic ouvre la collecte
  if (!demo) $('themes').prepend(h('p', { textContent: 'Mes collectes' }), ...mesCollectes.slice(0, 5).map(c =>
    h('button', { className: 'sujet', title: `Ouvrir la collecte ${c.nom}`, onclick: () => voirCollecte(c.id) },
      h('i'), h('b', { textContent: c.nom }), h('span', { textContent: c.articles.length }))),
    h('button', { className: 'sujet nouvelle', onclick: nouvelleCollecte }, h('i'), h('b', { textContent: 'Nouvelle collecte' })),
    h('p', { textContent: 'Thèmes' }));
  const jours = [...new Set(etat.articles.map(a => a.day))].sort().slice(-7);
  $('jours').replaceChildren(...(jours.length > 1 ? ['', ...jours] : []).map(j => {
    const b = h('button', { textContent: j ? jourCourt(j) : 'Tous les jours', onclick: () => choisir(() => { jour = j || null; sujet = null; }) });
    b.dataset.v = j;
    return b;
  }));
}

// ---------- Pages : galaxie, rédaction, labo ----------
const redaction = creerRedaction({
  galaxie, ouvrirArticle, estFictif: () => estFictif(), pret: () => chargement, sujets: mesSujets, galaxieChangee, reglerIa: () => reglerIa(),
  ouvrirSeul: doc => { origine = 'redaction'; allerA('dossier'); afficherDossier(doc, pourDossier); },
});
function allerA(vue) {
  if (document.body.dataset.vue === vue) return;
  const venuDe = document.body.dataset.vue;
  document.body.dataset.vue = vue;
  if (location.hash.slice(1) !== vue) location.hash = vue;
  for (const a of $('menu').children) a.toggleAttribute('aria-current', a.hash === `#${vue === 'dossier' ? 'galaxie' : vue}`);
  if (vue !== 'dossier') quitterDossier();
  if (vue === 'redaction') redaction.revenir(); else redaction.quitter();
  galaxie.enPause = ['labo', 'dossier', 'historique', 'collectes'].includes(vue);
  if (vue !== 'galaxie') depuis = null;
  if (etat && vue !== 'dossier' && venuDe !== 'dossier') fermer(); // la réponse reste ouverte au retour du dossier
  if (vue === 'redaction' && etat) { theme = jour = sujet = null; filtrer(); galaxie.vue(); redaction.revenir(); }
  if (vue === 'historique') montrerHistorique();
  if (vue === 'collectes') { ouvrirCollectes({ chercher, rouvrir, fermer: () => allerA('galaxie') }, collecteOuverte); collecteOuverte = null; }
  if (vue === 'labo' && !labo) labo = import('./labo.js').then(m => m.ouvrirLabo()).then(() => $('labo').append(croix('le Labo', () => allerA('galaxie')))).catch(err => { $('labo').textContent = `Le Labo n'a pas pu s'ouvrir. ${err.message}`; });
}
const suivreAdresse = () => allerA(['redaction', 'labo', ...(demo ? [] : ['historique', 'collectes']), ...($('dossier').firstChild ? ['dossier'] : [])].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'galaxie');
addEventListener('hashchange', suivreAdresse);

// ---------- Dossier complet et historique ----------
async function galaxieChangee() {
  etat = await lireEtat();
  afficherEtat();
}
const pourDossier = {
  reglerIa, ouvrirArticle, retour: () => allerA(origine), galaxieChangee };
let origine = 'galaxie'; // la page d'où l'on a ouvert le dossier
function lireDossier(q) {
  origine = document.body.dataset.vue;
  allerA('dossier');
  choisirArticle(q, pourDossier);
}
// Rouvre un document gardé, puis revient à la page d'où il vient
function rouvrir({ type, contenu }) {
  origine = document.body.dataset.vue;
  if (type === 'journal') { allerA('redaction'); redaction.rouvrir(contenu); } else { allerA('dossier'); afficherDossier(contenu, pourDossier); }
}
const montrerHistorique = () => ouvrirHistorique({
  change: galaxieChangee, lireDossier, fermer: () => allerA('galaxie'),
  voir: cle => { allerA('galaxie'); voirSujet(cle); },
  faireJournal: nom => { allerA('redaction'); redaction.lancer(nom); },
  rouvrir,
});

async function exemples() {
  try { for await (const _ of collecter('', true)); await galaxieChangee(); } catch (err) { $('resume').textContent = err.message; }
}
function reglerIa(ensuite) { return ouvrirIa(async () => { await galaxieChangee(); redaction.iaChangee(); if (typeof ensuite === 'function') await ensuite(); }); }

// ---------- Démarrage ----------
function afficherEtat() {
  parId = new Map(etat.articles.map(a => [a.id, a]));
  theme = jour = sujet = null;
  for (const nom of ['historique', 'collectes']) document.querySelector(`#menu a[href="#${nom}"]`).hidden = demo;
  const n = etat.articles.length, fictif = n && estFictif();
  $('resume').replaceChildren(
    n ? `${pluriel(n, 'article')}, ${pluriel(etat.evenements.length, 'événement')}${fictif ? '. Exemples fictifs : cherche un sujet pour avoir de vrais articles.' : ''}` : 'La galaxie est vide.',
    demo || n ? '' : h('button', { textContent: "Articles d'exemple", onclick: exemples }),
    demo ? '' : h('button', { textContent: etat.llm ? `IA : ${etat.llm}` : 'Brancher une IA', onclick: () => reglerIa() }));
  galaxie.charger(etat.articles, etat.evenements);
  dessinerFiltres();
  filtrer();
  redaction.memoireChangee();
  const idees = ['Intelligence artificielle', 'Football', 'Maroc', 'Climat', 'Cinéma'];
  $('suggestions').replaceChildren(...idees.map(q => h('button', { textContent: q, onclick: () => chercher(q) })));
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
if (!demo) suivreCollectes(liste => { mesCollectes = liste; if (etat) { dessinerFiltres(); filtrer(); } }).catch(() => {});
const chargement = demarrer().catch(err => { $('resume').textContent = `Impossible de charger la galaxie. ${err.message}`; });
