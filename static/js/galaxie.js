// La galaxie 3D : une étoile par article, placée par t-SNE (voir src/carte.py).
import * as THREE from '../vendor/three.module.min.js';
import { OrbitControls } from '../vendor/OrbitControls.js';

export const COULEURS = {
  Technologie: '#7cc7ff', Économie: '#ffc94d', Politique: '#ff6a45', Science: '#5fe0b7',
  Société: '#ff9fc0', Culture: '#c3a3ff', Sport: '#c6ee5b',
};
const couleur = c => new THREE.Color(COULEURS[c] || '#ffffff');
const calme = matchMedia('(prefers-reduced-motion:reduce)').matches;
const doux = t => 1 - (1 - t) ** 3;

export class Galaxie {
  constructor(canvas, calque, { auClic, auClicEvenement }) {
    this.canvas = canvas;
    this.calque = calque;
    this.auClicEvenement = auClicEvenement;
    this.rendu = new THREE.WebGLRenderer({ canvas, antialias: true });
    this.rendu.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.rendu.setClearColor('#080706');
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(50, 1, 0.1, 2000);
    this.controles = new OrbitControls(this.camera, canvas);
    Object.assign(this.controles, {
      enableDamping: true, dampingFactor: 0.06, enablePan: false, minDistance: 18, maxDistance: 320,
      autoRotate: !calme, autoRotateSpeed: 0.35,
    });
    this.controles.addEventListener('start', () => { this.vol = null; this.repos = performance.now() + 9000; });
    this.halo = this._textureHalo();
    this.halo2 = this._textureHalo(1); // grain de poussière rond et net
    this.monde = new THREE.Group();
    this.scene.add(this.monde);
    this._poussiere();
    this.articles = [];
    this.actives = null; // ensemble d'identifiants allumés, ou null = tous
    this.faisceaux = null;

    let bas = null;
    canvas.addEventListener('pointerdown', e => { bas = [e.clientX, e.clientY]; });
    canvas.addEventListener('pointerup', e => {
      if (!bas || Math.hypot(e.clientX - bas[0], e.clientY - bas[1]) > 6) return;
      auClic(this._viser(e.clientX, e.clientY, e.pointerType === 'touch' ? 34 : 20));
    });
    canvas.addEventListener('pointermove', e => {
      if (e.pointerType === 'mouse') canvas.classList.toggle('vise', this._viser(e.clientX, e.clientY, 20) != null);
    });
    new ResizeObserver(() => this._taille()).observe(canvas);
    this._taille();
    this.rendu.setAnimationLoop(t => this._cadence(t));
  }

  _taille() {
    const l = this.canvas.clientWidth, h = this.canvas.clientHeight;
    this.rendu.setSize(l, h, false);
    this.camera.aspect = l / h;
    this.camera.updateProjectionMatrix();
    this.distance = l < h ? 205 : 150; // plus loin sur un téléphone tenu debout
    if (!this.vol && !this.articles.length) this.camera.position.set(0, this.distance * 0.7, this.distance * 1.5);
  }

