// Le dossier complet : une page entière à lire sur un sujet (voir src/dossier.py).
import { $, h, jourLong, jourCourt, avecCitations, croix, nomFichier } from './outils.js';
import { dossier, demanderSur, modifier } from './donnees.js';
import { rangeesDeChoix } from './options.js';
import { lecteur, taire } from './lecteur.js';

let moi = 0;
const sens = langue => ({ lang: langue || 'fr', dir: langue === 'ar' ? 'rtl' : 'ltr' });

function page(titre, outils) {
  const { ouvrirArticle, retour, reglerIa } = outils;
  const etape = h('p', { className: 'etape', textContent: 'Je rassemble les articles' }), chapitres = h('div'), tete = h('div'), pied = h('div');
  $('dossier').replaceChildren(h('div', { className: 'papier page' },
    croix("l'article", retour),
    h('button', { className: 'retour', textContent: 'Retour', onclick: retour }),
    h('h2', { textContent: titre }), tete, etape, chapitres, pied));
  $('dossier').scrollTop = 0;
  const source = s => h('li', {}, h('button', { textContent: s.title, onclick: () => ouvrirArticle(s.id) }), ` ${s.source}, ${jourCourt(s.day)}`);
  return {
    etape,
    chapitre: c => chapitres.append(h('article', {},
      h('p', { className: 'meta', textContent: c.categorie }),
      c.titre !== titre && h('h3', { textContent: c.titre, ...sens(c.langue) }),
      ...c.texte.split('\n\n').map(p => h('p', { className: 'texte', ...sens(c.langue) }, ...avecCitations(p, c.sources, ouvrirArticle))),
      ...c.divergences.map(d => h('p', { className: 'desaccord' }, h('b', { textContent: 'Les journaux ne disent pas la même chose. ' }), d)),
      h('ol', {}, ...c.sources.map(source)))),
    fin(d) {
      etape.remove();
      const cote = d.style === 'comparaison';
      chapitres.classList.toggle('cote', cote);
      if (d.seul) {
        tete.append(lecteur(d, "l'article", nomFichier(d.titre), d.genre, d.titre));
        pied.append(...retouche(d, outils));
        return;
      }
      tete.append(
        h('p', { className: 'meta centre', textContent: `${jourLong(d.date)}. ${d.bilan}, ${d.debut === d.fin ? `le ${jourCourt(d.fin)}` : `du ${jourCourt(d.debut)} au ${jourCourt(d.fin)}`}` }),
        lecteur(d, "l'article", nomFichier(d.titre), 'dossier', d.titre),
        d.alerte ? h('p', { className: 'desaccord', textContent: d.alerte }) : '',
        h('p', { className: 'sansIa' }, d.mode ? `Rédigé par ${d.mode} à partir des articles, puis vérifié.${/^gemini|^claude|^gpt/.test(d.mode) ? '' : ' Ce petit modèle local peut se tromper : relis avant de rendre.'}` : d.alerte ? 'En attendant, ces textes sont des phrases recopiées des articles. ' : 'Sans IA branchée, ces textes sont des phrases recopiées des articles. ',
          !d.mode && h('button', { className: 'lien', textContent: 'Brancher une IA', onclick: reglerIa })));
      if (d.bref) tete.append(h('p', { className: 'bref', textContent: d.bref, ...sens(d.langue) }));
      if (cote) {
        const ligne = (nom, cle) => h('tr', {}, h('th', { textContent: nom, scope: 'row' }), ...d.chiffres.map(x => h('td', { textContent: x[cle] })));
        tete.append(h('table', { className: 'tableau' }, h('thead', {}, h('tr', {}, h('td'), ...d.chiffres.map(x => h('th', { textContent: x.nom, scope: 'col' })))),
          h('tbody', {}, ligne('Articles', 'articles'), ligne('Journaux', 'journaux'), ligne('Ton', 'ton'), ligne('Thèmes', 'themes'))));
      } else if (d.articles.length > 1) tete.append(h('nav', { ariaLabel: 'Sommaire' }, ...d.articles.map((c, i) => h('button', { textContent: c.titre, ...sens(c.langue), onclick: () => chapitres.children[i].scrollIntoView({ behavior: 'smooth' }) }))));
      if (d.style === 'instagram') tete.append(copier(d));
      pied.append(...retouche(d, outils));
      const champ = h('input', { ariaLabel: 'Question sur ce sujet', placeholder: 'Une question sur ce sujet', maxLength: 300 }), reponse = h('p', { className: 'texte' });
      reponse.setAttribute('aria-live', 'polite');
      const poser = h('form', { className: 'saisie' }, champ, h('button', { textContent: 'Demander' }));
      poser.onsubmit = async e => {
        e.preventDefault();
        const q = champ.value.trim();
        if (!q) return;
        reponse.textContent = 'Je relis les articles.';
        let texte = '', sources = [];
        try {
          for await (const r of demanderSur(q, d.sujet || d.titre)) {
            if (r.type === 'sources') sources = r.sources;
            else if (r.type === 'texte') { texte += r.texte; reponse.replaceChildren(...avecCitations(texte, sources, ouvrirArticle)); }
          }
        } catch (err) { reponse.textContent = `Impossible de répondre. ${err.message}`; }
      };
      pied.append(h('h3', { textContent: 'Pose une question' }), poser, reponse);
      if (d.autres.length) pied.append(h('h3', { textContent: 'À lire aussi' }), h('ul', {}, ...d.autres.map(source)));
    },
  };
}

