// Version en ligne (page claude.ai, sans serveur Python) : Claude cherche de vrais articles sur le web,
// répond avec les sources, et joue les quatre agents. Même logique que src/rag.py et src/agents.py.
import { calculer, mots } from './carte.js';
import { pluriel } from './outils.js';

const CLE = 'galaxie-articles-v1';
const THEMES = ['Technologie', 'Économie', 'Politique', 'Science', 'Société', 'Culture', 'Sport'];
let sample = null;

export async function brancher() {
  try {
    const s = await self.claude?.use('sample');
    if (s && (await s.limits()).webSearch) sample = s;
  } catch { sample = null; }
  return !!sample;
}
export const branche = () => !!sample;

// Transforme les morceaux reçus par onText en générateur
async function* couler(entree, options = {}) {
  const file = [];
  let reveil = () => {}, fini = false, erreur = null, resultat;
  sample(entree, { ...options, onText: ({ delta }) => { file.push(delta); reveil(); } })
    .then(r => { resultat = r; }, e => { erreur = e; }).finally(() => { fini = true; reveil(); });
  for (;;) {
    while (file.length) yield file.shift();
    if (fini) break;
    await new Promise(r => { reveil = r; });
  }
  if (erreur) throw new Error(messageErreur(erreur));
  return resultat;
}
function messageErreur(e) {
  if (e.code === 'not_granted') return "Tu n'as pas autorisé Claude à répondre sur cette page.";
  if (e.code === 'rate_limited') return 'Trop de demandes à la suite. Réessaie dans quelques minutes.';
  return "Claude n'a pas répondu. Réessaie dans un instant.";
}

// ---------- Mémoire : les vrais articles restent dans ce navigateur ----------
export function lireMemoire() {
  try { return JSON.parse(localStorage.getItem(CLE)) || []; } catch { return []; }
}
function garder(articles) {
  try { localStorage.setItem(CLE, JSON.stringify(articles.map(({ pos, voisins, groupe, ...a }) => a))); } catch { /* navigation privée */ }
}

const propre = u => { try { const x = new URL(u); return x.protocol.startsWith('http') ? x.host.replace(/^www\./, '') + x.pathname.replace(/\/$/, '') : ''; } catch { return ''; } };
const jourValide = j => (/^\d{4}-\d\d-\d\d$/.test(j) && !Number.isNaN(Date.parse(j)) ? j : null);
const aujourdhui = () => new Date().toLocaleDateString('sv');

/** Cherche de vrais articles, répond, et ajoute les articles à la galaxie. */
export async function* chercherSurLeWeb(q, etat) {
  yield { type: 'etape', texte: `Claude cherche de vrais articles sur « ${q} »` };
  const suite = couler(`Nous sommes le ${aujourdhui()}. Cherche sur le web de vrais articles de presse récents, en français si possible, sur ce sujet : « ${q} ».
Le sujet peut contenir des fautes ou tenir en un seul mot : interprète-le au mieux.

Réponds exactement dans ce format, sans rien avant :
Une réponse de 2 à 4 phrases en français simple, fondée uniquement sur les articles trouvés, avec leurs numéros entre crochets, par exemple [1]. Sans Markdown.
===
Un tableau JSON de 6 à 10 articles, dans l'ordre des numéros :
[{"titre":"titre exact","resume":"une ou deux phrases avec tes mots","source":"nom du journal","url":"adresse exacte trouvée par la recherche","date":"AAAA-MM-JJ","theme":"un thème parmi ${THEMES.join(', ')}","ton":0}]
"ton" va de -1 (très négatif) à 1 (très positif). N'invente aucun article ni aucune adresse.`, { webSearch: true });
  let tout = '', montre = 0, r;
  for (;;) {
    const { value, done } = await suite.next();
    if (done) { r = value; break; }
    tout += value;
    const fin = tout.indexOf('==='), visible = fin >= 0 ? fin : tout.length - 3;
    if (visible > montre) { yield { type: 'texte', texte: tout.slice(montre, visible) }; montre = visible; }
  }
  tout = r.text ?? tout;
  // Garde-fou : on ne garde que les articles dont l'adresse figure dans les résultats de la recherche
  const adresses = new Map((r.sources || []).map(s => [propre(s.url), s]));
  let liste = [];
  try { liste = JSON.parse(tout.slice(tout.indexOf('===') + 3).match(/\[[\s\S]*\]/)[0]); } catch { /* pas de JSON : on prend les résultats bruts */ }
  let trouves = liste.map(a => (a && adresses.has(propre(a.url)) ? a : null));
  if (!trouves.some(Boolean)) trouves = [...adresses.values()].slice(0, 10).map(s => ({ titre: s.title, url: s.url, resume: '' }));
  if (!trouves.some(Boolean)) {
    yield { type: 'sources', sources: [] };
    yield { type: 'fin', mode: "Claude, sans article vérifiable : à prendre avec prudence" };
    return;
  }
  const anciens = estFictif(etat) ? [] : etat.articles; // les exemples fictifs laissent la place aux vrais
  const parLien = new Map(anciens.map(a => [propre(a.link), a]));
  let id = Math.max(0, ...anciens.map(a => a.id));
  const sources = trouves.map(a => {
    if (!a) return null;
    const cle = propre(a.url);
    if (!parLien.has(cle)) {
      const ton = Math.max(-1, Math.min(1, Number(a.ton) || 0));
      parLien.set(cle, { id: ++id, title: String(a.titre || adresses.get(cle).title), summary: String(a.resume || ''), content: '',
        source: String(a.source || cle.split('/')[0]), link: a.url, day: jourValide(a.date) || aujourdhui(), topic: q,
        category: THEMES.includes(a.theme) ? a.theme : 'Société', sentiment_score: ton,
        sentiment: ton > 0.2 ? 'positif' : ton < -0.2 ? 'négatif' : 'neutre' });
    }
    return parLien.get(cle);
  });
  const articles = [...parLien.values()].slice(-140);
  garder(articles);
  yield { type: 'galaxie', etat: { ...etat, ...calculer(articles), redaction: null } };
  yield { type: 'sources', sources };
  yield { type: 'fin', mode: 'Claude, avec une recherche sur le web' };
}

