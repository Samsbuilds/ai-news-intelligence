// L'historique : chaque sujet cherché, avec ses journaux et ses dossiers.
import { $, h, pluriel, croix, quand, supprimer } from './outils.js';
import { historique, lireDocument, effacer } from './donnees.js';

export async function ouvrirHistorique({ voir, lireDossier, faireJournal, rouvrir, change, fermer }) {
  const page = h('div', { className: 'papier page' }, croix("l'historique", fermer), h('h2', { textContent: 'Historique' }));
  $('historique').replaceChildren(page);
  let sujets;
  try { sujets = await historique(); } catch (e) { page.append(h('p', { textContent: `L'historique n'a pas pu être lu. ${e.message}` })); return; }
  const recharger = async articlesRetires => { if (articlesRetires) await change(); await ouvrirHistorique({ voir, lireDossier, faireJournal, rouvrir, change, fermer }); };
  if (!sujets.length) page.append(h('p', { className: 'texte', textContent: 'Rien pour le moment. Cherche un sujet dans la galaxie, il apparaîtra ici.' }));
  page.append(...sujets.map(s => h('article', { className: 'ligneHistorique' },
    h('h3', { textContent: s.nom[0].toUpperCase() + s.nom.slice(1) }),
    h('p', { className: 'meta', textContent: [quand(s.vu), s.articles && pluriel(s.articles, 'article')].filter(Boolean).join(', ') }),
    s.documents.length > 0 && h('ul', {}, ...s.documents.map(d => h('li', {},
      h('button', { textContent: `${d.type === 'journal' ? 'Journal' : 'Article'} du ${quand(d.cree)}`, onclick: async () => rouvrir(await lireDocument(d.id)) }),
      supprimer('Supprimer', async () => { await effacer(`document/${d.id}`); await recharger(false); })))),
    h('div', { className: 'actions' },
      s.articles > 0 && h('button', { textContent: 'Voir dans la galaxie', onclick: () => voir(s.cle) }),
      s.cle && h('button', { textContent: 'Refaire l\'article', onclick: () => lireDossier(s.nom) }),
      h('button', { textContent: 'Nouveau journal', onclick: () => faireJournal(s.cle ? s.nom : '') }),
      s.cle && supprimer('Supprimer ce sujet', async () => { await effacer(`sujet/${encodeURIComponent(s.cle)}`); await recharger(true); })))));
}