// Un post se colle dans Instagram : sans les numéros des sources
function copier(d) {
  const b = h('button', { className: 'pdf', textContent: 'Copier le post' });
  b.onclick = async () => {
    const texte = d.articles.map(a => a.texte.replace(/\s*\[\d+\]/g, '')).join('\n\n');
    try { await navigator.clipboard.writeText(texte); b.textContent = 'Copié'; } catch { b.textContent = 'La copie est bloquée : sélectionne le texte'; }
    setTimeout(() => { b.textContent = 'Copier le post'; }, 3000);
  };
  return b;
}

// Modifier l'article par une consigne libre, avec retour à la version d'avant
let precedent = null;
function retouche(d, outils) {
  const champ = h('input', { ariaLabel: "Ce que l'IA doit changer", placeholder: 'Plus court, plus simple, en anglais', maxLength: 300 });
  const message = h('p', { className: 'range' }), bouton = h('button', { textContent: 'Modifier' });
  message.setAttribute('role', 'status');
  const avant = precedent, retablir = avant && h('button', { className: 'pdf', textContent: "Revenir à la version d'avant", onclick: () => { precedent = null; afficherDossier(avant, outils); } });
  precedent = null;
  const form = h('form', { className: 'saisie' }, champ, bouton);
  form.onsubmit = async e => {
    e.preventDefault();
    const consigne = champ.value.trim(), n = moi;
    if (!consigne) { champ.focus(); return; }
    bouton.disabled = true;
    message.textContent = "L'IA réécrit l'article.";
    try {
      for await (const r of modifier(d, consigne)) {
        if (n !== moi) return;
        if (r.type === 'etape') message.textContent = r.texte;
        else if (r.type === 'dossier') { precedent = d; afficherDossier(r.dossier, outils); return; }
      }
      message.textContent = "La réécriture s'est arrêtée. Réessaie.";
    } catch (err) {
      message.replaceChildren(err.message);
      if (/Branche une IA/.test(err.message)) message.append(' ', h('button', { type: 'button', className: 'lien', textContent: 'Brancher une IA', onclick: outils.reglerIa }));
    }
    bouton.disabled = false;
  };
  return [h('h3', { textContent: "Modifier avec l'IA" }), form, message, retablir].filter(Boolean);
}

