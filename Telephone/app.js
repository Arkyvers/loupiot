"use strict";
/* L'application du téléphone. Les yeux sont ceux de ilot.py, les cartes celles de cartes.py : mêmes ressorts, mêmes humeurs, mêmes couleurs.
   Tout ce qui vient du PC s'affiche comme du texte, jamais comme du code. */
const $ = id => document.getElementById(id), racine = document.documentElement, corps = document.body;
const borner = (v, a, b) => Math.max(a, Math.min(b, v)), hasard = (a, b) => a + Math.random() * (b - a), S = Math.sin, TAU = Math.PI * 2;
const essai = new URLSearchParams(location.search);  // ?haut=47&bas=34 : regarder le dessin d'un autre iPhone
for (const cote of ["haut", "bas"]) if (essai.has(cote)) racine.style.setProperty("--" + cote, (parseFloat(essai.get(cote)) || 0) + "px");
const calme = matchMedia("(prefers-reduced-motion: reduce)");

/* ---------- Les yeux ---------- */
const HALOS = {entend: [90, 190, 255], ecoute: [90, 190, 255], reflechit: [150, 130, 255], travaille: [255, 180, 80], parle: [90, 190, 255], attend: [255, 190, 70], content: [110, 235, 160], amour: [255, 120, 160], alerte: [255, 110, 90], musique: [225, 120, 255], triste: [90, 120, 200]};
const VISAGES = {
  entend: () => ({o: 1.3, large: 1.12}),
  reflechit: t => ({x: 7 * S(t * 2.2), y: -4 + S(t * 4.4), o: .95}),
  travaille: t => ({o: .55, x: 8 * S(t * 4.5), large: 1.1}),
  attend: t => ({o: 1.22, saut: -3 * Math.abs(S(t * 3.2)), joie: -.12}),
  content: t => ({joie: 1, x: 0, saut: -4 * Math.abs(S(t * 7)), joues: 1, large: 1.15}),
  amour: t => ({x: 0, saut: -2 * Math.abs(S(t * 5)), joues: 1, coeur: 1, large: 1.25 + .12 * S(t * 9)}),
  alerte: t => ({o: 1.3, x: 5 * S(t * 26), large: 1.1}),
  tourni: t => ({x: 6 * Math.cos(t * 9), y: 5 * S(t * 9), o: .8}),
  montre: () => ({o: 1.05, y: 5, large: 1.08}),
  triste: () => ({o: .85, joie: -1, x: 0, y: 3}),
  fatigue: t => ({o: .42 + .12 * S(t * .8), y: 2, joie: -.25}),
  dort: t => ({o: .1, x: 0, y: 3 + S(t * 1.5), large: 1.15}),
  reveil: () => ({o: .1, x: 0, y: 3, large: 1.15}),
  muet: () => ({o: .7}),
  clin: () => ({clin: 1, joie: .35, x: 2}),
  baille: () => ({o: .25, joie: .5, x: 0, y: -2, large: 1.2}),
  oeillade: t => ({x: t % 3 < 1.5 ? 9 : -9, o: 1.1}),
  ecrit: t => ({o: .98, y: 7 + .6 * S(t * 3), large: 1.04}),
};
/* Son visage pendant qu'elle parle, selon l'humeur de sa phrase : les mêmes traits et la même lueur que sur le PC (TONS, dans ilot.py). */
const TONS = {
  "sourire": [{"joie": 0.5}, null],
  "joie": [{"joie": 0.95, "joues": 1, "large": 1.12}, [110, 235, 160]],
  "taquin": [{"joie": 0.45, "clin": 0.45, "joues": 0.5}, [255, 190, 70]],
  "souci": [{"joie": -0.45, "large": 1.05}, null],
  "tendre": [{"joie": 0.55, "joues": 0.8}, [255, 143, 176]],
  "serieux": [{"joie": 0}, null]
};
const CAMERA = 63, OUVRENT = new Set(["content", "amour", "alerte", "tourni"]);  // la moitié de la vraie Dynamic Island, en points
const DECORES = new Set(["reflechit", "parle", "ecoute", "dort", "content", "amour", "muet", "alerte"]), VIVANTS = new Set(["reflechit", "ecoute", "travaille", "attend", "content", "amour", "alerte", "tourni", "fatigue", "dort", "parle", "ecrit", "oeillade"]);

