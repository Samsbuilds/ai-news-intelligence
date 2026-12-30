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
export const quand = d => (d ? new Date(d).toLocaleString('fr-FR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' }) : '');
// Supprimer demande un deuxième clic
export const supprimer = (texte, action) => {
  const b = h('button', { className: 'supprimer', textContent: texte });
  b.onclick = async () => {
    if (b.dataset.sur == null) {
      b.dataset.sur = '';
      b.textContent = 'Confirmer la suppression';
      setTimeout(() => { delete b.dataset.sur; b.textContent = texte; }, 4000);
      return;
    }
    b.disabled = true;
    await action();
  };
  return b;
};

/** Croix pour fermer une page ou un panneau : toujours visible, en haut à droite. */
export const croix = (quoi, action) => h('button', { className: 'croix', ariaLabel: `Fermer ${quoi}`, title: `Fermer ${quoi}`, textContent: '×', onclick: action });
export const cleSujet = t => (t || '').trim().toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/œ/g, 'oe').replace(/\s+/g, ' ');
export const virgule = (x, n = 2) => x.toFixed(n).replace('.', ',');

// Transforme les citations [1], [2] en boutons
export const avecCitations = (texte, sources, auClic) => texte.split(/(\[\d+\])/).filter(Boolean).map(m => {
  const s = /^\[\d+\]$/.test(m) && sources[m.slice(1, -1) - 1];
  return s ? h('button', { className: 'cite', textContent: m.slice(1, -1), title: s.title, onclick: () => auClic(s.id) }) : m;
});

/** Un seul article (de presse, du journal, ou une réponse) sous la forme attendue par l'écoute, le PDF et les collectes. */
export const docSeul = (titre, categorie, texte, sources, genre = 'article', langue = 'fr') => ({
  titre, date: new Date().toLocaleDateString('sv'), seul: true, genre, langue,
  articles: [{ titre, categorie, texte, langue, corrections: 0, divergences: [], sources: sources.map(({ id, title, source, link, day }) => ({ id, title, source, link, day })) }],
  audio: [titre, ...texte.replace(/\s*\[\d+\]/g, '').split(/(?<=[.!?…])\s+|\n+/)].filter(Boolean).map((t, i) => ({ voix: i ? 1 : 0, texte: t })),
});
export const nomFichier = titre => cleSujet(titre).replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').slice(0, 50);