export const estFictif = etat => etat.articles.every(a => a.link.includes('example.com'));

/** Réponse à partir des vrais articles déjà dans la galaxie. */
export async function* repondreAvecClaude(q, sources) {
  yield { type: 'sources', sources };
  yield* textes(couler(`Articles :\n${format(sources)}\n\nQuestion : ${q}\n\nRéponds en français, en 2 à 4 phrases simples, UNIQUEMENT avec ces articles, et cite-les avec [1], [2]. Si les sources se contredisent, dis-le. Pas de Markdown.`));
  yield { type: 'fin', mode: 'Claude, avec les articles de ta galaxie' };
}
async function* textes(suite) { for await (const t of suite) yield { type: 'texte', texte: t }; }
const format = s => s.map((a, i) => `[${i + 1}] (${a.source}, ${a.day}) ${a.title}. ${a.summary} ${a.content || ''}`).join('\n');

// ---------- Les quatre agents ----------
const dit = (agent, texte, ids) => ({ type: 'dit', agent, texte, ids });
async function json(demande) {
  const { text } = await sample(`${demande}\nRéponds uniquement avec du JSON valide.`);
  return JSON.parse(text.match(/\{[\s\S]*\}/)[0]);
}
const phrasesDe = t => (t.replace(/\s+/g, ' ').match(/.+?[.!?](?:\s*\[\d+\])*(?=\s|$)|.+$/g) || []).map(x => x.trim()).filter(Boolean);