const ilot = {
  toile: $("ilot"), v: {a: 60, b: 60, bas: 30, y0: 0, e: 1.2, ox: 0, cy: 14, r: 18, serre: 0, o: .1, x: 0, y: 0, joie: 0, saut: 0, clin: 0, large: 1, joues: 0, coeur: 0, carte: 0, halo: 0, rouge: 90, vert: 190, bleu: 255, deco: 0},
  d: {}, humeur: "reveil", bref: null, regard: {x: 0, y: 0, fin: 0}, niveau: 0, ton: "calme", cligne: 0, manie: 0, dernier: "", avant: 0, grand: false,

  mesurer() {
    const sonde = document.createElement("div"); sonde.style.paddingTop = "var(--haut)"; corps.append(sonde);
    this.H = parseFloat(getComputedStyle(sonde).paddingTop) || 0; sonde.remove();
    this.type = this.H < 24 ? "bouton" : this.H < 52 ? "encoche" : "ilot";  // bouton d'accueil, encoche (44 à 50), Dynamic Island (59, 62 ou 68)
    corps.classList.toggle("di", this.type === "ilot");
    this.W = innerWidth; this.ppp = Math.min(3, devicePixelRatio || 1);
    this.toile.width = this.W * this.ppp; this.toile.height = 380 * this.ppp;
    this.toile.style.width = this.W + "px"; this.toile.style.height = "380px";
    this.dernier = ""; this.placer();
  },
  /* La forme visée. L'encoche s'étire depuis le haut de l'écran. La Dynamic Island, elle, s'ouvre autour de la vraie : au repos, ses yeux sont à gauche de la caméra
     et ses signes à droite, sur la même ligne ; une émotion ou une carte l'agrandit. Mesures d'Apple : 37 points de haut au repos, puis l'écran moins 22 et des coins de 44. */
  placer() {
    const {H, W, type} = this, haut = visualViewport ? visualViewport.height : innerHeight, carte = corps.classList.contains("carte-ouverte"), di = type === "ilot";
    const grand = corps.classList.contains("accueil") && !corps.classList.contains("clavier") && innerHeight >= 480 && !(di && carte);
    const y0 = type === "encoche" ? 0 : di ? H - 49 : H + 6, sous = di ? H - 10 : type === "bouton" ? y0 : H, forme = (l, bas, r, e, monte = 0) => ({a: l / 2, b: l / 2, y0, bas, r, e, ox: 0, cy: (sous + bas) / 2 - monte, serre: 0});
    this.fete = di && !carte ? forme(W < 425 ? 230 : 250, H + 50, 44, 1.95, 2) : null;
    this.but = grand ? forme(Math.min(W - (type === "encoche" ? 52 : 22), 430), sous + borner(haut * .285, 150, 240), di ? 44 : 50, borner(W / 86, 3.7, 4.9))
      : di ? {a: CAMERA + 41, b: CAMERA + 6, y0, bas: sous, r: 20, e: .95, ox: -CAMERA - 19, cy: H - 29.5, serre: 1} : type === "bouton" ? forme(158, y0 + 54, 27, 1.75) : forme(214, H + 48, 36, 1.75, 3);
    if (!(di && carte)) racine.style.setProperty("--ile", this.but.bas + "px");
    racine.style.setProperty("--y0", y0 + "px");
    const zone = $("caresse").style, l = Math.max(200, 2 * this.but.a); zone.left = (W - l) / 2 + "px"; zone.top = "0"; zone.width = l + "px"; zone.height = Math.max(this.but.bas, H + 26) + "px";  // iOS garde pour lui les touches tout en haut
  },
  /* `ouvre` : sur une Dynamic Island, l'émotion se vit en grand, sous la caméra. */
  reagir(humeur, duree = 1.6, ouvre = OUVRENT.has(humeur)) { this.bref = [humeur, performance.now() / 1000 + duree, ouvre]; },
  regarder(x, y, duree = 2.2) { this.regard = {x: borner(x, -1, 1), y: borner(y, -1, 1), fin: performance.now() / 1000 + duree}; },

  vers(dt, buts) {
    for (const [cle, but] of Object.entries(buts)) {
      const vif = cle === "o" || cle === "clin", forme = cle in this.but;  // une paupière est plus rapide qu'un corps
      for (let k = 0; k < 2; k++) {
        this.d[cle] = ((this.d[cle] || 0) + (but - this.v[cle]) * (vif ? 900 : forme ? 170 : 210) * dt / 2) * Math.exp(-(vif ? 40 : forme ? 18 : 19) * dt / 2);
        this.v[cle] += this.d[cle] * dt / 2;
      }
    }
  },
  image(ms) {
    requestAnimationFrame(m => this.image(m));
    const t = ms / 1000, dt = Math.min(.05, t - this.avant); this.avant = t;
    if (!this.but || dt <= 0) return;
    let humeur = this.humeur;
    if (this.bref && t < this.bref[1]) humeur = this.bref[0]; else this.bref = null;
    if (humeur === "calme" && !this.bref) {
      if (!this.manie) this.manie = t + hasard(6, 12);
      if (t > this.manie) { this.manie = t + hasard(9, 22); this.reagir(["clin", "oeillade", "baille", "content"][Math.floor(Math.random() * 4)], 1.5, false); }
    }
    const f = {o: 1, joie: 0, x: null, y: 0, saut: 0, clin: 0, large: 1, joues: 0, coeur: 0, ...(VISAGES[humeur] || (() => ({})))(t)};
    if (humeur === "parle") { const n = this.niveau || Math.max(0, .5 + .4 * S(t * 9)); Object.assign(f, {o: (.95 + .3 * n) * (this.ton === "tendre" ? .75 : 1), saut: -3.5 * n, joie: .25}, TONS[this.ton]?.[0]); this.n = n; }
    if (humeur === "ecoute") { this.n = this.niveau; Object.assign(f, {o: 1.12 + .3 * this.n, large: 1.06 + .1 * this.n, y: 1}); }  // plus tu parles fort, plus elle ouvre les yeux
    if (t > this.cligne + .11) this.cligne = t + (Math.random() < .18 ? hasard(.16, .2) : hasard(2, 5.5));  // parfois deux fois de suite
    if (this.cligne < t && !["dort", "reveil", "content", "amour"].includes(humeur)) f.o = .06;
    const vise = t < this.regard.fin ? this.regard : {x: .28 * S(t * .43) * (S(t * .19) > .2), y: 0}, halo = this.teinter(humeur === "parle" && TONS[this.ton]?.[1] || HALOS[humeur], humeur), cible = this.bref?.[2] && this.fete || this.but;
    const souffle = (humeur === "calme" || humeur === "dort") && !cible.serre ? 1.4 * S(t * 1.5) : 0, deco = DECORES.has(humeur), dessus = this.type === "ilot" && corps.classList.contains("carte-ouverte");  // la carte est alors l'île elle-même
    this.vers(dt, {...cible, b: cible.b + 20 * (deco && cible.serre), bas: cible.bas + souffle, o: f.o, joie: f.joie, saut: f.saut, clin: f.clin, large: f.large, joues: f.joues, coeur: f.coeur, deco: deco ? 1 : 0, carte: dessus ? 1 : 0,
      x: f.x === null ? 6 * vise.x : f.x, y: f.y + (f.x === null ? 4 * vise.y : 0), halo: halo && !dessus ? .75 + .25 * S(t * 4) : 0, ...(halo ? {rouge: halo[0], vert: halo[1], bleu: halo[2]} : {})});
    if (this.teinte !== String(halo)) {
      this.teinte = String(halo); racine.style.setProperty("--force", halo ? 1 : 0);
      if (halo) racine.style.setProperty("--teinte", `rgb(${halo})`);
    }
    const anime = VIVANTS.has(humeur) ? t : 0, etat = humeur + anime + Object.entries(this.v).map(([cle, n]) => n.toFixed(cle === "bas" ? 1 : 2)).join();
    if (etat === this.dernier) return;  // au repos, elle ne coûte presque rien
    this.dernier = etat; this.dessiner(humeur, t);
  },
  contour(g, x1, x2, y0, bas, r) {
    const R = Math.min(r, (bas - y0) / 2.1, (x2 - x1) / 2.1), k = R * 1.28, c = k * .36;  // des coins continus, comme ceux d'Apple
    g.beginPath();
    if (this.type === "encoche") {  // les oreilles rentrantes d'une goutte qui pend du bord
      const o = Math.min(14, R); g.moveTo(x1 - o, -2); g.lineTo(x1 - o, 0); g.arc(x1 - o, o, o, -Math.PI / 2, 0); g.lineTo(x1, bas - k);
    } else { g.moveTo(x1 + k, y0); g.bezierCurveTo(x1 + c, y0, x1, y0 + c, x1, y0 + k); g.lineTo(x1, bas - k); }
    g.bezierCurveTo(x1, bas - c, x1 + c, bas, x1 + k, bas); g.lineTo(x2 - k, bas); g.bezierCurveTo(x2 - c, bas, x2, bas - c, x2, bas - k);
    if (this.type === "encoche") { const o = Math.min(14, R); g.lineTo(x2, o); g.arc(x2 + o, o, o, Math.PI, Math.PI * 1.5); g.lineTo(x2 + o, -2); }
    else { g.lineTo(x2, y0 + k); g.bezierCurveTo(x2, y0 + c, x2 - c, y0, x2 - k, y0); }
    g.closePath();
  },
  teinter(halo, humeur) {  // comme sur le PC : une demande et une alerte gardent leur couleur
    const t = this.tenue; return !halo || !t?.froid || humeur === "attend" || humeur === "alerte" ? halo : halo[1] >= halo[0] && halo[1] > 150 ? t.froid : t.chaud;
  },
  oeil(g, cx, cy, s, cote) {
    const v = this.v, w = 5.6 * v.large * s, h = Math.max(1.2, 8 * v.o * (1 - .9 * borner(v.clin, 0, 1) * (cote > 0))) * s, joie = borner(v.joie, -1, 1), coeur = borner(v.coeur, 0, 1);
    const p = (n, e) => Math.sign(n) * Math.abs(n) ** e; g.beginPath();
    for (let k = 0; k < 96; k++) {
      const a = k * TAU / 96, c = Math.cos(a), n = S(a); let x = w * p(c, .8), y = h * p(n, .8);
      if (joie > 0 && y > 0) y *= 1 - 1.45 * joie;  // la joue remonte la paupière du bas
      if (joie < 0) y = Math.max(y, -h + (x * cote / w + 1) * .55 * -joie * h);  // la paupière du haut tombe vers l'extérieur
      if (coeur > .02) {
        const hx = 8.2 * s * n ** 3, hy = -(13 * c - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) / 16 * 8.2 * s, rx = w * p(n, .8), ry = -h * p(c, .8);
        x = rx + (hx - rx) * coeur; y = ry + (hy - ry) * coeur;
      }
      g[k ? "lineTo" : "moveTo"](cx + x, cy + y);
    }
    const teinte = (this.tenue?.yeux || [255, 255, 255]).map((n, k) => Math.round(n + ([255, 125, 165][k] - n) * coeur)).join();  // la couleur de ses yeux dans le thème du PC
    g.closePath(); g.strokeStyle = `rgba(${teinte},.016)`; for (let k = 1; k < 13; k++) { g.lineWidth = k * .62 * Math.min(s, 3.4); g.stroke(); }
    g.fillStyle = `rgb(${teinte})`; g.fill();
  },
  /* Les petits détails à droite des yeux */
  decor(g, humeur, t, x, cy, s) {
    const blanc = a => g.fillStyle = `rgba(255,255,255,${borner(a, 0, 1)})`, a = borner(this.v.deco * 2 - 1, 0, 1);
    if (humeur === "reflechit") for (let k = 0; k < 3; k++) {
      const p = Math.max(0, S(t * 5 - k * .9)); blanc((.45 + .55 * p) * a); g.beginPath(); g.arc(x + k * 8 * s, cy - 3 * p * s, (1.7 + 1.1 * p) * s, 0, TAU); g.fill();
    } else if (humeur === "parle" || humeur === "ecoute") for (let k = 0; k < 4; k++) {
      const h = (2 + 9 * Math.max(0, (this.n || 0) * (.65 + .35 * S(t * 17 + k * 2.1)))) * s; g.fillStyle = `rgba(${humeur === "parle" ? "255,255,255" : "125,208,255"},${.9 * a})`; g.beginPath(); g.roundRect(x + k * 6 * s, cy - h, 3 * s, 2 * h, 1.5 * s); g.fill();
    } else if (humeur === "dort") { g.font = `600 ${11 * s}px -apple-system, "Segoe UI"`; for (let k = 0; k < 2; k++) { const p = (t * .45 + k * .5) % 1; blanc(S(p * Math.PI) * a); g.fillText("z", x + (2 + 12 * p) * s, cy + (6 - 16 * p) * s); } }
    else if (humeur === "content" || humeur === "amour") [[2, -8], [11, 6], [-3, 9]].forEach(([dx, dy], k) => {
      const r = 4.2 * s * Math.max(0, S(t * 5 + k * 2.1)), X = x + dx * s, Y = cy + dy * s, q = r * .28; blanc(.95 * a); g.beginPath();
      [[0, -r], [q, -q], [r, 0], [q, q], [0, r], [-q, q], [-r, 0], [-q, -q]].forEach(([i, j], n) => g[n ? "lineTo" : "moveTo"](X + i, Y + j)); g.fill();
    }); else if (humeur === "muet") {
      const X = x + 6 * s; g.lineWidth = 1.5 * s; g.lineCap = "round"; g.strokeStyle = blanc(.75 * a); g.beginPath(); g.roundRect(X - 3 * s, cy - 8 * s, 6 * s, 10 * s, 3 * s); g.fill(); g.beginPath(); g.arc(X, cy - .5 * s, 5.5 * s, 0, Math.PI); g.moveTo(X, cy + 5 * s); g.lineTo(X, cy + 8 * s); g.stroke();
      g.strokeStyle = `rgba(255,95,85,${a})`; g.lineWidth = 2.4 * s; g.beginPath(); g.moveTo(X - 7.5 * s, cy - 7.5 * s); g.lineTo(X + 7.5 * s, cy + 7.5 * s); g.stroke();
    } else if (humeur === "alerte") { g.fillStyle = `rgba(255,150,120,${a})`; g.beginPath(); g.roundRect(x, cy - 9 * s, 3.4 * s, 11 * s, 1.7 * s); g.arc(x + 1.7 * s, cy + 7 * s, 1.9 * s, 0, TAU); g.fill(); }
  },
  dessiner(humeur, t) {
    const g = this.toile.getContext("2d"), {v, W} = this, s = v.e, cx = W / 2, x1 = cx - v.a, x2 = cx + v.b, bas = Math.max(v.bas, v.y0 + 20), serre = borner(v.serre, 0, 1), entre = (large, etroit) => large + (etroit - large) * serre;
    g.setTransform(this.ppp, 0, 0, this.ppp, 0, 0); g.clearRect(0, 0, W, 380);
    this.contour(g, x1, x2, v.y0, bas, v.r); g.fillStyle = "#000";
    g.lineJoin = "round";
    if (v.halo > .03) { g.strokeStyle = `rgba(${[v.rouge, v.vert, v.bleu].map(n => Math.round(borner(n, 0, 255)))},${.04 * Math.min(1, v.halo)})`; for (let k = 1; k < 19; k++) { g.lineWidth = k * (2 + k * .13); g.stroke(); } }  // des traits larges et pâles : un vrai flou userait la batterie
    g.fill(); g.strokeStyle = `rgba(255,255,255,${.055 * (1 - borner(v.carte, 0, 1))})`; g.lineWidth = 1; g.stroke();
    const k = entre(borner(s * .92, 1.5, 2.5), .82), decale = entre(borner(v.deco, 0, 1) * 13 * k * (humeur !== "content" && humeur !== "amour"), 0), ex = cx + v.ox - decale + v.x * s * entre(1, .4), ey = Math.min(v.cy + (v.y + v.saut) * s, bas - (8 * Math.max(.4, v.o) + 2.5) * s);  // jamais hors de l'île
    if (v.joues * (1 - serre) > .05) for (const c of [-1, 1]) { g.fillStyle = `rgba(255,120,140,${.7 * borner(v.joues, 0, 1)})`; g.beginPath(); g.ellipse(ex + c * 23 * s, ey + 5.5 * s, 4 * s, 2.3 * s, 0, 0, TAU); g.fill(); }
    for (const c of [-1, 1]) this.oeil(g, ex + c * 12 * s, ey, s, c);
    if (v.deco > .5) this.decor(g, humeur, t, entre(cx + v.ox - decale + 23 * s + 11 * k, cx + CAMERA + 7), v.cy, k);
  },
};

