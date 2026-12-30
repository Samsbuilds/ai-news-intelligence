// Sélectionner un mot dans un article : une bulle propose de l'expliquer.
import { h, croix } from './outils.js';
import { expliquer, demo } from './donnees.js';

let bulle = null;
const fermer = () => { bulle?.remove(); bulle = null; };

export function brancherExplications() {
  if (demo) return;
  const regarder = e => bulle?.contains(e.target) || setTimeout(() => {
    const s = getSelection(), mot = s.toString().trim();
    if (bulle?.contains(s.anchorNode)) return;
    const el = s.anchorNode?.parentElement;
    if (!mot || mot.length > 70 || !/\p{L}{2}/u.test(mot) || !el?.closest('.papier,#fiche') || el.closest('button,form,.croix')) { if (bulle && !bulle.dataset.reponse) fermer(); return; }
    fermer();
    const r = s.getRangeAt(0).getBoundingClientRect();
    const phrase = el.closest('p,h2,h3')?.textContent || mot;
    const debut = Math.max(0, phrase.indexOf(mot) - 250);
    bulle = h('div', { className: 'bulle', role: 'dialog', ariaLabel: `Expliquer ${mot}` });
    const place = () => {
      bulle.style.left = `${Math.max(8, Math.min(r.left, innerWidth - bulle.offsetWidth - 8))}px`;
      bulle.style.top = `${r.bottom + 8 + bulle.offsetHeight < innerHeight ? r.bottom + 8 : Math.max(8, r.top - bulle.offsetHeight - 8)}px`;
    };
    const bouton = h('button', { textContent: `Expliquer « ${mot.length > 32 ? `${mot.slice(0, 32)}…` : mot} »` });
    bouton.onpointerdown = e => e.preventDefault(); // garde la sélection
    bouton.onclick = async () => {
      const moi = bulle, texte = h('p', { textContent: 'Je cherche.' }), source = h('small');
      moi.dataset.reponse = '';
      texte.setAttribute('aria-live', 'polite');
      moi.replaceChildren(croix("l'explication", fermer), h('b', { textContent: mot }), texte, source);
      place();
      try {
        const e = await expliquer(mot, phrase.slice(debut, debut + 590), el.closest('[lang]')?.lang || 'fr');
        texte.textContent = e.texte;
        source.textContent = `D'après ${e.source}`;
      } catch (err) { texte.textContent = err.message; }
      if (moi === bulle) place();
    };
    bulle.append(bouton);
    document.body.append(bulle);
    place();
  });
  document.addEventListener('pointerup', regarder);
  document.addEventListener('keyup', e => { if (e.shiftKey || e.key === 'Shift') regarder(e); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && bulle) { fermer(); e.stopImmediatePropagation(); } }, true);
  document.addEventListener('scroll', e => { if (bulle && !bulle.contains(e.target)) fermer(); }, true);
}
