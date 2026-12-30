// Le petit écran de choix avant d'écrire : le style et la langue. Le dernier choix est gardé.
import { h } from './outils.js';
import { quelleIa } from './donnees.js';

const STYLES = [['detaillee', 'Détaillée'], ['courte', 'Courte'], ['simple', 'Explique-moi simplement'], ['instagram', 'Post Instagram']];
const LANGUES = [['fr', 'Français'], ['ar', 'العربية'], ['en', 'English']];
let numero = 0, choix = { style: 'detaillee', langue: 'fr' };
try { choix = { ...choix, ...JSON.parse(localStorage.getItem('choix')) }; } catch { /* premier passage */ }

/** Deux rangées de boutons. lire() donne le choix ; ce que l'IA branchée ne sait pas faire est désactivé et expliqué. */
export function rangeesDeChoix(reglerIa) {
  numero++;
  const zone = h('div', { className: 'options' }), note = h('p', { className: 'noteIa' });
  const groupe = (nom, cle, valeurs) => h('fieldset', {}, h('legend', { textContent: nom }), ...valeurs.map(([v, texte]) => {
    const b = h('input', { type: 'radio', name: `${cle}${numero}`, value: v });
    b.dataset.cle = cle;
    b.onchange = () => { choix[cle] = v; try { localStorage.setItem('choix', JSON.stringify(choix)); } catch { /* navigation privée */ } };
    return h('label', {}, b, h('span', { textContent: texte }));
  }));
  zone.append(groupe('Style', 'style', STYLES), groupe('Langue', 'langue', LANGUES), note);
  const appliquer = ia => {
    const possible = b => (!ia ? true : !ia.nom ? ['detaillee', 'courte', 'fr'].includes(b.value) : !(ia.lent && b.value === 'ar'));
    const boutons = [...zone.querySelectorAll('input')];
    for (const b of boutons) { b.disabled = !possible(b); b.checked = b.value === choix[b.dataset.cle] && !b.disabled; }
    for (const [cle, v] of [['style', 'detaillee'], ['langue', 'fr']]) if (!boutons.some(b => b.dataset.cle === cle && b.checked)) boutons.find(b => b.value === v).checked = true;
    note.replaceChildren(...(!ia || (ia.nom && !ia.lent) ? [] : [ia.nom ? `${ia.nom} écrit mal l'arabe. Avec Gemini, l'arabe est disponible. ` : 'Les autres choix demandent une IA qui écrit. ',
      h('button', { type: 'button', className: 'lien', textContent: 'Brancher une IA', onclick: reglerIa })]));
  };
  const rafraichir = () => quelleIa().then(appliquer).catch(() => appliquer(null));
  appliquer(null);
  rafraichir();
  const coche = cle => zone.querySelector(`input[data-cle=${cle}]:checked`).value;
  return { zone, rafraichir, lire: () => ({ style: coche('style'), langue: coche('langue') }) };
}
