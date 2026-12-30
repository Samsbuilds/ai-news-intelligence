// Fenêtre « IA qui écrit » : brancher Gemini avec une clé gratuite, ou voir le modèle local.
import { $, h, croix } from './outils.js';
import { quelleIa, brancherIa, effacer } from './donnees.js';

export async function ouvrirIa(change) {
  const boite = $('ia'), fermer = () => boite.close();
  const zone = h('div', {}, h('p', { textContent: 'Un instant.' }));
  boite.replaceChildren(croix('la fenêtre', fermer), h('h2', { textContent: 'IA qui écrit' }), zone);
  if (!boite.open) boite.showModal();
  let ia;
  try { ia = await quelleIa(); } catch (e) { zone.replaceChildren(h('p', { textContent: `Le site ne répond pas. ${e.message}` })); return; }
  const message = h('p', { className: 'alerte', textContent: ia.alerte, hidden: !ia.alerte });
  message.setAttribute('role', 'status');
  const saisie = h('input', { type: 'password', id: 'cleIa', autocomplete: 'off', placeholder: 'Colle ta clé ici', ariaLabel: 'Clé Gemini' });
  const essayer = h('button', { textContent: 'Tester et enregistrer' });
  const formulaire = h('form', {}, saisie, essayer);
  formulaire.onsubmit = async e => {
    e.preventDefault();
    if (!saisie.value.trim()) { saisie.focus(); return; }
    essayer.disabled = true;
    essayer.textContent = 'Test en cours';
    try {
      await brancherIa(saisie.value.trim());
      await change();
      await ouvrirIa(change);
    } catch (err) { message.hidden = false; message.textContent = err.message; }
    essayer.disabled = false;
    essayer.textContent = 'Tester et enregistrer';
  };
  zone.replaceChildren(...[
    h('p', { className: 'etatIa', textContent: ia.nom ? `C'est ${ia.nom} qui écrit.` : "Aucune IA n'est branchée. Le site recopie des phrases exactes des articles." }),
    message,
    h('h3', { textContent: 'Gemini, gratuit' }),
    ia.cle
      ? h('p', {}, 'Ta clé est enregistrée sur cet ordinateur. ', h('button', { className: 'lien', textContent: 'Retirer la clé', onclick: async () => { await effacer('ia'); await change(); await ouvrirIa(change); } }))
      : h('ol', {},
        h('li', {}, 'Ouvre ', h('a', { href: 'https://aistudio.google.com/apikey', target: '_blank', rel: 'noopener', textContent: 'Google AI Studio' }), ' avec ton compte Google.'),
        h('li', { textContent: 'Crée une clé API et copie-la.' }),
        h('li', { textContent: 'Colle-la ci-dessous.' })),
    !ia.cle && formulaire,
    h('p', { className: 'meta', textContent: "La clé reste dans le dossier du projet, sur cet ordinateur. Ne donne pas ce dossier avec ta clé. Les textes des articles et tes questions partent chez Google, qui peut s'en servir pour améliorer ses produits avec l'offre gratuite." }),
    h('h3', { textContent: 'Ollama, sans Internet' }),
    ia.local ? h('p', { textContent: `${ia.local} est prêt. ${ia.cle ? 'Il prend le relais si Gemini ne répond plus.' : 'Il est plus lent que Gemini.'}` })
      : h('p', {}, 'Facultatif. Installe ', h('a', { href: 'https://ollama.com/download', target: '_blank', rel: 'noopener', textContent: 'Ollama' }), ', puis tape dans un terminal : ', h('code', { textContent: 'ollama pull qwen2.5:3b' })),
  ].filter(Boolean));
}
