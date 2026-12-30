// Dicter son sujet au micro (Chrome et Edge). La voix est transformée en texte par le navigateur.
const Reconnaissance = self.SpeechRecognition || self.webkitSpeechRecognition;
const ERREURS = {
  'not-allowed': "Le micro est bloqué. Autorise-le avec l'icône à gauche de l'adresse du site.",
  'service-not-allowed': 'Ce navigateur bloque la dictée. Essaie avec Chrome ou Edge.',
  'audio-capture': 'Aucun micro trouvé. Branche un micro ou vérifie les réglages de Windows.',
  'no-speech': "Je n'ai rien entendu. Réessaie en parlant plus près du micro.",
  network: 'La dictée demande une connexion Internet.',
};

export function brancherMicro(bouton, champ, message, chercher) {
  let ecoute = null;
  const dire = t => { message.textContent = t; message.hidden = !t; };
  bouton.onclick = () => {
    if (ecoute) { ecoute.stop(); return; }
    if (!Reconnaissance) { dire('Ce navigateur ne sait pas écouter. Essaie avec Chrome ou Edge.'); return; }
    let final = '', erreur = '';
    const r = ecoute = new Reconnaissance();
    const fin = () => { ecoute = null; bouton.classList.remove('ecoute'); bouton.setAttribute('aria-pressed', 'false'); };
    r.lang = 'fr-FR';
    r.interimResults = true;
    r.onresult = e => {
      const texte = [...e.results].map(x => x[0].transcript).join(' ');
      champ.value = texte;
      if (e.results[e.results.length - 1].isFinal) final = texte;
    };
    r.onerror = e => { erreur = ERREURS[e.error] || (e.error === 'aborted' ? '' : 'La dictée a échoué. Écris ton sujet.'); };
    r.onend = () => {
      fin();
      const sujet = final.trim().replace(/[.!]$/, '');
      dire(sujet ? '' : erreur || ERREURS['no-speech']);
      if (sujet) { champ.value = sujet; chercher(sujet); }
    };
    bouton.classList.add('ecoute');
    bouton.setAttribute('aria-pressed', 'true');
    dire('Parle maintenant.');
    try { r.start(); } catch { fin(); dire('La dictée a échoué. Écris ton sujet.'); }
  };
}