/* ---------- Le lien avec le PC ---------- */
let source, reprise, perte, vu = 0, dernier = 0, charge = false, premier = true, pc = {}, lien = false, attente = [], voix = localStorage.getItem("voix") === "oui";
const poster = (chemin, corpsEnvoye) => fetch(chemin, {method: "POST", body: corpsEnvoye, signal: AbortSignal.timeout?.(typeof corpsEnvoye === "string" ? 12000 : 90000), headers: {"X-Jarvis": "1", "Content-Type": typeof corpsEnvoye === "string" ? "application/json" : "application/octet-stream"}}).catch(() => null);

function brancher() {
  clearTimeout(reprise); source?.close(); vu = Date.now();
  source = new EventSource("/fil?depuis=" + dernier + (pc.carte === undefined ? "" : "&carte=" + pc.carte));
  const lire = (nom, suite) => source.addEventListener(nom, e => { vu = Date.now(); suite(JSON.parse(e.data)); });
  lire("la", () => {});
  lire("debut", d => {
    if (d.version !== racine.dataset.version && sessionStorage.getItem("version") !== d.version) { sessionStorage.setItem("version", d.version); return location.reload(); }  // elle a été mise à jour sur le PC
    pc = {...pc, ...d}; saluer(); proposer();
    if (d.sure && !isSecureContext && !localStorage.getItem("sure")) { localStorage.setItem("sure", "oui"); ouvrir({titre: "Maintenant, je peux t'entendre"}, z => z.append(el("p", "", "Il me faut juste une nouvelle adresse. Sur ton PC, dis « branche mon téléphone », vise le carré, puis remets-moi sur ton écran d'accueil."))); }
  });
  lire("echanges", recevoir);
  lire("avenir", l => { const z = $("avenir"); z.textContent = ""; for (const {genre, quoi, quand} of l) { const d = el("div", genre); d.append(el("i"), el("span", "", quoi), el("small", "", quand)); z.append(d); } });
  lire("etat", e => {
    clearTimeout(perte); perte = 0; const etait = lien, micro = pc.micro; lien = true; pc = {...pc, ...e};
    if (e.tenue && JSON.stringify(e.tenue) !== JSON.stringify(ilot.tenue)) { if (ilot.tenue) ilot.reagir("content", 1.5); ilot.tenue = e.tenue; ilot.dernier = null; for (const [nom, c] of Object.entries(e.tenue.variables)) racine.style.setProperty(nom, c); }
    if (!etait) ilot.reagir("content", 1.5); else if (micro && !e.micro) ilot.reagir("muet", 2.4);
    if (!etait || micro !== e.micro) saluer();
    vivre();
  });
  lire("carte", c => { pc.carte = c.numero; ouvrir(c); });
  source.onerror = () => { source.close(); perte ||= setTimeout(perdre, 2500); reprise = setTimeout(brancher, 1500); };  // un tunnel ou un changement de réseau ne l'endort pas
}
function perdre() { perte = 0; lien = premier = false; vivre(); saluer(); }
setInterval(() => { if (!document.hidden && vu && Date.now() - vu > 20000) brancher(); }, 4000);  // le PC donne signe de vie toutes les 8 secondes
let cachee = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { annulerVoix(); cachee = Date.now(); source?.close(); clearTimeout(reprise); clearTimeout(perte); perte = 0; return; }
  if (Date.now() - cachee > 600000 && !carteOuverte) accueillir();
  lien = false; premier = true; ilot.humeur = "reveil"; brancher();
});

