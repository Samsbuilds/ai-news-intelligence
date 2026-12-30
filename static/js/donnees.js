// Accès aux données : le serveur Python s'il répond, sinon la démonstration embarquée.
export let demo = false;
let etatDemo = null;

export async function lireEtat() {
  try {
    const r = await fetch('api/etat');
    if (r.ok && r.headers.get('content-type')?.includes('json')) return await r.json();
  } catch { /* pas de serveur : on passe à la démonstration */ }
  const r = await fetch('demo/etat.json');
  if (!r.ok) throw new Error('Données introuvables');
  demo = true;
  return etatDemo = await r.json();
}

// Lit un flux d'événements envoyé par le serveur (Server-Sent Events)
async function* flux(url) {
  const r = await fetch(url);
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
export const demander = q => (demo ? demanderDemo(q) : flux(`api/question?q=${encodeURIComponent(q)}`));

// --- Démonstration sans serveur : recherche BM25 et réponse par extraits, dans le navigateur ---
const VIDES = new Set(('le la les un une des de du et ou à au aux en dans sur pour par avec est sont a ont qui que '
  + 'ce cette ces son sa ses leur leurs il elle ils elles on se ne pas plus d l s n qu c').split(' '));
const mots = t => (t.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).filter(m => !VIDES.has(m) && m.length > 1).map(m => m.slice(0, 6));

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
const pause = ms => new Promise(r => setTimeout(r, ms));

async function* demanderDemo(q) {
  const arts = etatDemo.articles;
  const top = meilleurs(bm25(q, arts.map(a => `${a.title}. ${a.summary} ${a.content}`)), 5);
  const sources = top.map(([s, i]) => ({ ...arts[i], bm25: Math.round(s * 100) / 100 }));
  yield { type: 'sources', sources };
  const phrases = sources.flatMap((s, i) => `${s.summary} ${s.content}`.split(/(?<=[.!?])\s+/).filter(Boolean).map(p => [p, i + 1]));
  const notes = bm25(q, phrases.map(p => p[0])), seuil = Math.max(...notes, 0) * 0.35;
  const choix = phrases.length ? meilleurs(notes.map(n => (n > seuil ? n : 0)), 3).map(x => phrases[x[1]]).sort((a, b) => a[1] - b[1]) : [];
  const texte = choix.length ? choix.map(([p, i]) => `${p} [${i}]`).join(' ')
    : "Je n'ai rien trouvé là-dessus dans les articles d'exemple. Essaie avec d'autres mots.";
  await pause(900);
  for (const m of texte.split(/(?<=\s)/)) { yield { type: 'texte', texte: m }; await pause(28); }
  yield { type: 'fin', mode: 'extraits, sans LLM' };
}