  _textureHalo(coeur = 0.55) {
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const x = c.getContext('2d'), g = x.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, `rgba(255,255,255,${coeur})`);
    g.addColorStop(0.35, `rgba(255,255,255,${coeur === 1 ? 0.8 : 0.17})`);
    g.addColorStop(1, 'rgba(255,255,255,0)');
    x.fillStyle = g;
    x.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(c);
  }

  // Décor : étoiles lointaines et disque de poussière en spirale (ce ne sont pas des articles)
  _poussiere() {
    const n = 6500, pos = new Float32Array(n * 3), col = new Float32Array(n * 3), c = new THREE.Color();
    for (let i = 0; i < n; i++) {
      if (i < 1800) {
        const v = new THREE.Vector3().randomDirection().multiplyScalar(420 + Math.random() * 380);
        v.toArray(pos, i * 3);
        c.setHSL(Math.random() < 0.5 ? 0.08 : 0.58, 0.35, 0.25 + Math.random() * 0.45);
      } else {
        const r = 14 + 125 * Math.random() ** 0.8, bras = (i % 3) * 2.094;
        const a = bras + r * 0.034 + (Math.random() + Math.random() - 1) * 0.95;
        const e = (Math.random() + Math.random() + Math.random() - 1.5) * (13 - r * 0.06);
        pos.set([Math.cos(a) * r, e, Math.sin(a) * r], i * 3);
        c.setHSL(0.06 + Math.random() * 0.06, 0.45, 0.07 + 0.2 * Math.random() * (1 - r / 170));
      }
      c.toArray(col, i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    this.decor = new THREE.Points(g, new THREE.PointsMaterial({
      size: 2.6, sizeAttenuation: false, map: this.halo2, opacity: 0.8, vertexColors: true, transparent: true,
      blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    this.decor.material.size *= this.rendu.getPixelRatio();
    this.scene.add(this.decor);
  }

  charger(articles, evenements) {
    this.monde.clear();
    this.calque.replaceChildren();
    this.faisceaux = null;
    this.actives = null;
    this.articles = articles;
    this.parId = new Map(articles.map((a, i) => [a.id, i]));
    const n = articles.length;
    this.cible = articles.map(a => new THREE.Vector3(...a.pos));
    this.place = this.cible.map(() => new THREE.Vector3());
    this.naissance = performance.now();

    const g = this.geo = new THREE.BufferGeometry();
    const col = new Float32Array(n * 3), graine = new Float32Array(n);
    articles.forEach((a, i) => { couleur(a.category).toArray(col, i * 3); graine[i] = Math.random() * 6.28; });
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    g.setAttribute('teinte', new THREE.BufferAttribute(col, 3));
    g.setAttribute('graine', new THREE.BufferAttribute(graine, 1));
    g.setAttribute('force', new THREE.BufferAttribute(new Float32Array(n).fill(1), 1));
    this.matiere = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      uniforms: { temps: { value: 0 }, echelle: { value: 1 } },
      vertexShader: `
        attribute vec3 teinte; attribute float graine, force; uniform float temps, echelle;
        varying vec3 vT; varying float vF;
        void main(){
          vT = teinte; vF = force;
          vec4 p = modelViewMatrix * vec4(position, 1.);
          float s = 1. + .13 * sin(temps * 1.6 + graine);
          gl_PointSize = echelle * s * (6.5 + 6. * max(force - 1., 0.)) * mix(.55, 1., min(force, 1.)) / -p.z;
          gl_Position = projectionMatrix * p;
        }`,
      fragmentShader: `
        varying vec3 vT; varying float vF;
        void main(){
          vec2 u = gl_PointCoord * 2. - 1.; float d = length(u);
          float coeur = smoothstep(.2, .08, d), halo = pow(max(1. - d, 0.), 3.) * .75;
          // Aigrettes de lumière, plus longues quand l'étoile est allumée
          vec2 a = abs(u);
          float croix = (smoothstep(.028, .0, a.x) + smoothstep(.028, .0, a.y)) * pow(max(1. - d, 0.), 2.) * (.25 + max(vF - 1., 0.) * .8);
          float f = min(vF, 1.);
          gl_FragColor = vec4(mix(vT, vec3(1.), coeur * .85) * (coeur + halo + croix) * f, 1.);
        }`,
    });
    this.etoiles = new THREE.Points(g, this.matiere);
    this.etoiles.frustumCulled = false;
    this.monde.add(this.etoiles);

    // Liens entre articles du même événement, et une nébuleuse colorée par événement
    this.liens = [];
    this.nebuleuses = [];
    for (const e of evenements) {
      const idx = e.articles.map(id => this.parId.get(id));
      const centre = idx.reduce((s, i) => s.add(this.cible[i]), new THREE.Vector3()).divideScalar(idx.length);
      e.centre = centre;
      if (idx.length < 2) continue;
      // Tracé de constellation : l'arbre le plus court qui relie toutes les étoiles de l'événement
      const relies = [idx[0]], libres = new Set(idx.slice(1));
      while (libres.size) {
        let mieux = [Infinity];
        for (const i of relies) for (const j of libres) {
          const d = this.cible[i].distanceTo(this.cible[j]);
          if (d < mieux[0]) mieux = [d, i, j];
        }
        if (mieux[0] < this.distance * 0.3) this.liens.push(mieux.slice(1)); // pas de trait géant à travers l'écran
        relies.push(mieux[2]);
        libres.delete(mieux[2]);
      }
      const etendue = Math.max(...idx.map(i => this.cible[i].distanceTo(centre)));
      const m = new THREE.Sprite(new THREE.SpriteMaterial({
        map: this.halo, color: couleur(e.categorie), transparent: true, opacity: 0,
        blending: THREE.AdditiveBlending, depthWrite: false,
      }));
      m.position.copy(centre);
      m.scale.setScalar(Math.min(22 + etendue * 2.4, 60));
      this.monde.add(m);
      this.nebuleuses.push({ m, idx });

      const b = document.createElement('button');
      b.textContent = e.titre.length > 72 ? `${e.titre.slice(0, 70).replace(/\s+\S*$/, '')}…` : e.titre;
      b.tabIndex = -1;
      b.onclick = () => this.auClicEvenement(e);
      this.calque.append(b);
      this.nebuleuses.at(-1).etiquette = { b, centre, taille: idx.length };
    }
    const gl = this.geoLiens = new THREE.BufferGeometry();
    gl.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.liens.length * 6), 3));
    gl.setAttribute('color', new THREE.BufferAttribute(new Float32Array(this.liens.length * 6), 3));
    const traits = new THREE.LineSegments(gl, new THREE.LineBasicMaterial({
      vertexColors: true, transparent: true, opacity: 0.8, blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    traits.frustumCulled = false;
    this.monde.add(traits);
    this.vue();
  }

  // Allume un ensemble d'articles (null = tous)
  allumer(ids, forts = []) {
    this.actives = ids && new Set(ids);
    this.fortes = new Set(forts);
  }

  _viser(x, y, rayon) {
    let mieux = null, dmin = rayon;
    const v = new THREE.Vector3();
    this.place.forEach((p, i) => {
      if (this.actives && !this.actives.has(this.articles[i].id)) return;
      v.copy(p).project(this.camera);
      if (v.z > 1) return;
      const d = Math.hypot((v.x + 1) / 2 * this.canvas.clientWidth - x, (1 - v.y) / 2 * this.canvas.clientHeight - y);
      if (d < dmin) { dmin = d; mieux = this.articles[i].id; }
    });
    return mieux;
  }

  // Vol de caméra vers un point ; la fiche masque une partie de l'écran, on décale donc la vue
  _voler(centre, distance, fiche = true) {
    const dir = this.camera.position.clone().sub(this.controles.target).normalize();
    dir.y = THREE.MathUtils.clamp(dir.y, 0.25, 0.5);
    dir.normalize();
    this.vol = {
      t0: performance.now(), duree: calme ? 1 : 1700,
      p0: this.camera.position.clone(), c0: this.controles.target.clone(),
      p1: centre.clone().addScaledVector(dir, distance), c1: centre.clone(),
      d0: this.decalage ?? 0, d1: fiche ? 1 : 0,
    };
    this.repos = performance.now() + (fiche ? 1e9 : 0);
  }

  vue() { this._voler(new THREE.Vector3(), this.distance, false); }

  approcher(ids, minimum = 34, fiche = true) {
    const pts = ids.map(id => this.cible[this.parId.get(id)]).filter(Boolean);
    if (!pts.length) return;
    const c = pts.reduce((s, p) => s.add(p), new THREE.Vector3()).divideScalar(pts.length);
    this._voler(c, Math.max(minimum, Math.max(...pts.map(p => p.distanceTo(c))) * 2.9) * (this.camera.aspect < 1 ? 1.7 : 1), fiche);
    this.repos = performance.now() + 1e9;
  }

  // L'étoile de la question, reliée aux articles qui servent à répondre
  relier(ids) {
    this.effacerQuestion();
    if (!ids.length) return;
    const pts = ids.map(id => this.cible[this.parId.get(id)]);
    const origine = pts.reduce((s, p) => s.add(p), new THREE.Vector3()).divideScalar(pts.length).add(new THREE.Vector3(0, 12, 0));
    const groupe = new THREE.Group(), N = 40, courbes = pts.map(p => {
      const milieu = origine.clone().lerp(p, 0.5).add(new THREE.Vector3(0, 7, 0));
      const g = new THREE.BufferGeometry().setFromPoints(new THREE.QuadraticBezierCurve3(origine, milieu, p).getPoints(N));
      const l = new THREE.Line(g, new THREE.LineBasicMaterial({ color: '#fff6e4', transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false }));
      groupe.add(l);
      return l;
    });
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: this.halo, color: '#fff3da', blending: THREE.AdditiveBlending, transparent: true, depthWrite: false }));
    s.position.copy(origine);
    groupe.add(s);
    this.monde.add(groupe);
    this.faisceaux = { groupe, courbes, s, t0: performance.now() + (calme ? -5000 : 500), N };
  }

  effacerQuestion() {
    if (this.faisceaux) this.monde.remove(this.faisceaux.groupe);
    this.faisceaux = null;
  }

  // Ordinateur lent : on baisse la finesse, puis le nombre d'images, pour laisser le reste de la page fluide.
  _cadence(t) {
    if (this.lent && t - this.derniere < 150 && !this.vol) return;
    const ecart = t - (this.derniere ?? t);
    this.derniere = t;
    if (!this.lent && ecart < 1500) {
      this.moyenne = (this.moyenne ?? 16) * 0.9 + ecart * 0.1;
      if (this.moyenne > 55) {
        const r = this.rendu.getPixelRatio();
        if (r > 0.6) { this.rendu.setPixelRatio(Math.max(r * 0.65, 0.5)); this._taille(); } else this.lent = true;
        this.moyenne = 16;
      }
    }
    this._image(t);
  }

  _image(t) {
    if (this.enPause) return;
    const maintenant = performance.now();
    if (this.vol) {
      const v = this.vol, k = Math.min((maintenant - v.t0) / v.duree, 1), e = k * k * (3 - 2 * k);
      this.camera.position.lerpVectors(v.p0, v.p1, e);
      this.controles.target.lerpVectors(v.c0, v.c1, e);
      this.decalage = v.d0 + (v.d1 - v.d0) * e;
      if (k === 1) this.vol = null;
    }
    this.controles.autoRotate = !calme && maintenant > (this.repos ?? 0);
    this.controles.update();
    const l = this.canvas.clientWidth, h = this.canvas.clientHeight, k = this.decalage ?? 0;
    if (l > 820) this.camera.setViewOffset(l, h, k * 200, 0, l, h);
    else this.camera.setViewOffset(l, h, 0, k * h * 0.17, l, h);
    this.decor.rotation.y = t * 0.000008;

    if (this.articles.length) this._animer(maintenant, t);
    this.rendu.render(this.scene, this.camera);
  }

  _animer(maintenant, t) {
    // Naissance : les étoiles jaillissent du centre en tournant
    const age = calme ? 9 : (maintenant - this.naissance) / 1000;
    const pos = this.geo.attributes.position, force = this.geo.attributes.force;
    this.articles.forEach((a, i) => {
      const k = doux(Math.min(Math.max((age - (i % 24) * 0.035) / 2.4, 0), 1)), c = this.cible[i], tour = (1 - k) * 3.2;
      this.place[i].set(
        (c.x * Math.cos(tour) - c.z * Math.sin(tour)) * k, c.y * k, (c.x * Math.sin(tour) + c.z * Math.cos(tour)) * k);
      pos.setXYZ(i, ...this.place[i]);
      const but = this.actives && !this.actives.has(a.id) ? 0.22 : this.fortes?.has(a.id) ? 2 : 1;
      force.setX(i, force.getX(i) + (but - force.getX(i)) * 0.09);
    });
    pos.needsUpdate = force.needsUpdate = true;
    this.matiere.uniforms.temps.value = t / 1000;
    this.matiere.uniforms.echelle.value = this.canvas.clientHeight * this.rendu.getPixelRatio() * (this.camera.aspect < 1 ? 1.75 : 1.2);

    const pl = this.geoLiens.attributes.position, cl = this.geoLiens.attributes.color, teintes = this.geo.attributes.teinte;
    this.liens.forEach(([i, j], n) => [i, j].forEach((x, m) => {
      const f = Math.min(force.getX(x), 1);
      pl.setXYZ(n * 2 + m, ...this.place[x]);
      cl.setXYZ(n * 2 + m, teintes.getX(x) * f, teintes.getY(x) * f, teintes.getZ(x) * f);
    }));
    pl.needsUpdate = cl.needsUpdate = true;

    this._etiquettes(age, force);

    if (this.faisceaux) {
      const f = this.faisceaux, k = Math.max(maintenant - f.t0, 0);
      f.courbes.forEach((c, i) => c.geometry.setDrawRange(0, Math.floor(doux(Math.min(Math.max((k - 250 - i * 170) / 900, 0), 1)) * f.N) + 1));
      f.s.scale.setScalar(Math.min(k / 400, 1) * (11 + Math.sin(t / 260) * 1.4));
    }
  }

  // Titres des événements : les plus proches d'abord, sans chevauchement
  _etiquettes(age, force) {
    const l = this.canvas.clientWidth, h = this.canvas.clientHeight, v = new THREE.Vector3(), pris = [];
    const u = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16, bas = (l > 820 ? 80 : 180) * u, liste = [];
    for (const n of this.nebuleuses) {
      const f = Math.max(...n.idx.map(i => Math.min(force.getX(i), 1)));
      n.m.material.opacity = 0.5 * f * f * Math.min(age / 3, 1);
      v.copy(n.etiquette.centre).project(this.camera);
      liste.push({ ...n.etiquette, f, z: v.z, x: (v.x + 1) / 2 * l, y: (1 - v.y) / 2 * h });
    }
    liste.sort((a, b) => a.z - b.z);
    for (const e of liste) {
      e.b.haut ||= e.b.offsetHeight; // place réelle du titre à l'écran
      const w = e.b.offsetWidth, g = e.x - w / 2, y = e.y + 14, d = g + w, f = y + (e.b.haut || 80);
      const libre = e.z < 1 && e.f > 0.6 && age > 2.4 && y > 205 * u && f < h - bas && g > 8 && d < l - 8
        && !(l > 820 && g < 230 * u) // les filtres, à gauche
        && !pris.some(p => g < p.d + 14 && d > p.g - 14 && y < p.f + 10 && f > p.y - 10);
      if (libre) pris.push({ g, d, y, f });
      e.b.style.opacity = libre ? 1 : 0;
      e.b.style.pointerEvents = libre ? 'auto' : 'none';
      e.b.style.transform = `translate(${e.x.toFixed(1)}px,${e.y.toFixed(1)}px)`;
    }
  }
}
