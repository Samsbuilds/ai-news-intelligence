// Les collectes : des dossiers personnels où l'on range les articles à garder.
import { $, h, pluriel, croix, cleSujet, quand, supprimer } from './outils.js';
import { lecteur } from './lecteur.js';
import { nomFichier } from './outils.js';
import { demo, lireCollectes, creerCollecte, ranger, lireRange, effacer } from './donnees.js';

let connues = [], prevenir = () => {};
/** quand(liste) est appelée à chaque changement, pour la liste affichée dans la galaxie. */
export function suivreCollectes(f) { prevenir = f; return rafraichir(); }
async function rafraichir() {
  if (demo) return;
  connues = await lireCollectes();
  prevenir(connues);
}

/** Bouton « Ajouter à une collecte » : la collecte du même nom est proposée d'abord. */
export function boutonRanger(type, titre, doc) {
  const zone = h('div', { className: 'ranger' }), message = h('p', { className: 'range' });
  message.setAttribute('role', 'status');
  const nomme = doc.sujet || doc.titre || titre;
  const ajouter = async (id, nom) => {
    try {
      const { nouveau } = await ranger(id, { type, titre, contenu: doc });
      message.textContent = nouveau ? `Ajouté à la collecte « ${nom} ».` : `Il était déjà dans « ${nom} ».`;
      choix.hidden = true;
      await rafraichir();
    } catch (e) { message.textContent = `Pas ajouté. ${e.message}`; }
  };
  const choix = h('div', { className: 'choixCollecte', hidden: true });
  const bouton = h('button', { className: 'pdf', textContent: 'Ajouter à une collecte' });
  bouton.onclick = async () => {
    message.textContent = '';
    choix.hidden = !choix.hidden;
    if (choix.hidden) return;
    try { await rafraichir(); } catch (e) { message.textContent = e.message; }
    const pareil = c => cleSujet(c.nom) === cleSujet(nomme);
    const nom = h('input', { ariaLabel: 'Nom de la nouvelle collecte', placeholder: 'Nom d\'une nouvelle collecte', maxLength: 60, value: connues.some(pareil) || nomme.length > 40 ? '' : nomme });
    const form = h('form', {}, nom, h('button', { textContent: 'Créer et ajouter' }));
    form.onsubmit = async e => {
      e.preventDefault();
      if (!nom.value.trim()) { nom.focus(); return; }
      try { await ajouter((await creerCollecte(nom.value.trim())).id, nom.value.trim()); } catch (err) { message.textContent = err.message; }
    };
    choix.replaceChildren(connues.length ? h('p', { textContent: 'Choisis une collecte, ou crée-en une.' }) : h('p', { textContent: "Tu n'as pas encore de collecte. Crée la première." }), ...[...connues].sort((a, b) => pareil(b) - pareil(a)).map(c => h('button', { textContent: c.nom, onclick: () => ajouter(c.id, c.nom) })), form);
  };
  zone.append(bouton, message, choix);
  return zone;
}

const GENRES = { dossier: 'Article', journal: 'Journal', article: 'Article de presse', reponse: 'Réponse' };

/** La page « Collectes ». ouverte : la collecte à montrer en premier. */
export async function ouvrirCollectes({ chercher, rouvrir, fermer }, ouverte) {
  const nom = h('input', { ariaLabel: 'Nom de la collecte', placeholder: 'Par exemple : Réseaux sociaux', maxLength: 60 });
  const form = h('form', { className: 'saisie' }, nom, h('button', { textContent: 'Créer' }));
  const zone = h('div'), message = h('p', { className: 'range' });
  message.setAttribute('role', 'status');
  const encore = id => ouvrirCollectes({ chercher, rouvrir, fermer }, id);
  form.onsubmit = async e => {
    e.preventDefault();
    if (!nom.value.trim()) { nom.focus(); return; }
    try { await encore((await creerCollecte(nom.value.trim())).id); } catch (err) { message.textContent = err.message; }
  };
  $('collectes').replaceChildren(h('div', { className: 'papier page' }, croix('les collectes', fermer), h('h2', { textContent: 'Mes collectes' }),
    h('p', { className: 'texte', textContent: 'Une collecte est un dossier à toi. Crée-la, cherche un sujet, puis range dedans les articles que tu veux garder.' }), form, message, zone));
  try { await rafraichir(); } catch (e) { zone.textContent = `Les collectes n'ont pas pu être lues. ${e.message}`; return; }
  zone.replaceChildren(...[...connues].sort((a, b) => (b.id === ouverte) - (a.id === ouverte)).map(c => h('article', { className: 'ligneHistorique' },
    h('h3', { textContent: c.nom }),
    h('p', { className: 'meta', textContent: c.articles.length ? pluriel(c.articles.length, 'article') : 'Vide pour le moment' }),
    c.articles.length > 0 && h('ul', {}, ...c.articles.map(a => h('li', {},
      h('button', { textContent: a.titre, onclick: async () => rouvrir(await lireRange(a.id)) }),
      h('span', { textContent: `${GENRES[a.type] || 'Article'}, ${quand(a.cree)}` }),
      lecteur(async () => (await lireRange(a.id)).contenu, "l'article", nomFichier(a.titre)),
      supprimer('Retirer de la collecte', async () => { await effacer(`collectes/article/${a.id}`); await encore(c.id); })))),
    h('div', { className: 'actions' },
      h('button', { textContent: `Chercher « ${c.nom} »`, onclick: () => chercher(c.nom) }),
      supprimer('Supprimer la collecte', async () => { await effacer(`collectes/${c.id}`); await encore(); })))));
}
