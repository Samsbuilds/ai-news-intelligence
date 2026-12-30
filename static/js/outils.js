// Petits outils partagés par toutes les pages.
export const $ = id => document.getElementById(id);

// Fabrique un élément : le texte des articles passe toujours par textContent, jamais par du HTML
export const h = (tag, props = {}, ...enfants) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...enfants.flat().filter(x => x != null && x !== false));
  return e;
};
export const pause = ms => new Promise(r => setTimeout(r, ms));
export const jourCourt = j => new Date(`${j}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
export const jourLong = j => new Date(`${j}T12:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
export const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`;
export const virgule = (x, n = 2) => x.toFixed(n).replace('.', ',');

// Transforme les citations [1], [2] en boutons
export const avecCitations = (texte, sources, auClic) => texte.split(/(\[\d+\])/).filter(Boolean).map(m => {
  const s = /^\[\d+\]$/.test(m) && sources[m.slice(1, -1) - 1];
  return s ? h('button', { className: 'cite', textContent: m.slice(1, -1), title: s.title, onclick: () => auClic(s.id) }) : m;
});
