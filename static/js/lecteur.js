// Écouter et télécharger : boutons partagés par le journal et par les dossiers.
import { h } from './outils.js';
import { boutonRanger } from './collectes.js';
import { demo, pdf } from './donnees.js';

let lecture = 0, finir = () => {};
export function taire() {
  lecture++;
  finir();
  finir = () => {};
  self.speechSynthesis?.cancel();
}
self.speechSynthesis?.getVoices(); // certains navigateurs chargent les voix au premier appel

/** Bouton qui fabrique et télécharge un PDF. dire(message) affiche le résultat. */
const contenu = doc => (typeof doc === 'function' ? doc() : doc); // un article rangé n'est lu qu'au clic
function lienPdf(doc, fichier, nom, dire = m => { b.textContent = m; }) {
  const b = h('button', { className: 'pdf', textContent: nom });
  b.onclick = async () => {
    b.disabled = true;
    b.textContent = 'Fabrication du PDF';
    try {
      const url = URL.createObjectURL(await pdf(await contenu(doc)));
      h('a', { href: url, download: `${fichier}.pdf` }).click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      b.textContent = nom;
      dire('Le PDF est dans tes téléchargements.');
    } catch (err) { b.textContent = nom; dire(`Le PDF n'a pas pu être fait. ${err.message}`); }
    b.disabled = false;
  };
  return b;
}

/** Barre « Écouter », « Télécharger en PDF » et « Ajouter à une collecte ». type et titre servent à ranger. doc.audio : [{ voix: 0 ou 1, texte }] */
export function lecteur(doc, quoi, fichier, type, titre) {
  const etiquette = `Écouter ${quoi}`;
  const bouton = h('button', { className: 'ecouter', textContent: etiquette });
  const texte = h('p', { textContent: 'Deux présentateurs, avec les voix de ton appareil.' });
  const versPdf = !demo && lienPdf(doc, fichier, 'Télécharger en PDF', m => { texte.textContent = m; });
  bouton.onclick = async () => {
    if (bouton.textContent === 'Arrêter') { taire(); return; }
    taire();
    ecouter((await contenu(doc)), { bouton, texte, etiquette });
  };
  return h('div', { className: 'lecteur' }, bouton, versPdf, !demo && type && boutonRanger(type, titre, doc), texte);
}

// Page en ligne : voix de Claude si elles sont disponibles
async function voixDeClaude(lignes, moi, texte, fini) {
  const tts = demo && await self.claude?.use('tts');
  if (!tts) return false;
  if (moi !== lecture) return true;
  const avant = finir;
  finir = () => { tts.stop(); avant(); };
  tts.onLine(({ id }) => { if (moi === lecture && lignes[id]) texte.textContent = lignes[id].texte; });
  try {
    await tts.speak(lignes.map((l, id) => ({ id: String(id), text: l.texte, voice: l.voix ? 'airy' : 'rounded' })), { language: 'fr' });
    fini('Fin de la lecture.');
    return true;
  } catch (e) {
    if (moi !== lecture) return true;
    finir = avant;
    return e.code === 'viewer_stopped';
  }
}

const ACCENTS = { fr: ['fr-FR', 'française'], ar: ['ar-SA', 'arabe'], en: ['en-US', 'anglaise'] };

async function ecouter({ audio: lignes, langue = 'fr' }, { bouton, texte, etiquette }) {
  const moi = lecture;
  bouton.textContent = 'Arrêter';
  finir = () => { bouton.textContent = etiquette; };
  const fini = message => { if (moi === lecture) { taire(); texte.textContent = message; } };
  if (await voixDeClaude(lignes, moi, texte, fini)) return;
  if (!self.speechSynthesis) { fini('Ce navigateur ne sait pas lire à voix haute.'); return; }
  if (!speechSynthesis.getVoices().length) await new Promise(r => { speechSynthesis.addEventListener('voiceschanged', r, { once: true }); setTimeout(r, 1500); });
  if (moi !== lecture) return;
  // Les voix « naturelles » d'abord, et deux voix différentes si possible
  const belle = v => /natural|premium|enhanced|siri/i.test(v.name), prenom = v => v?.name.split(' ')[0];
  const voix = speechSynthesis.getVoices().filter(v => v.lang.replace('_', '-').startsWith(langue)).sort((a, b) => belle(b) - belle(a));
  if (!voix.length && langue !== 'fr') {
    fini(`Ce navigateur n'a pas de voix ${ACCENTS[langue][1]}. Ouvre le site avec Microsoft Edge, ou ajoute la langue dans Windows : Paramètres, Heure et langue, Voix.`);
    return;
  }
  const duo = [voix[0], voix.find(v => prenom(v) !== prenom(voix[0]) && v.lang === voix[0].lang) || voix[1] || voix[0]];
  // Chrome se coupe sur les longues phrases : on les découpe aux virgules
  const bouts = lignes.flatMap(l => (l.texte.match(/.{1,170}(?:[,;:.!?…]\s|\s|$)/g) || [l.texte]).map(t => ({ ...l, texte: t.trim() }))).filter(l => l.texte);
  const dire = i => {
    if (moi !== lecture) return;
    if (i >= bouts.length) { fini(voix.length ? 'Fin de la lecture.' : 'Fin. Pour un bon accent, ajoute une voix française dans Windows.'); return; }
    const m = self.phraseLue = new SpeechSynthesisUtterance(bouts[i].texte), v = duo[bouts[i].voix];
    m.lang = v?.lang || ACCENTS[langue][0];
    if (v) m.voice = v;
    if (duo[0] === duo[1]) m.pitch = bouts[i].voix ? 1.25 : 0.85; // une seule voix : on change la hauteur
    // Si la voix ne démarre pas, on le dit au lieu de rester muet
    const garde = setTimeout(() => fini('La voix ne répond pas. Essaie avec Microsoft Edge, ou vérifie le son.'), 8000);
    m.onstart = () => clearTimeout(garde);
    m.onend = () => { clearTimeout(garde); dire(i + 1); };
    m.onerror = ev => { clearTimeout(garde); if (!['canceled', 'interrupted'].includes(ev.error)) fini('La lecture à voix haute a échoué sur cet appareil.'); };
    texte.textContent = bouts[i].texte;
    speechSynthesis.speak(m);
  };
  dire(0);
}