/* Son humeur vient du PC ; ici on n'ajoute que ce qui se passe sur le téléphone. */
let repondu = ["", 0];
function vivre() {
  const pense = lien && (pc.humeur === "reflechit" || pc.humeur === "travaille");
  const humeur = pc.humeur === "dort" || pc.humeur === "muet" ? "calme" : pc.humeur;  // ouvrir l'application la réveille, et ici elle lit
  ilot.humeur = prise?.ouvert ? "ecoute" : !lien ? (premier ? "reveil" : "dort") : joue ? "parle" : carteOuverte && !carteOuverte.accord && humeur === "calme" ? "montre" : humeur;
  points(pense);
  const demande = lien && pc.accord && !(pc.accord.question === repondu[0] && Date.now() - repondu[1] < 4000) ? pc.accord : null;  // le PC met une demi-seconde à prendre sa réponse
  if (demande) { if (carteOuverte?.accord !== demande.question) ouvrirAccord(demande); } else if (carteOuverte?.accord) fermer();
  if (carteOuverte?.suivre) carteOuverte.suivre();
}
async function envoyer(texte) {
  if (!(texte = texte.trim())) return;
  if (voix) preparerSon();  // iOS n'ouvre le son que pendant un geste du doigt
  vocal = 0; converser(); attente.push({texte, quand: Date.now()}); bulle("moi", texte, Date.now(), true); ilot.reagir("entend", .7);
  const r = await poster("/ordre", JSON.stringify({texte}));
  if (!r?.ok) { attente = attente.filter(a => a.texte !== texte); if (!mot.value) { mot.value = texte; ajuster(); } ilot.reagir("triste", 2.5); bulle("souci", "Ton message n'est pas parti. Ton PC est allumé, avec Tailscale ?", Date.now(), true); }
}

