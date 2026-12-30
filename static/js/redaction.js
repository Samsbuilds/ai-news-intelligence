// La salle de rédaction : affiche en direct le travail des quatre agents (voir src/agents.py).
import { $, h, pause, jourLong, avecCitations, pluriel } from './outils.js';
import { rediger, demo } from './donnees.js';

const AGENTS = {
  chef: ['Rédacteur en chef', 'choisit et valide'],
  reporter: ['Reporter', 'cherche en mémoire'],
  redacteur: ['Rédacteur', 'écrit et corrige'],
  verificateur: ['Vérificateur', 'contrôle les preuves'],
};
const calme = matchMedia('(prefers-reduced-motion:reduce)').matches;

export function creerRedaction({ galaxie, ouvrirArticle, estFictif }) {
  let seance = 0, vite = false;
  $('equipe').replaceChildren(...Object.entries(AGENTS).map(([cle, [nom, role]]) => {
    const e = h('li', {}, h('i'), h('b', { textContent: nom }), h('span', { textContent: role }));
    e.dataset.agent = cle;
    return e;
  }));
  const attendre = ms => (vite ? null : pause(calme ? ms / 2 : ms));
  const actif = cle => { for (const e of $('equipe').children) e.classList.toggle('actif', e.dataset.agent === cle); };
  const ajouter = (cle, ...contenu) => {
    const e = h('p', {}, h('b', { textContent: AGENTS[cle][0] }), ...contenu);
    e.dataset.agent = cle;
    $('fil').append(e);
    $('fil').scrollTop = 1e6;
  };
  const montrer = ids => { if (ids?.length) { galaxie.allumer(ids, ids); galaxie.approcher(ids, 60, false); } };

  async function lancer() {
    const moi = ++seance;
    vite = false;
    $('fil').replaceChildren();
    $('feuille').replaceChildren();
    $('titreSujet').textContent = 'Conférence de rédaction';
    $('redaction').dataset.etat = 'travail';
    let sources = [], feuille = '';
    try {
      for await (const e of rediger()) {
        if (moi !== seance) return;
        if (e.type === 'debut') {
          $('modeRedaction').textContent = `${demo && !e.mode ? "Rejeu d'une séance enregistrée. " : ''}${e.mode ? `Agents pilotés par ${e.mode}.` : 'Agents sans LLM : ils suivent des règles.'}`;
        } else if (e.type === 'dit') {
          actif(e.agent);
          ajouter(e.agent, e.texte);
          montrer(e.ids);
          if (e.agent === 'reporter' && e.ids) sources = e.ids.map(id => ({ id, title: '' }));
          await attendre(700 + e.texte.length * 16);
        } else if (e.type === 'outil') {
          actif(e.agent);
          ajouter(e.agent, h('span', { className: 'outil', textContent: `Outil : ${e.outil}` }), `« ${e.requete} »`);
          montrer(e.ids);
          await attendre(1500);
        } else if (e.type === 'sujet') {
          $('titreSujet').textContent = e.titre;
          $('feuille').replaceChildren();
          montrer(e.ids);
          await attendre(900);
        } else if (e.type === 'page') {
          feuille = '';
          $('feuille').replaceChildren();
        } else if (e.type === 'ecrit') {
          actif('redacteur');
          for (const mot of e.texte.split(/(?<=\s)/)) {
            if (moi !== seance) return;
            feuille += mot;
            $('feuille').replaceChildren(...avecCitations(feuille, sources, ouvrirArticle));
            await attendre(26);
          }
        } else if (e.type === 'verdict') {
          actif('verificateur');
          await attendre(400);
          const lignes = e.phrases.map(p => h('span', { className: 'phrase' }, ...avecCitations(p.texte, sources, ouvrirArticle), ' '));
          $('feuille').replaceChildren(...lignes);
          for (const [i, p] of e.phrases.entries()) {
            if (moi !== seance) return;
            lignes[i].classList.add('lue');
            await attendre(380);
            lignes[i].classList.add(p.ok ? 'ok' : 'refus');
            if (!p.ok) lignes[i].after(h('em', { className: 'remarque', textContent: p.raison }));
            await attendre(p.ok ? 120 : 1300);
          }
          await attendre(500);
        } else if (e.type === 'publie') {
          $('feuille').append(h('strong', { className: 'tampon', textContent: 'Publié' }));
          await attendre(1300);
        } else if (e.type === 'journal') {
          actif(null);
          journal(e);
        }
      }
    } catch (err) {
      if (moi === seance) ajouter('chef', `La séance s'est arrêtée. ${err.message}`);
    }
    if (moi === seance && $('redaction').dataset.etat === 'travail') $('redaction').dataset.etat = 'arret';
  }

  // ---------- Le journal final ----------
  function journal(e) {
    taire();
    $('redaction').dataset.etat = 'journal';
    galaxie.allumer(null);
    galaxie.vue();
    if (!e.articles.length) {
      $('une').replaceChildren(h('h2', { textContent: 'Aucun article publié' }), h('p', { textContent: "Le vérificateur n'a trouvé assez de preuves pour aucun sujet." }));
      return;
    }
    const article = a => h('article', {},
      h('p', { className: 'meta', textContent: a.categorie }),
      h('h3', { textContent: a.titre }),
      h('p', {}, ...avecCitations(a.texte, a.sources, ouvrirArticle)),
      h('p', { className: 'meta', textContent: `Fidélité aux sources : ${Math.round(a.fidelite * 100)} %. ${a.corrections ? `${pluriel(a.corrections, 'correction')} avant publication.` : 'Validé au premier jet.'}` }),
      h('ol', {}, ...a.sources.map(s => h('li', {}, h('button', { textContent: s.title, onclick: () => ouvrirArticle(s.id) }), ` ${s.source}`))));
    $('une').replaceChildren(
      h('p', { className: 'bandeau' }, h('span', { textContent: jourLong(e.date) }), estFictif() && h('span', { textContent: 'Articles fictifs' })),
      h('h2', { textContent: "L'Édition du jour" }),
      h('div', { className: 'lecteur' }, h('button', { id: 'ecouter', textContent: 'Écouter le journal', onclick: () => ecouter(e.audio) }), h('p', { id: 'soustitre', textContent: 'Deux présentateurs, avec les voix de ton appareil.' })),
      h('div', { className: 'colonnes' }, ...e.articles.map(article)));
    $('journal').scrollTop = 0;
  }

  // ---------- Journal audio : deux voix de synthèse du navigateur ----------
  let lecture = 0, arreterVoix = () => {};
  function taire() {
    lecture++;
    arreterVoix();
    arreterVoix = () => {};
    self.speechSynthesis?.cancel();
    if ($('ecouter')) $('ecouter').textContent = 'Écouter le journal';
  }
  // Page en ligne : voix de Claude si elles sont disponibles
  async function parler(lignes, moi) {
    const tts = demo && await self.claude?.use('tts');
    if (!tts) return false;
    if (moi !== lecture) return true;
    $('ecouter').textContent = 'Arrêter';
    arreterVoix = () => tts.stop();
    tts.onLine(({ id }) => { if (moi === lecture && lignes[id]) $('soustitre').textContent = lignes[id].texte; });
    try {
      await tts.speak(lignes.map((l, id) => ({ id: String(id), text: l.texte, voice: l.voix ? 'airy' : 'rounded' })), { language: 'fr' });
      if (moi === lecture) { taire(); $('soustitre').textContent = 'Fin du journal.'; }
      return true;
    } catch (e) {
      if (moi !== lecture) return true;
      arreterVoix = () => {};
      return e.code === 'viewer_stopped';
    }
  }
  async function ecouter(lignes) {
    if ($('ecouter').textContent === 'Arrêter') { taire(); return; }
    taire();
    const moi = lecture;
    if (await parler(lignes, moi)) return;
    const voix = (self.speechSynthesis?.getVoices() || []).filter(v => v.lang.replace('_', '-').startsWith('fr'));
    // Les voix « naturelles » d'abord, et deux voix différentes si possible
    voix.sort((a, b) => /natural|premium|enhanced|siri/i.test(b.name) - /natural|premium|enhanced|siri/i.test(a.name));
    const duo = [voix[0], voix.find(v => v.name.split(' ')[0] !== voix[0]?.name.split(' ')[0] && v.lang === voix[0]?.lang) || voix[1] || voix[0]];
    if (!self.speechSynthesis) { $('soustitre').textContent = 'Ce navigateur ne sait pas lire à voix haute.'; return; }
    $('ecouter').textContent = 'Arrêter';
    const dire = i => {
      if (moi !== lecture) return;
      if (i >= lignes.length) { taire(); $('soustitre').textContent = 'Fin du journal.'; return; }
      const m = new SpeechSynthesisUtterance(lignes[i].texte), v = duo[lignes[i].voix];
      m.lang = v?.lang || 'fr-FR';
      if (v) m.voice = v;
      if (duo[0] === duo[1]) m.pitch = lignes[i].voix ? 1.25 : 0.85; // une seule voix : on change la hauteur
      m.onend = () => dire(i + 1);
      m.onerror = ev => { if (moi === lecture && !['canceled', 'interrupted'].includes(ev.error)) { taire(); $('soustitre').textContent = 'La lecture à voix haute a échoué sur cet appareil.'; } };
      $('soustitre').textContent = lignes[i].texte;
      speechSynthesis.speak(m);
    };
    dire(0);
  }
  self.speechSynthesis?.getVoices(); // certains navigateurs chargent les voix au premier appel

  $('lancerRedaction').onclick = lancer;
  $('relancer').onclick = lancer;
  $('passer').onclick = () => { vite = true; };
  return {
    quitter() { taire(); if ($('redaction').dataset.etat === 'travail') { seance++; $('redaction').dataset.etat = 'arret'; } },
    remettre() { this.quitter(); $('redaction').dataset.etat = 'accueil'; },
  };
}