/** L'écran de choix : le sujet, le style, la langue, et un deuxième sujet si on veut comparer. */
export function choisirArticle(sujet, outils) {
  moi++;
  taire();
  const duo = sujet.match(/^(.+?)\s+(?:contre|vs\.?)\s+(.+)$/i);
  const champ = h('input', { id: 'sujetArticle', value: duo ? duo[1] : sujet, maxLength: 120, ariaLabel: 'Sujet', autocomplete: 'off' });
  const autre = h('input', { value: duo ? duo[2] : '', maxLength: 60, placeholder: 'Le deuxième sujet', ariaLabel: 'Deuxième sujet', autocomplete: 'off' });
  const zoneAutre = h('div', { className: 'saisie', hidden: !duo }, autre), options = rangeesDeChoix(async () => { await outils.reglerIa(options.rafraichir); });
  const ecrire = h('button', { className: 'ecrire', textContent: duo ? 'Comparer' : "Écrire l'article" });
  const comparer = h('button', { type: 'button', className: 'lien', textContent: duo ? 'Un seul sujet' : 'Comparer avec un autre sujet' });
  const style = () => options.zone.querySelector('fieldset');
  const basculer = () => {
    const deux = !zoneAutre.hidden;
    style().hidden = deux; // une comparaison a sa propre forme
    comparer.textContent = deux ? 'Un seul sujet' : 'Comparer avec un autre sujet';
    ecrire.textContent = deux ? 'Comparer' : "Écrire l'article";
  };
  comparer.onclick = () => { zoneAutre.hidden = !zoneAutre.hidden; basculer(); if (!zoneAutre.hidden) autre.focus(); };
  const form = h('form', { className: 'choixArticle' }, h('div', { className: 'saisie' }, champ), zoneAutre, comparer, options.zone, ecrire);
  form.onsubmit = e => {
    e.preventDefault();
    const s = champ.value.trim(), contre = zoneAutre.hidden ? '' : autre.value.trim();
    if (!s) { champ.focus(); return; }
    if (!zoneAutre.hidden && !contre) { autre.focus(); return; }
    ouvrirDossier({ sujet: s, contre, ...options.lire() }, outils);
  };
  $('dossier').replaceChildren(h('div', { className: 'papier page' }, croix("l'article", outils.retour),
    h('button', { className: 'retour', textContent: 'Retour', onclick: outils.retour }), h('h2', { className: 'petit', textContent: 'Ton article' }), form));
  $('dossier').scrollTop = 0;
  basculer();
  ecrire.focus({ preventScroll: true });
}

async function ouvrirDossier(choix, outils) {
  const maj = s => s[0].toUpperCase() + s.slice(1);
  const n = ++moi, p = page(choix.contre ? `${maj(choix.sujet)} contre ${maj(choix.contre)}` : maj(choix.sujet), outils);
  let fini = false;
  try {
    for await (const e of dossier(choix)) {
      if (n !== moi) return;
      if (e.type === 'etape') p.etape.textContent = e.texte;
      else if (e.type === 'galaxie') await outils.galaxieChangee();
      else if (e.type === 'chapitre') p.chapitre(e.chapitre);
      else if (e.type === 'dossier') { p.fin(e.dossier); fini = true; }
    }
    if (!fini) throw new Error('La connexion avec le site a été coupée.');
  } catch (err) {
    if (n !== moi) return;
    p.etape.className = '';
    p.etape.replaceChildren(`L'article n'a pas pu être fait. ${err.message} `, h('button', { className: 'lien', textContent: 'Réessayer', onclick: () => ouvrirDossier(choix, outils) }));
  }
}
// Un dossier de l'historique
export function afficherDossier(d, outils) {
  moi++;
  const p = page(d.titre, outils);
  d.articles.forEach(p.chapitre);
  p.fin(d);
}
export const quitterDossier = () => taire();