/* ---------- La conversation ---------- */
const el = (nom, classe, texte) => { const e = document.createElement(nom); if (classe) e.className = classe; if (texte != null) e.textContent = texte; return e; };
const LIEN = /https:\/\/[^\s<>"«»]+[^\s<>"«».,;:!?)]/g;
function avecLiens(e, texte) {
  let ou = 0;
  for (const m of texte.matchAll(LIEN)) { e.append(texte.slice(ou, m.index)); const a = el("a", "", m[0]); a.href = m[0]; a.target = "_blank"; a.rel = "noopener noreferrer"; e.append(a); ou = m.index + m[0].length; }
  e.append(texte.slice(ou)); return e;
}
let derniereHeure = 0, indicateur;
function bulle(qui, texte, quand, anime) {
  const fil = $("fil"), enBas = fil.scrollHeight - fil.scrollTop - fil.clientHeight < 140;
  if (quand - derniereHeure > 600000) { const d = new Date(quand), jour = d.toDateString() === new Date().toDateString() ? "" : d.toLocaleDateString("fr-FR", {weekday: "long"}) + " "; fil.append(el("div", "heure", jour + d.toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"}))); }
  derniereHeure = quand;
  const b = avecLiens(el("div", "bulle" + (qui === "lui" ? "" : " " + qui) + (anime ? " nait" : "")), texte);
  fil.append(b); if (indicateur) fil.append(indicateur);
  while (fil.children.length > 160) fil.firstElementChild.remove();
  if (enBas || qui === "moi" || !anime) fil.scrollTo({top: fil.scrollHeight, behavior: anime && !calme.matches ? "smooth" : "auto"});
  return b;
}
function points(oui) {
  if (oui && !indicateur && !corps.classList.contains("accueil")) { indicateur = el("div", "bulle points nait"); indicateur.append(el("i"), el("i"), el("i")); indicateur.setAttribute("aria-label", "Elle réfléchit"); $("fil").append(indicateur); $("fil").scrollTo({top: $("fil").scrollHeight, behavior: "smooth"}); }
  else if (!oui && indicateur) { indicateur.remove(); indicateur = null; }
}
const pareil = (a, b) => { if (a === b) return true; [a, b] = [a, b].map(t => t.toLowerCase().normalize("NFD").replace(/[^a-z0-9]/g, "")); return !!a && !!b && (a.includes(b) || b.includes(a)); };
let suivi = false;  // la réponse qui suit une demande déjà affichée
function recevoir(liste) {
  const debut = !charge; charge = true; attente = attente.filter(a => Date.now() - a.quand < 90000);
  for (const m of liste) {
    if (m.id <= dernier) continue;
    dernier = m.id;
    if (m.qui === "moi" && attente.length) { attente.splice(0, 1 + Math.max(0, attente.findIndex(a => pareil(a.texte, m.texte)))); suivi = true; continue; }  // déjà affiché quand il l'a envoyé, avec ses mots à lui
    if (m.qui === "lui" && !suivi) attente.shift();  // un ordre exécuté sans être noté, comme « coupe ton micro »
    suivi = false;
    if (!debut) converser();
    if (m.qui === "lui") points(false);  // la réponse prend la place des trois points
    bulle(m.qui, m.texte, Date.parse(m.moment), !debut);
    if (!debut && m.qui === "lui") { ilot.regarder(-.5, 1, 1.4); if (voix || Date.now() - vocal < 120000) dire(m.id); else if (pc.humeur === "calme") ilot.reagir("parle", borner(m.texte.length / 26, 1, 4)); }
  }
  if (debut && liste.length && Date.now() - Date.parse(liste.at(-1).moment) < 600000) converser();
  proposer();
}
function accueillir() { corps.classList.add("accueil"); ilot.placer(); saluer(); proposer(); points(false); }
function converser() { if (corps.classList.contains("accueil")) { corps.classList.remove("accueil"); ilot.placer(); $("fil").scrollTop = $("fil").scrollHeight; proposer(); vivre(); } }
function saluer() {
  const h = new Date().getHours(), qui = pc.toi ? " " + pc.toi : "";
  $("bonjour").textContent = lien ? (h < 5 ? "Encore debout" : h < 18 ? "Bonjour" : "Bonsoir") + qui + (h < 5 ? " ?" : ".") : premier ? "" : "Je dors.";
  $("sous").textContent = lien ? pc.micro === false ? "Mon micro est coupé sur ton PC. Ici, je te lis." : "Je suis sur ton PC. Demande‑moi ce que tu veux." : premier ? "" : `Ouvre ${document.title} sur ton PC, et Tailscale sur ton iPhone.`;
}
function proposer() {
  const zone = $("idees"), idees = pc.idees || []; zone.textContent = "";
  if (corps.classList.contains("accueil") && $("fil").children.length) { const b = el("button", "", "Nos derniers messages"); b.type = "button"; b.onclick = converser; zone.append(b); }
  for (const idee of idees) { const b = el("button", "", idee); b.type = "button"; b.onclick = () => envoyer(idee); zone.append(b); }
}

/* ---------- Sa voix, fabriquée par le PC et jouée ici ---------- */
let son, joue = null, aDire = [], vocal = 0;  // vocal : quand il lui a parlé ; elle lui répond alors à voix haute
function preparerSon() { son ||= new (window.AudioContext || webkitAudioContext)(); if (navigator.audioSession && !prise) navigator.audioSession.type = "playback"; return son.resume(); }  // malgré le bouton silencieux
const pause = ms => new Promise(suite => setTimeout(suite, ms));
async function dire(id) {
  aDire.push(id); if (joue) return;
  while (aDire.length) {
    joue = {}; const r = await fetch("/parole?id=" + aDire.shift(), {signal: AbortSignal.timeout?.(20000)}).catch(() => null);
    if (!r?.ok || !son || !voix && !vocal || prise) continue;
    try {
      const piste = await son.decodeAudioData(await r.arrayBuffer()), tons = JSON.parse(r.headers.get("x-tons") || "[]"); if (son.state !== "running") await Promise.race([son.resume(), pause(800)]);  // le micro ou un appel l'a interrompu
      if (son.state !== "running") continue;  // iOS attend un geste du doigt : la bulle suffit
      const lecteur = son.createBufferSource(), oreille = son.createAnalyser(), ondes = new Uint8Array(oreille.fftSize = 512);
      lecteur.buffer = piste; lecteur.connect(oreille).connect(son.destination); joue = lecteur; vivre();
      let depart = 0;
      const suivre = setInterval(() => { ilot.ton = tons.filter(([quand]) => son.currentTime - depart >= quand).pop()?.[1] || "calme"; oreille.getByteTimeDomainData(ondes); ilot.niveau = borner(Math.sqrt(ondes.reduce((s, x) => s + (x - 128) ** 2, 0) / ondes.length) / 26, .02, 1); }, 40);
      await Promise.race([new Promise(fin => { lecteur.onended = fin; depart = son.currentTime; lecteur.start(); }), pause(piste.duration * 1000 + 1500)]); clearInterval(suivre);  // coupée en route, elle ne bloque pas la suivante
    } catch { /* un son illisible : la bulle suffit */ }
    ilot.niveau = 0; ilot.ton = "calme";
  }
  joue = null; vivre();
}
function taire() { aDire = []; try { joue?.stop?.(); } catch { /* déjà fini */ } }

/* ---------- Les cartes : elles sortent de ses yeux, et y retournent ---------- */
let carteOuverte = null;
const RESSORT = getComputedStyle(racine).getPropertyValue("--ressort").trim() || "ease-out", FERMER = "M6 6l12 12M18 6L6 18";
const icone = d => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", d); s.append(p); return s; };
const bouton = (texte, action, classe = "") => { const b = el("button", classe, texte); b.type = "button"; b.onclick = action; return b; };
const page = url => { if (/^https:\/\//.test(url)) open(url, "_blank", "noopener"); };
const COULEURS = {jauges: "#6eeba0", images: "#be82ff", comparatif: "#6eeba0", minuteur: "#ffbe46", video: "#ff6e6e"};
const FORMES = {
  texte: (d, c) => { d.append(el("p", "texte", c.texte)); if (c.copier) { const b = bouton("Copier", async () => { await copier(c.texte); b.textContent = "Copié"; }, "clair"); d.append(b); } },
  etapes: (d, c) => {
    const faits = c.etapes.map(() => false), lignes = c.etapes.map((e, k) => { const b = bouton("", () => { faits[k] = !faits[k]; peindre(); if (faits.every(Boolean)) ilot.reagir("content", 2.4); }, "etape"); b.append(el("span"), el("span", "", e)); d.append(b); return b; });
    const peindre = () => { const la = faits.indexOf(false); lignes.forEach((b, k) => { b.className = "etape" + (faits[k] ? " fait" : k === la ? " la" : ""); b.firstChild.textContent = faits[k] ? "✓" : k + 1; b.setAttribute("aria-pressed", faits[k]); }); }; peindre();
  },
  comparatif: (d, c) => c.colonnes.forEach(k => { const b = el("div", "bloc" + (k.choix ? " choix" : "")); b.append(el("b", "", k.nom)); k.points.forEach(p => b.append(el("div", "doux", p))); d.append(b); }),
  liens: (d, c) => c.liens.forEach(l => { const a = el("a", "bloc", l.titre); if (/^https:\/\//.test(l.lien)) { a.href = l.lien; a.target = "_blank"; a.rel = "noopener noreferrer"; } a.append(el("div", "doux", l.source)); d.append(a); }),
  fiche: (d, c) => { d.append(el("div", "doux", "service-public.gouv.fr" + (c.verifie ? `, vérifié le ${c.verifie}` : ""))); c.extraits.forEach(([cas, phrase]) => { const b = el("div", "bloc"); if (cas) b.append(el("div", "doux", cas)); b.append(phrase); d.append(b); }); d.append(bouton("Lire la fiche entière", () => page(c.lien), "clair")); },
  images: (d, c) => { const g = el("div", "images"); for (let k = 0; k < c.combien; k++) { const i = el("img"); i.alt = c.titre; i.src = `/image?carte=${c.numero}&n=${k}`; g.append(i); } d.append(g, el("div", "doux", c.credit)); },
  video: (d, c) => { const i = el("img"); i.src = `/image?carte=${c.numero}&n=0`; i.alt = ""; i.style.cssText = "width:100%;border-radius:16px"; d.append(i, el("div", "doux", `${c.chaine}, ${c.duree}`), bouton("Regarder sur YouTube", () => page("https://www.youtube.com/watch?v=" + encodeURIComponent(c.id)), "clair")); },
  jauges: (d, c, carte) => {  // l'état du PC, relu tant que la carte est ouverte
    const lignes = {}, bas = el("p", "doux", "Je regarde ton PC."), lire = async () => {
      const r = await fetch("/pc").catch(() => null); if (!r?.ok) return; const etat = await r.json(); bas.textContent = etat.gourmands;
      for (const [nom, part, detail] of etat.jauges) {
        if (!lignes[nom]) { const l = lignes[nom] = el("div", "jauge"); l.append(el("b", "", nom), el("span", "doux"), el("i")); d.insertBefore(l, bas); l.offsetWidth; }
        lignes[nom].children[1].textContent = `${detail}   ${Math.round(part)} %`.trim(); lignes[nom].style.setProperty("--part", part / 100); lignes[nom].classList.toggle("pleine", part > 90);
      }
    }; d.append(bas); lire(); carte.horloge = setInterval(lire, 3000);
  },
  minuteur: (d, c, carte) => { const temps = el("div", "temps"), fin = Date.now() + (c.secondes - (c.age || 0)) * 1000; d.append(temps); const tic = () => { const s = Math.max(0, Math.round((fin - Date.now()) / 1000)), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; temps.textContent = (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s % 60).padStart(2, "0"); if (!s) { ilot.reagir("alerte", 2.5); clearInterval(carte.horloge); setTimeout(() => carteOuverte === carte && fermer(), 4000); } }; carte.horloge = setInterval(tic, 500); tic(); },
};
async function copier(texte) {
  try { await navigator.clipboard.writeText(texte); } catch { const z = el("textarea"); z.value = texte; corps.append(z); z.select(); document.execCommand("copy"); z.remove(); }
}
function ouvrir(c, remplir = FORMES[c.forme]) {
  if (!remplir) return;
  if (carteOuverte) fermer(true);
  $("mot").blur();
  const boite = el("section", "carte" + (c.accord ? " accord" : "")), noir = el("div", "noir"), tete = el("header", "tete"), dedans = el("div", "dedans");
  boite.setAttribute("role", "dialog"); boite.setAttribute("aria-label", c.titre || "Carte"); if (COULEURS[c.forme]) boite.style.setProperty("--lueur", COULEURS[c.forme]);
  tete.append(el("h2", "", c.titre || "")); if (!c.accord) { const x = bouton("", () => fermer(), "rond"); x.setAttribute("aria-label", "Fermer"); x.append(icone(FERMER)); tete.append(x); }
  const carte = carteOuverte = {boite, accord: c.accord && c.titre}; remplir(dedans, c, carte); boite.append(noir, tete, dedans); $("cartes").append(boite); corps.classList.add("carte-ouverte"); ilot.placer();
  if (!calme.matches) {
    noir.animate([{transform: ilot.type === "ilot" ? `scale(.56,${39 / boite.offsetHeight})` : "translateY(-46px) scale(.42,.08)", opacity: ilot.type === "ilot" ? 1 : .2}, {opacity: 1, offset: .3}, {transform: "none"}], {duration: 620, easing: RESSORT});
    for (const [k, e] of [tete, dedans].entries()) e.animate([{opacity: 0, transform: "translateY(-16px)"}, {opacity: 1, transform: "none"}], {duration: 300, delay: 130 + 50 * k, easing: "cubic-bezier(.2,.8,.3,1)", fill: "backwards"});
  }
  if (!c.accord) tirer(tete, boite);
  ilot.regarder(0, 1, 1.5); vivre();
}
function fermer(vite) {
  const carte = carteOuverte; if (!carte) return;
  carteOuverte = null; clearInterval(carte.horloge); corps.classList.remove("carte-ouverte"); ilot.placer(); carte.boite.style.pointerEvents = "none";
  const a = carte.boite.animate([{}, {transform: ilot.type === "ilot" ? "scale(.56,.12)" : "translateY(-70px) scale(.5,.2)", opacity: 0}], {duration: vite || calme.matches ? 90 : 230, easing: "cubic-bezier(.5,0,.8,.4)"}); a.onfinish = () => carte.boite.remove(); if (!vite) vivre();  // vite : une autre carte s'ouvre à sa place et s'en charge
}
/* On la repousse vers ses yeux pour la ranger. */
function tirer(poignee, boite) {
  let y0 = null, dy = 0, t0 = 0;
  poignee.onpointerdown = e => { if (e.target.closest("button")) return; y0 = e.clientY; t0 = e.timeStamp; poignee.setPointerCapture(e.pointerId); };
  poignee.onpointermove = e => { if (y0 === null) return; dy = e.clientY - y0; boite.style.transform = `translateY(${dy < 0 ? dy : dy / 5}px)`; ilot.regarder(0, 1 + dy / 80, .4); };
  poignee.onpointerup = poignee.onpointercancel = e => {
    if (y0 === null) return; const vite = dy / Math.max(1, e.timeStamp - t0); y0 = null;
    if (dy < -70 || vite < -.5) return fermer();
    boite.animate([{transform: boite.style.transform || "none"}, {transform: "none"}], {duration: 420, easing: RESSORT}); boite.style.transform = ""; dy = 0;
  };
}
function ouvrirAccord(a) {
  const depuis = performance.now(), repondre = mot => async () => {
    if (performance.now() - depuis < 500) return;  // un doigt déjà parti n'autorise rien
    repondu = [a.question, Date.now()]; setTimeout(vivre, 4100); fermer();
    const r = await poster("/ordre", JSON.stringify({texte: mot, accord: a.question})); if (!r?.ok) { repondu = ["", 0]; bulle("souci", r?.status === 409 ? "Trop tard : cette question n'attend plus de réponse." : "Ta réponse n'est pas partie.", Date.now(), true); vivre(); }
  };
  ouvrir({titre: a.question, accord: true}, d => { const rang = el("div", "rang"); if (a.vocal) rang.append(bouton("Autoriser", repondre("oui"), "clair")); else d.append(el("p", "doux", "Ce choix-là se fait devant le PC. D'ici, tu peux seulement refuser.")); rang.append(bouton("Refuser", repondre("non"))); d.append(rang); });
}

/* ---------- Le bouton « plus » ---------- */
const DESSINS = {photo: "M4 8h3l2-3h6l2 3h3v11H4zM12 10a3.5 3.5 0 100 7 3.5 3.5 0 000-7", ecran: "M3 5h18v11H3zM9 20h6M12 16v4", voix: "M4 10v4h4l5 4V6L8 10zM16.5 9a4 4 0 010 6M19 6.5a8 8 0 010 11", micro: "M12 4a3 3 0 013 3v4a3 3 0 01-6 0V7a3 3 0 013-3zM6 11a6 6 0 0012 0M12 17v3", partage: "M12 15V4M8 7l4-4 4 4M7 11H5v9h14v-9h-2", ajoute: "M5 5h14v14H5zM12 9v6M9 12h6", avis: "M6 16V11a6 6 0 0112 0v5l2 2H4zM10 21h4"};
function ligne(dessin, titre, detail, action, bascule) {
  const b = bouton("", action, "ligne"), mots = el("span"); mots.append(el("b", "", titre), el("span", "doux", detail)); b.append(icone(DESSINS[dessin]), mots);
  if (bascule) { b.setAttribute("role", "switch"); b.append(el("i", "bascule")); b.setAttribute("aria-checked", bascule()); b.suivre = () => b.setAttribute("aria-checked", bascule()); }
  return b;
}
$("plus").onclick = () => prise ? annulerVoix("Annulé.") : ouvrir({titre: "Que veux-tu faire ?"}, (d, c, carte) => {
  const parle = ligne("voix", "Sa voix ici", "Elle lit ses réponses sur ton iPhone", () => { voix = !voix; localStorage.setItem("voix", voix ? "oui" : "non"); if (voix) { preparerSon(); ilot.reagir("content", 1.2); } else taire(); parle.suivre(); }, () => voix);
  const micro = ligne("micro", "Le micro du PC", "Éteins-le : elle n'entend plus rien dans la pièce", () => { poster("/ordre", JSON.stringify({texte: pc.micro ? "coupe ton micro" : "rallume ton micro"})); }, () => pc.micro !== false);
  const avis = ligne("avis", "Me prévenir", "Même quand l'application est fermée. Apple reçoit un signal vide : le texte reste sur ton PC", abonner, () => !!pc.abonne);
  carte.suivre = () => { micro.suivre(); avis.suivre(); };
  d.append(ligne("photo", "Photo d'un courrier", "Elle te dit qui écrit, ce qu'on te demande et avant quand", demanderPhoto), ligne("ecran", "Voir l'écran du PC", "Et cliquer dedans, de loin", ouvrirEcran), parle, micro, ...(isSecureContext && "PushManager" in window ? [avis] : []));
});
async function abonner() {
  const dire = (qui, texte, humeur) => { fermer(); converser(); bulle(qui, texte, Date.now(), true); ilot.reagir(humeur, 2); };  // le menu cacherait la réponse
  try {
    if (pc.abonne) { const r = await navigator.serviceWorker.getRegistration(); (await r?.pushManager.getSubscription())?.unsubscribe(); await poster("/abonner", JSON.stringify({abonnement: null})); return; }
    if (await Notification.requestPermission() !== "granted") { dire("souci", "Ton téléphone refuse les notifications. Ouvre ses réglages, Notifications, puis moi.", "triste"); return; }
    await navigator.serviceWorker.register("/sw.js"); const r = await navigator.serviceWorker.ready, {cle} = await (await fetch("/cle")).json();
    const s = await r.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: Uint8Array.from(atob(cle.replace(/-/g, "+").replace(/_/g, "/") + "="), c => c.charCodeAt(0))});
    const fait = await poster("/abonner", JSON.stringify({abonnement: s.toJSON()})); if (!fait?.ok) throw 0;
    dire("lui", (await fait.json()).prive ? "C'est noté. En mode privé rien ne part : je te préviendrai dès que tu remets le mode connecté." : "C'est prêt. Quitte l'application : je t'envoie un essai.", "content");
  } catch { dire("souci", "Je n'ai pas pu activer les notifications. Réessaie dans un instant.", "triste"); }
}
function demanderPhoto() {
  ouvrir({titre: "Photo d'un courrier"}, d => { d.append(el("p", "", "Pose-le bien à plat, avec de la lumière. Je le lis sur ton PC" + (pc.en_ligne ? ", puis j'envoie son texte à Claude" : "") + " pour te l'expliquer."), bouton("Choisir la photo", () => { fermer(); $("photo").click(); }, "clair")); });
}
$("photo").onchange = async e => {
  const f = e.target.files[0]; e.target.value = ""; if (!f) return;
  converser(); bulle("lui", "Je lis ton courrier.", Date.now(), true); ilot.reagir("reflechit", 6);
  const r = await poster("/courrier", f); if (!r?.ok) { ilot.reagir("triste", 2); bulle("souci", "Cette photo n'est pas passée.", Date.now(), true); }
};

/* ---------- L'écran du PC ---------- */
let numero = 1, regarde = false, attendu;
function ouvrirEcran() { fermer(); regarde = true; corps.classList.add("regarde"); converser(); $("ecran").hidden = false; $("cadre").classList.remove("grand"); $("autre").hidden = !(pc.ecrans > 1); suivante(); }
function suivante() { if (regarde && !document.hidden) $("vue").src = `/ecran.jpg?n=${numero}&l=${$("cadre").classList.contains("grand") ? 2560 : 1280}&t=${Date.now()}`; else if (regarde) setTimeout(suivante, 800); }
$("vue").onload = () => setTimeout(suivante, 120); $("vue").onerror = () => setTimeout(suivante, 1500);
$("finir").onclick = () => { regarde = false; corps.classList.remove("regarde"); $("ecran").hidden = true; $("vue").removeAttribute("src"); };
$("autre").onclick = () => { numero = numero % pc.ecrans + 1; };
$("vue").onclick = e => {
  const c = $("vue").getBoundingClientRect(), rx = (e.clientX - c.left) / c.width, ry = (e.clientY - c.top) / c.height, cadre = $("cadre");
  if (attendu) {  // deux touches : on s'approche, ou on recule
    clearTimeout(attendu); attendu = null;
    if (cadre.classList.toggle("grand")) cadre.scrollTo({left: rx * $("vue").clientWidth - cadre.clientWidth / 2, top: ry * $("vue").clientHeight - cadre.clientHeight / 2}); return;
  }
  const rond = el("div", "touche"); rond.style.left = e.clientX + "px"; rond.style.top = e.clientY + "px";
  attendu = setTimeout(async () => { attendu = null; corps.append(rond); setTimeout(() => rond.remove(), 520); const r = await poster("/clic", JSON.stringify({n: numero, rx, ry})); if (r?.status === 409) $("astuce").textContent = "Elle attend un accord : réponds d'abord à sa question."; }, 260);
};

/* ---------- Lui parler : tenir le bouton comme un talkie-walkie, ou le toucher et laisser le silence finir la phrase ---------- */
const ENTEND = isSecureContext && !!navigator.mediaDevices?.getUserMedia && "AudioWorkletNode" in window, LIBRE = "Je t'écoute. Touche pour envoyer.", TENU = "Relâche pour envoyer, glisse pour annuler.";
let prise = null, capteur, effacer, appui = 0, departX = 0, geste = -1e4, tient = false;  // tient : ce doigt parle, il n'envoie pas un message écrit
function consigne(texte, duree) { clearTimeout(effacer); $("consigne").textContent = texte; corps.classList.toggle("consigne", !!texte); if (duree) effacer = setTimeout(() => consigne(""), duree); }

async function ecouter(tenu) {
  if (!lien && !premier) { ilot.reagir("triste", 2); return consigne(`Je dors. Ouvre ${document.title} sur ton PC.`, 3200); }
  const p = prise = {tenu, son: [], niveaux: [], quand: 0, fond: .0015, fort: .04, premier: -1, dernier: -1};
  taire(); preparerSon(); if (navigator.audioSession) navigator.audioSession.type = "play-and-record";
  corps.classList.add("ecoute"); corps.classList.toggle("tenu", tenu); consigne("J'ouvre le micro."); onduler();
  try {
    capteur ||= new (window.AudioContext || webkitAudioContext)(); capteur.pret ||= capteur.audioWorklet.addModule("/micro.js?v=" + racine.dataset.version).catch(e => { capteur.pret = null; throw e; });
    p.flux = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1}});
    await capteur.pret; if (prise === p) await Promise.race([capteur.resume(), pause(1500)]);  // iOS ne l'accepte qu'une fois le micro ouvert
  } catch (e) {
    if (prise === p) { fermerMicro(p); ilot.reagir("triste", 2); consigne(e.name === "NotAllowedError" ? "Sans ton micro, je ne t'entends pas. Rouvre-moi pour l'autoriser." : "Le micro de ton téléphone ne s'ouvre pas.", 5000); }
  }
  if (prise !== p) return fermerFlux(p);  // refusé, ou annulé pendant la question de l'iPhone
  const source = p.source = capteur.createMediaStreamSource(p.flux), noeud = p.noeud = new AudioWorkletNode(capteur, "micro"), muet = capteur.createGain();
  muet.gain.value = 0; source.connect(noeud).connect(muet).connect(capteur.destination); noeud.port.onmessage = e => prendre(p, e.data);
  poster("/parle", '{"oui": true}'); p.ouvert = true; consigne(p.tenu ? TENU : LIBRE); vivre();
  const muette = () => prise === p && annulerVoix("Ton micro ne me donne aucun son. Ferme-moi, puis rouvre-moi."); p.flux.getAudioTracks()[0].onended = muette; setTimeout(() => p.son.length || muette(), 3000);
}
function fermerFlux(p) { for (const piste of p.flux?.getTracks() || []) piste.stop(); }
function fermerMicro(p) {
  prise = null; ilot.niveau = 0; corps.classList.remove("ecoute", "tenu", "annule"); p.noeud?.port.postMessage(0); p.noeud?.disconnect(); p.source?.disconnect(); fermerFlux(p);
  if (p.ouvert) capteur.suspend(); if (navigator.audioSession) navigator.audioSession.type = "playback"; vivre();
}
function annulerVoix(texte = "") { const p = prise; if (!p) return; fermerMicro(p); consigne(texte, 1800); if (p.ouvert) poster("/parle", '{"oui": false}'); }

/* Un paquet toutes les 50 ms : sa force, et si c'est de la voix. Le fond de la pièce s'apprend tout seul. */
function prendre(p, paquet) {
  if (prise !== p) return;
  const force = Math.sqrt(paquet.reduce((s, x) => s + x * x, 0) / paquet.length) / 32768, rang = p.son.push(paquet) - 1, parle = force > Math.max(.004, 3 * p.fond);
  p.fond += (force - p.fond) * (force < p.fond ? .3 : parle ? .004 : .05);
  if (parle) { if (p.premier < 0) p.premier = rang; p.dernier = rang; }
  p.fort = Math.max(p.fort * .997, force, .04); ilot.niveau = Math.sqrt(borner((force - p.fond) / (p.fort - p.fond), 0, 1)); p.niveaux.push(ilot.niveau); p.quand = performance.now(); racine.style.setProperty("--voix", ilot.niveau.toFixed(2));
  if (rang > 560) envoyerVoix();  // 28 secondes
  else if (!p.tenu && p.premier >= 0 && rang - p.dernier > 22) envoyerVoix();  // un peu plus d'une seconde de silence
  else if (!p.tenu && p.premier < 0 && rang > 140) annulerVoix("Je n'ai rien entendu.");
}
async function envoyerVoix() {
  const p = prise; if (!p) return;
  if (p.premier < 0) return annulerVoix("Je n'ai rien entendu.");
  fermerMicro(p); consigne(""); converser(); vocal = Date.now();
  const b = bulle("moi", "", Date.now(), true), a = {texte: "", quand: Date.now()}; b.classList.add("points"); b.append(el("i"), el("i"), el("i")); attente.push(a);
  const r = await poster("/voix", new Blob(p.son.slice(Math.max(0, p.premier - 6), p.dernier + 8))), texte = r?.ok && (await r.json().catch(() => ({}))).texte;
  if (texte) { a.texte = b.textContent = texte; b.classList.remove("points"); return; }
  b.remove(); attente = attente.filter(x => x !== a); ilot.reagir("triste", 1.8);
  consigne(r?.ok ? "Je n'ai pas compris. Redis-le ?" : r?.status === 503 ? "Je me réveille. Réessaie dans un instant." : "Ta phrase n'est pas partie.", 3200);
}
/* Sa voix, dessinée dans la case */
function onduler() {
  const p = prise, toile = $("onde"), g = toile.getContext("2d"), r = Math.min(3, devicePixelRatio || 1), l = toile.clientWidth, h = toile.clientHeight; if (!p) return;
  requestAnimationFrame(onduler);
  if (toile.width !== Math.round(l * r)) { toile.width = Math.round(l * r); toile.height = Math.round(h * r); }
  g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, l, h); const pas = 6, glisse = p.quand ? borner((performance.now() - p.quand) / 50, 0, 1) : 0, rouge = corps.classList.contains("annule");
  for (let k = 0; k * pas < l - 30; k++) {
    const x = l - 18 - (k + glisse) * pas, haut = 3 + (h - 18) * (p.niveaux.at(-1 - k) ?? 0) * (k ? 1 : glisse); g.fillStyle = `rgba(${rouge ? "255,140,130" : "125,208,255"},${borner((x - 8) / 70, 0, 1)})`;
    g.beginPath(); g.roundRect(x, (h - haut) / 2, 3.4, haut, 1.7); g.fill();
  }
}
const lacher = () => { appui = 0; prise.tenu = prise.loin = false; corps.classList.remove("tenu", "annule"); if (prise.ouvert) consigne(LIBRE); };  // un simple toucher, ou la question de l'iPhone : elle écoute jusqu'au silence
$("envoi").onpointerdown = e => {
  if (!prise && !corps.classList.contains("vide")) return;
  e.preventDefault(); tient = true; geste = performance.now(); if (prise) return envoyerVoix();
  appui = geste; departX = e.clientX; $("envoi").setPointerCapture(e.pointerId); ecouter(true);
};
$("envoi").onpointermove = e => { if (!appui || !prise) return; const loin = departX - e.clientX > 80; if (loin !== !!prise.loin) { prise.loin = loin; corps.classList.toggle("annule", loin); consigne(loin ? "Relâche pour annuler." : TENU); } };
$("envoi").onpointerup = () => {
  if (!tient) return;  // sinon le « clic » qui suit, celui qui envoie le message écrit, serait pris pour la fin d'un geste du micro
  tient = false; geste = performance.now(); if (!appui || !prise) { appui = 0; return; }
  preparerSon(); capteur?.resume(); if (prise.loin) { appui = 0; annulerVoix("Annulé."); } else if (prise.ouvert && geste - appui > 450) { appui = 0; envoyerVoix(); } else lacher();
};
$("envoi").onpointercancel = () => { tient = false; if (appui && prise) lacher(); };
$("envoi").onclick = e => { if (performance.now() - geste < 900) return e.preventDefault(); if (prise) { e.preventDefault(); envoyerVoix(); } else if (corps.classList.contains("vide")) { e.preventDefault(); ecouter(false); } };  // clavier et VoiceOver
$("envoi").oncontextmenu = e => e.preventDefault();

/* ---------- Écrire, caresser ---------- */
const mot = $("mot");
function ajuster() { mot.style.height = "46px"; mot.style.height = Math.min(132, mot.scrollHeight + 4) + "px"; const plein = !!mot.value.trim(); $("envoi").disabled = !plein && !ENTEND; $("envoi").setAttribute("aria-label", plein || !ENTEND ? "Envoyer" : "Parler"); corps.classList.toggle("ecrit", plein); corps.classList.toggle("vide", !plein && ENTEND); }
mot.oninput = () => { ajuster(); ilot.regarder(borner(mot.value.length / 15 - 1, -1, 1), 1, 1.6); if (!ilot.bref) ilot.reagir("ecrit", .9); };  // ses yeux suivent ce que tu écris
mot.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composeur").requestSubmit(); } };
$("composeur").onsubmit = e => { e.preventDefault(); envoyer(mot.value); mot.value = ""; ajuster(); };
$("voile").onclick = () => { if (!carteOuverte?.accord) fermer(); };
addEventListener("pointermove", e => ilot.regarder((e.clientX / innerWidth - .5) * 2, e.clientY / innerHeight * 1.5 - .3, .9), {passive: true});  // ses yeux suivent ton doigt
let touches = [], frotte = {x: 0, sens: 0, virages: []};
$("caresse").onpointerdown = e => { frotte = {x: e.clientX, y: e.clientY, sens: 0, virages: []}; e.target.setPointerCapture(e.pointerId); if (voix) preparerSon(); };
$("caresse").onpointermove = e => {
  if (!e.buttons) return; const dx = e.clientX - frotte.x, dy = e.clientY - frotte.y, t = performance.now();
  if (!carteOuverte && !regarde && Math.abs(dy) > 56 && !frotte.virages.length) { frotte.y = e.clientY; touches = []; if (dy > 0) accueillir(); else converser(); return; }  // tirer l'île ouvre l'accueil, la repousser rend la conversation
  if (Math.abs(dx) < 14) return;
  if (dx * frotte.sens < 0) frotte.virages.push(t); frotte.sens = dx; frotte.x = e.clientX; frotte.virages = frotte.virages.filter(v => t - v < 1500);
  if (frotte.virages.length >= 3) { frotte.virages = []; ilot.reagir("amour", 2.6); }
};
$("caresse").onclick = e => { const t = performance.now(); if (Math.abs(e.clientY - frotte.y) > 20) return; touches = [...touches.filter(v => t - v < 1100), t]; if (carteOuverte && !carteOuverte.accord) return fermer(); if (touches.length >= 6) { touches = []; ilot.reagir("tourni", 2.2); } else if (touches.length >= 3) ilot.reagir("amour", 2.2); else if (!ilot.bref || ilot.bref[0] !== "amour") ilot.reagir(Math.random() < .5 ? "content" : "clin", 1.2); };
$("fil").onscroll = () => { const f = $("fil"); ilot.regarder(0, f.scrollTop < f.scrollHeight - f.clientHeight - 40 ? -.6 : .8, .5); };

/* ---------- L'écran de l'iPhone : clavier, rotation, installation ---------- */
function mesurer() {
  const v = visualViewport, clavier = v && innerHeight - v.height > 120; racine.style.setProperty("--vh", (v ? v.height : innerHeight) + "px"); corps.style.transform = v && v.offsetTop ? `translateY(${v.offsetTop}px)` : "";
  if (corps.classList.toggle("clavier", !!clavier)) $("fil").scrollTop = $("fil").scrollHeight;
  if (innerWidth !== ilot.W) ilot.mesurer(); else ilot.placer();
}
(window.visualViewport || window).addEventListener("resize", mesurer); visualViewport?.addEventListener("scroll", mesurer); addEventListener("resize", mesurer);
const installee = navigator.standalone || matchMedia("(display-mode: standalone)").matches, iphone = /iPhone|iPad|iPod/.test(navigator.userAgent);
if (iphone && !installee && !localStorage.getItem("vue")) setTimeout(() => { localStorage.setItem("vue", "oui"); if (!carteOuverte) ouvrir({titre: "Installe-moi sur ton iPhone"}, d => d.append(ligne("partage", "1. Touche « Partager »", "Dans la barre de Safari", () => {}), ligne("ajoute", "2. « Sur l'écran d'accueil »", "Puis « Ajouter », en haut à droite", () => {}), el("p", "doux", "Ensuite, ouvre-moi en touchant mes yeux : je prends tout l'écran."))); }, 2600);

corps.classList.add("accueil"); ilot.mesurer(); mesurer(); ajuster(); requestAnimationFrame(m => { ilot.avant = m / 1000; ilot.image(m + 1); }); brancher();
