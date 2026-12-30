// La salle de rédaction : affiche en direct le travail des quatre agents (voir src/agents.py).
import { $, h, pause, jourLong, avecCitations, pluriel, docSeul, nomFichier } from './outils.js';
import { rediger, demo } from './donnees.js';
import { rangeesDeChoix } from './options.js';
import { lecteur, taire } from './lecteur.js';

const AGENTS = {
  chef: ['Rédacteur en chef', 'choisit et valide'],
  reporter: ['Reporter', 'cherche en mémoire'],
  redacteur: ['Rédacteur', 'écrit et corrige'],
  verificateur: ['Vérificateur', 'contrôle les preuves'],
};
const calme = matchMedia('(prefers-reduced-motion:reduce)').matches;

export function creerRedaction({ galaxie, ouvrirArticle, estFictif, pret, sujets, galaxieChangee, reglerIa, ouvrirSeul }) {
  const options = demo ? null : rangeesDeChoix(reglerIa);
  if (options) $('optionsJournal').replaceChildren(options.zone);
  let seance = 0, vite = false, fini = false;
  $('equipe').replaceChildren(...Object.entries(AGENTS).map(([cle, [nom, role]]) => {
    const e = h('li', {}, h('i'), h('b', { textContent: nom }), h('span', { textContent: role }));
    e.dataset.agent = cle;
    return e;
  }));
  const visible = () => document.body.dataset.vue === 'redaction' && !document.hidden;
  // Page quittée ou onglet caché : les agents continuent, sans les pauses. Le journal est prêt au retour.
  // Si l'ordinateur ou l'IA a pris du retard, les pauses sautent jusqu'à 3 secondes pour le rattraper.
  let horloge = 0;
  const attendre = ms => {
    if (vite || !visible()) return null;
    const t = performance.now();
    horloge = Math.max(horloge, t - 3000) + (calme ? ms / 2 : ms) * 0.6;
    return horloge > t ? pause(horloge - t) : null;
  };
  const menu = document.querySelector('#menu a[href="#redaction"]');
  const actif = cle => { for (const e of $('equipe').children) e.classList.toggle('actif', e.dataset.agent === cle); };
  const ajouter = (cle, ...contenu) => {
    const e = h('p', {}, h('b', { textContent: AGENTS[cle][0] }), ...contenu);
    e.dataset.agent = cle;
    $('fil').append(e);
    $('fil').scrollTop = 1e6;
  };
  const montrer = ids => { if (ids?.length && visible()) { galaxie.allumer(ids, ids); galaxie.approcher(ids, 60, false); } };

  // ---------- Choix du sujet ----------
  let choisi = '';
  function proposer() {
    const liste = sujets().slice(0, 6), boutons = liste.map(s => [s.nom, s.nom]);
    if (liste.length !== 1) boutons.push([demo && !liste.length ? "Articles d'exemple" : 'Tous mes sujets', '']);
    $('choixSujet').querySelector('.saisie').hidden = demo;
    $('anciensSujets').replaceChildren(...boutons.map(([nom, valeur]) => h('button', { type: 'button', textContent: nom, onclick: () => lancer(valeur) })));
  }
  $('choixSujet').onsubmit = e => {
    e.preventDefault();
    const s = $('sujetJournal').value.trim();
    if (s) lancer(s); else $('sujetJournal').focus();
  };
  function accueil() {
    seance++; // arrête la séance en cours
    taire();
    actif(null);
    proposer();
    $('redaction').dataset.etat = 'accueil';
    if (visible()) { galaxie.allumer(null); galaxie.vue(); }
  }
  $('quitterSeance').onclick = $('quitterJournal').onclick = accueil;
  $('revoir').onclick = () => { $('redaction').dataset.etat = 'journal'; };

  async function lancer(sujet = choisi) {
    choisi = sujet;
    const moi = ++seance;
    vite = fini = false;
    delete menu.dataset.pret;
    $('avancement').textContent = 'Le journal à écouter arrive à la fin de la séance.';
    $('fil').replaceChildren();
    actif('chef');
    ajouter('chef', 'Je réunis les articles. Un instant.');
    $('modeRedaction').textContent = '';
    $('feuille').replaceChildren('Les agents se réunissent. L\'article va s\'écrire ici.');
    $('titreSujet').textContent = sujet ? sujet[0].toUpperCase() + sujet.slice(1) : 'Conférence de rédaction';
    $('redaction').dataset.etat = 'travail';
    let sources = [], feuille = '';
    try {
      await pret(); // la galaxie doit être chargée
      for await (const e of rediger(sujet, options?.lire())) {
        if (moi !== seance) return;
        if (e.type === 'debut') {
          $('modeRedaction').textContent = `${demo && !e.mode ? "Rejeu d'une séance enregistrée. " : ''}${e.mode ? `Agents pilotés par ${e.mode}.` : 'Agents sans LLM : ils suivent des règles.'}`;
        } else if (e.type === 'etape') $('avancement').textContent = e.texte;
        else if (e.type === 'galaxie') await galaxieChangee();
        else if (e.type === 'dit') {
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
          if (e.total) $('avancement').textContent = `Sujet ${e.numero} sur ${e.total}. ${e.numero < e.total ? 'Le journal à écouter arrive à la fin.' : 'Ensuite, le journal est prêt.'}`;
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
          await attendre(e.phrases.length ? 500 : 0);
        } else if (e.type === 'publie') {
          $('feuille').append(h('strong', { className: 'tampon', textContent: 'Publié' }));
          await attendre(1300);
        } else if (e.type === 'journal') {
          actif(null);
          fini = true;
          journal(e);
          if (document.body.dataset.vue !== 'redaction') menu.dataset.pret = '';
        }
      }
    } catch (err) {
      if (moi === seance) ajouter('chef', `La séance s'est arrêtée. ${err.message}`);
    }
    if (moi !== seance || fini) return;
    proposer();
    $('redaction').dataset.etat = 'arret';
    $('avancement').textContent = "Le journal n'est pas terminé. Choisis un sujet pour recommencer.";
  }

  // ---------- Le journal final ----------
  function journal(e) {
    taire();
    $('redaction').dataset.etat = 'journal';
    $('revoir').hidden = false;
    if (visible()) { galaxie.allumer(null); galaxie.vue(); }
    if (!e.articles.length) {
      $('une').replaceChildren(h('h2', { textContent: 'Aucun article publié' }), h('p', { textContent: "Le vérificateur n'a trouvé assez de preuves pour aucun sujet." }));
      return;
    }
    const sens = langue => ({ lang: langue || 'fr', dir: langue === 'ar' ? 'rtl' : 'ltr' });
    const seulDe = a => docSeul(a.titre, a.categorie, a.texte, a.sources, 'article', a.langue);
    const article = a => h('article', {},
      h('p', { className: 'meta', textContent: a.categorie }),
      h('h3', { textContent: a.titre, ...sens(a.langue) }),
      h('p', { className: 'corps', ...sens(a.langue) }, ...avecCitations(a.texte, a.sources, ouvrirArticle)),
      h('p', { className: 'meta', textContent: `${a.fidelite == null ? '' : `Fidélité aux sources : ${Math.round(a.fidelite * 100)} %. `}${a.coherence == null ? '' : `Dans le sujet : ${Math.round(a.coherence * 100)} %. `}${a.corrections ? `${pluriel(a.corrections, 'correction')} avant publication.` : 'Validé au premier jet.'}` }),
      h('ol', {}, ...a.sources.map(s => h('li', {}, h('button', { textContent: s.title, onclick: () => ouvrirArticle(s.id) }), ` ${s.source}`))),
      !demo && lecteur(seulDe(a), "l'article", nomFichier(a.titre), 'article', a.titre),
      !demo && h('button', { className: 'lien', textContent: "Ouvrir et modifier l'article", onclick: () => ouvrirSeul(seulDe(a)) }));
    $('une').replaceChildren(...[
      h('p', { className: 'bandeau' }, h('span', { textContent: `${jourLong(e.date)}${e.sujet ? `. Sujet : ${e.sujet}` : ''}` }), estFictif() && h('span', { textContent: 'Articles fictifs' })),
      h('h2', { textContent: "L'Édition du jour" }),
      lecteur(e, 'le journal', `journal-${e.date}`, 'journal', `Journal du ${jourLong(e.date)}${e.sujet ? ` : ${e.sujet}` : ''}`),
      e.alerte && h('p', { className: 'alerte', textContent: e.alerte }),
      !demo && !e.mode && h('p', { className: 'sansIa' }, e.alerte ? 'En attendant, ces textes sont des phrases recopiées des articles. ' : 'Sans IA branchée, ces textes sont des phrases recopiées des articles. ', h('button', { className: 'lien', textContent: 'Brancher une IA', onclick: reglerIa })),
      e.mode && h('p', { className: 'sansIa', textContent: `Rédigé par ${e.mode}, puis vérifié.${/^gemini|^claude|^gpt/.test(e.mode) ? '' : ' Ce petit modèle local peut se tromper : relis avant de rendre.'}` }),
      h('div', { className: 'colonnes' }, ...e.articles.map(article))].filter(Boolean));
    $('journal').scrollTop = 0;
  }

  $('relancer').onclick = accueil;
  $('passer').onclick = () => { vite = true; };
  return {
    quitter() { taire(); }, // la séance continue : on retrouve le journal au retour
    revenir() { delete menu.dataset.pret; if (['accueil', 'arret'].includes($('redaction').dataset.etat)) proposer(); },
    lancer,
    iaChangee() { options?.rafraichir(); },
    /** Échap : revient au choix du sujet. Faux si on y est déjà. */
    fermer() { if ($('redaction').dataset.etat === 'accueil') return false; accueil(); return true; },
    rouvrir: e => { seance++; fini = true; journal(e); },
    // De nouveaux articles : on garde le journal fini ou en cours, il reste valable
    memoireChangee() { if ($('redaction').dataset.etat === 'arret') accueil(); else if ($('redaction').dataset.etat === 'accueil') proposer(); },
  };
}