export async function* preparerJournal(etat, chercher) {
  yield { type: 'debut', mode: 'Claude' };
  const sujets = [];
  const reste = [...etat.evenements];
  while (reste.length && sujets.length < 3) { // événements très couverts, thèmes variés
    const note = e => e.articles.length - 3 * sujets.some(s => s.categorie === e.categorie);
    reste.sort((a, b) => note(b) - note(a));
    sujets.push(reste.shift());
  }
  const parId = new Map(etat.articles.map(a => [a.id, a])), journal = [];
  yield dit('chef', `J'ai lu ${pluriel(etat.articles.length, 'article')}. Aujourd'hui, on couvre ${pluriel(sujets.length, 'sujet')}.`, sujets.flatMap(e => e.articles));
  for (const e of sujets) {
    yield { type: 'sujet', titre: e.titre, categorie: e.categorie, ids: e.articles, numero: sujets.indexOf(e) + 1, total: sujets.length };
    yield dit('chef', `Reporter, enquête sur ce sujet : « ${e.titre} ».`);
    const trouves = chercher(e.titre, 6).map(a => a.id);
    yield { type: 'outil', agent: 'reporter', outil: 'recherche en mémoire', requete: e.titre, ids: trouves };
    const memeSujet = parId.get(e.articles[0]).topic;
    const ids = [...new Set([...e.articles, ...trouves.filter(i => parId.get(i).topic === memeSujet)])].slice(0, 6);
    const sources = ids.map(i => parId.get(i));
    yield dit('reporter', `Je retiens ${sources.length} article${sources.length > 1 ? 's' : ''} de ${new Set(sources.map(s => s.source)).size} source${new Set(sources.map(s => s.source)).size > 1 ? 's' : ''}.`, ids);
    yield dit('redacteur', "J'écris un premier jet.");
    let texte = '', remarques = [], corrections = 0, phrases = [], controlees = 0, justes = 0;
    for (;;) {
      yield { type: 'page' };
      let nouveau = '';
      for await (const t of couler(`SOURCES :\n${format(sources)}\n\nSUJET : ${e.titre}\n\n${texte
        ? `Ton brouillon :\n${texte}\n\nLe vérificateur demande :\n- ${remarques.join('\n- ')}\n\nRéécris l'article en corrigeant ces points.`
        : 'Écris un article de presse de 4 phrases courtes, vivant et clair.'}
Utilise UNIQUEMENT les sources. Termine chaque phrase par sa source, par exemple [1]. Ni titre, ni liste, ni Markdown.`)) { nouveau += t; yield { type: 'ecrit', texte: t }; }
      texte = nouveau.trim();
      const morceaux = phrasesDe(texte);
      const refus = await json(`SOURCES :\n${format(sources)}\n\nPHRASES :\n${morceaux.map((m, i) => `${i}: ${m}`).join('\n')}

Tu es un vérificateur exigeant. Repère chaque phrase qui n'est pas entièrement soutenue par la source citée, qui exagère, ou qui donne un chiffre contredit par une autre source. Explique en 15 mots maximum.
Format : {"2": "raison"}. Si tout est juste : {}`).catch(() => null);
      if (!refus) { yield dit('verificateur', "Je n'ai pas pu contrôler ce texte, je préfère ne pas le valider."); phrases = []; break; }
      phrases = morceaux.map((m, i) => {
        const raison = refus[i] ? String(refus[i]) : /\[\d+\]/.test(m) ? null : 'Il manque la source.';
        return { texte: m, ok: !raison, raison };
      });
      yield { type: 'verdict', phrases };
      const mauvaises = phrases.filter(p => !p.ok);
      if (!mauvaises.length) { yield dit('verificateur', `${pluriel(phrases.length, 'phrase')} contrôlée${phrases.length > 1 ? 's' : ''}, tout est dans les sources.`); break; }
      if (corrections === 1) {
        yield dit('verificateur', `Il reste ${mauvaises.length} phrase${mauvaises.length > 1 ? 's' : ''} sans preuve.`);
        yield dit('chef', "On retire ce qui n'est pas prouvé.");
        phrases = phrases.filter(p => p.ok);
        yield { type: 'verdict', phrases };
        break;
      }
      corrections++;
      remarques = mauvaises.map(p => `« ${p.texte} » : ${p.raison}`);
      yield dit('verificateur', mauvaises.map(p => p.raison).join(' '));
      yield dit('redacteur', 'Bien vu, je corrige.');
    }
    if (!phrases.length) { yield dit('chef', "Pas assez de preuves : ce sujet n'est pas publié."); continue; }
    const article = { titre: e.titre, categorie: e.categorie, texte: phrases.map(p => p.texte).join(' '), corrections, fidelite: 1, sources };
    journal.push(article);
    yield dit('chef', 'Validé. On publie.');
    yield { type: 'publie', article };
  }
  yield { type: 'journal', date: aujourdhui(), articles: journal, audio: scriptAudio(journal) };
}

function scriptAudio(journal) {
  if (!journal.length) return [];
  const lignes = [{ voix: 0, texte: 'Bonjour et bienvenue dans votre journal.' }, { voix: 1, texte: `Au programme : ${journal.length} sujet${journal.length > 1 ? 's' : ''}.` }];
  journal.forEach((a, i) => {
    lignes.push({ voix: i % 2, texte: `${a.titre}.` });
    phrasesDe(a.texte).forEach((p, k) => lignes.push({ voix: (i + 1 + k) % 2, texte: p.replace(/\s*\[\d+\]/g, '') }));
  });
  return [...lignes, { voix: 0, texte: "C'est la fin de ce journal. Merci de votre écoute." }];
}
export { mots };
