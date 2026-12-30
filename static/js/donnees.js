// Accès aux données. Trois situations :
// 1. le serveur Python répond (projet lancé sur un PC) ;
// 2. page en ligne avec Claude : vrais articles trouvés sur le web (enligne.js) ;
// 3. page en ligne sans Claude : seulement les articles d'exemple.
import { calculer, mots } from './carte.js';
import { brancher, branche, lireMemoire, chercherSurLeWeb, repondreAvecClaude, preparerJournal, estFictif } from './enligne.js';
import { pause } from './outils.js';

export let demo = false;
let etat = null, pret = null;

export async function lireEtat() {
  if (!demo) {
    try {
      const r = await fetch('api/etat');
      if (r.ok && r.headers.get('content-type')?.includes('json')) return await r.json();
    } catch { /* pas de serveur */ }
    demo = true;
    pret = brancher();
    const vrais = lireMemoire();
    const r = await fetch('demo/etat.json');
    if (!r.ok) throw new Error('Données introuvables');
    etat = await r.json();
    if (vrais.length) etat = { ...etat, ...calculer(vrais), redaction: null };
  }
  return etat;
}

// Lit un flux d'événements envoyé par le serveur (Server-Sent Events)
async function* flux(url, options) {
  const r = await fetch(url, options);
  if (!r.ok) throw new Error(`Erreur du serveur (${r.status})`);
  const lecteur = r.body.getReader(), texte = new TextDecoder();
  let reste = '';
  for (;;) {
    const { done, value } = await lecteur.read();
    if (done) return;
    reste += texte.decode(value, { stream: true });
    const blocs = reste.split('\n\n');
    reste = blocs.pop();
    for (const b of blocs) {
      const e = JSON.parse(b.slice(6));
      if (e.type === 'erreur') throw new Error(e.texte);
      yield e;
    }
  }
}

export const collecter = (sujet, exemple) => flux(`api/collecte?sujet=${encodeURIComponent(sujet)}&demo=${exemple}`);
export const demander = q => (demo ? demanderEnLigne(q) : flux(`api/question?q=${encodeURIComponent(q)}`));
export const dossier = choix => flux(`api/dossier?${new URLSearchParams(choix)}`);
const enJson = corps => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) });
export const modifier = (doc, consigne) => flux('api/modifier', enJson({ doc, consigne }));
export const expliquer = (mot, contexte, langue) => appel('expliquer', enJson({ mot, contexte, langue }));
/** Le journal en PDF, fabriqué par le serveur (src/rapport.py). */
export async function pdf(journal) {
  const r = await fetch('api/pdf', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(journal) });
  if (!r.ok) throw new Error(`Erreur du serveur (${r.status})`);
  return r.blob();
}
export const rediger = (sujet, choix) => (demo ? redigerEnLigne(sujet) : flux(`api/redaction?${new URLSearchParams({ sujet, ...choix })}`));
const appel = async (chemin, options) => {
  const r = await fetch(`api/${chemin}`, options);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Erreur du serveur (${r.status})`);
  return r.json();
};
export const historique = () => appel('historique');
export const lireDocument = id => appel(`document/${id}`);
export const demanderSur = (q, sujet) => flux(`api/question?q=${encodeURIComponent(q)}&sujet=${encodeURIComponent(sujet)}`);
const poster = (chemin, corps) => appel(chemin, enJson(corps));
export const lireCollectes = () => appel('collectes');
export const creerCollecte = nom => poster('collectes', { nom });
export const ranger = (id, article) => poster(`collectes/${id}`, article);
export const lireRange = id => appel(`collectes/article/${id}`);
export const quelleIa = () => appel('ia');
export const brancherIa = cle => poster('ia', { cle });
export const effacer = chemin => appel(chemin, { method: 'DELETE' });

async function* redigerEnLigne(sujet) {
  await pret;
  const pris = new Set(etat.articles.filter(a => !sujet || a.topic === sujet).map(a => a.id));
  const garde = !sujet ? etat : { ...etat, articles: etat.articles.filter(a => pris.has(a.id)),
    evenements: etat.evenements.map(e => ({ ...e, articles: e.articles.filter(i => pris.has(i)) })).filter(e => e.articles.length) };
  if (branche() && !estFictif(etat)) yield* preparerJournal(garde, (q, k) => chercher(q, k).map(x => x[0]).filter(a => pris.has(a.id)));
  else if (etat.redaction) yield* etat.redaction;
  else throw new Error('Claude est nécessaire pour préparer le journal avec de vrais articles.');
}

// ---------- Recherche BM25 dans les articles de la page ----------
function bm25(question, textes) {
  const docs = textes.map(mots), moyenne = docs.reduce((s, d) => s + d.length, 0) / docs.length || 1;
  const scores = docs.map(() => 0);
  for (const m of new Set(mots(question))) {
    const tf = docs.map(d => d.filter(x => x === m).length), df = tf.filter(Boolean).length;
    const idf = Math.log(1 + (docs.length - df + 0.5) / (df + 0.5));
    tf.forEach((f, i) => { scores[i] += idf * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * docs[i].length / moyenne)); });
  }
  return scores;
}
const meilleurs = (scores, k) => scores.map((s, i) => [s, i]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).slice(0, k);
const texteDe = a => `${a.category}. ${a.topic || ''}. ${a.title}. ${a.summary} ${a.content || ''}`;
const chercher = (q, k) => meilleurs(bm25(q, etat.articles.map(texteDe)), k).map(([s, i]) => [etat.articles[i], s]);

const OUTILS = new Set(mots('quoi quel quelle quels quelles comment pourquoi quand combien dit passe parle nouvelles neuf actualité actualités infos info news sujet presse article sait savoir donne moi peux tu je sur aujourd hui été être avoir fait'));

async function* demanderEnLigne(q) {
  await pret;
  if (branche()) {
    const cles = [...new Set(mots(q))].filter(m => !OUTILS.has(m));
    const pleins = estFictif(etat) ? [] : etat.articles.filter(a => { const t = new Set(mots(texteDe(a))); return cles.length && cles.every(m => t.has(m)); });
    if (pleins.length >= 2) { yield* repondreAvecClaude(q, chercher(q, 6).map(x => x[0])); return; }
    for await (const e of chercherSurLeWeb(q, etat)) {
      if (e.type === 'galaxie') etat = e.etat;
      yield e;
    }
    return;
  }
  const sources = chercher(q, 5).map(x => x[0]);
  if (!sources.length) { yield { type: 'vide' }; return; }
  yield { type: 'sources', sources };
  const phrases = sources.flatMap((s, i) => `${s.summary} ${s.content || ''}`.split(/(?<=[.!?])\s+/).filter(Boolean).map(p => [p, i + 1]));
  const notes = bm25(q, phrases.map(p => p[0])), seuil = Math.max(...notes, 0) * 0.35;
  const choix = meilleurs(notes.map(n => (n > seuil ? n : 0)), 3).map(x => phrases[x[1]]).sort((a, b) => a[1] - b[1]);
  // La question est un thème, pas une phrase : un aperçu des trois premiers articles
  if (!choix.length) sources.slice(0, 3).forEach((s, i) => choix.push([s.summary.split(/(?<=[.!?])\s+/)[0] || s.title, i + 1]));
  await pause(600);
  for (const m of choix.map(([p, i]) => `${p} [${i}]`).join(' ').split(/(?<=\s)/)) { yield { type: 'texte', texte: m }; await pause(24); }
  yield { type: 'fin', mode: "extraits des articles d'exemple, sans IA" };
}
