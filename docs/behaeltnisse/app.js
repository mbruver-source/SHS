/*
 * SHS-Behältnisse nach der VDH PO-SHS ab 01.01.2027: Einzelbehältnis, Behältnisstrecke und Aufbauplan.
 * Es wird nichts gespeichert; jeder Aufruf startet im Ausgangszustand.
 */
(function () {
  'use strict';
  const stage = document.getElementById('stage');
  const M = window.SHSModelle;
  if (!window.THREE || !THREE.OrbitControls || !M) { document.getElementById('err').style.display = 'grid'; return; }
  const T = THREE;
  const panel = document.getElementById('panel');
  if (window.matchMedia('(min-width: 700px)').matches) panel.open = true;

  // ---------- Vorgaben der PO (sinngemäß, mit Abschnitt) ----------
  const PO_BEHAELTNIS = {
    1: ['Runder 5-Liter-Kunststoffeimer mit Deckel und Henkel, mit Beton verfüllt.',
        '3 Riechkammern aus Glas, nach innen luftdicht abgeschlossen, an der Innenwand fixiert.',
        'Austrittsöffnungen nach außen 8 mm, in unterschiedlichen Höhen.'],
    '2-rund': ['Runder 5-Liter-Kunststoffeimer mit Deckel und Henkel, mit Beton verfüllt.',
        '4 Riechkammern aus Glas, nach innen luftdicht abgeschlossen, an der Innenwand fixiert.',
        'Austrittsöffnungen nach außen 8 mm, in unterschiedlichen Höhen.',
        'Der Verein entscheidet, ob runde und/oder eckige Eimer gestellt werden – für alle Teilnehmer gleich.'],
    '2-eckig': ['Eckiger 5- bis 10-Liter-Kunststoffeimer mit Deckel und Henkel, Innenboden mit Sand, Beton o. Ä. beschwert.',
        '4 Riechkammern aus Glas, nach innen luftdicht abgeschlossen, an der Innenwand fixiert.',
        'Austrittsöffnungen nach außen 8 mm, in unterschiedlichen Höhen.',
        'Der Verein entscheidet, ob runde und/oder eckige Eimer gestellt werden – für alle Teilnehmer gleich.'],
    3: ['Behälter mit 10 bis höchstens 30 Liter Fassungsvermögen, z. B. Werkzeugkoffer, Aktenkoffer, Holzkisten, Rucksäcke, Handtaschen.',
        '5 Riechkammern, nach innen luftdicht abgeschlossen.',
        'Austrittsöffnungen nach außen 6 bis 8 mm, in unterschiedlicher Höhe, auch an der Oberseite.']
  };
  const PO_STRECKE = {
    1: ['6 baugleiche Mehrkammereimer mit je 3 Suchkammern.', 'Keine Verleitungen.'],
    2: ['8 baugleiche Mehrkammereimer (rund und/oder eckig) mit je 4 Suchkammern.',
        '2 verschiedene Verleitungen (Spielzeug und/oder Ausbildungsgegenstände).',
        'Eigengeruchsverleitung an den Seitenwänden des Eimers, den der SHS-R bestimmt: mit beiden Handinnenflächen ca. 3 Sek.',
        'Die Verleitungseimer werden variabel in der Strecke positioniert.'],
    3: ['10 unterschiedliche Behältnisse.',
        'Drei materialähnliche Gegenstände zur Differenzierung in drei Behältnissen.',
        '4 verschiedene Verleitungen (Spielzeug und/oder Ausbildungsgegenstände).',
        'Eigengeruchsverleitung an den Seitenwänden des Behältnisses, das der SHS-R bestimmt: mit beiden Handinnenflächen ca. 5 Sek.',
        'Die Verleitungsbehältnisse werden variabel in der Strecke positioniert.']
  };
  const PO_GERADE = 'Alle Behältnisse in einer Geraden, 1,50 m von Mitte zu Mitte.';

  const N = { 1: 6, 2: 8, 3: 10 }, KAMMERN = { 1: 3, 2: 4, 3: 5 };
  const SOLL = { 1: { verleitung: 0, material: 0, eigen: 0 }, 2: { verleitung: 2, material: 0, eigen: 1 }, 3: { verleitung: 4, material: 3, eigen: 1 } };
  const VERLEITUNGEN = ['Ball', 'Kong', 'Beißwurst', 'Stofftier', 'Dummy', 'Apportierholz'];
  const ROLLEN = { leer: 'leer', ziel: 'Suchgegenstand', verleitung: 'Verleitung', material: 'materialähnlicher Gegenstand' };
  const FARBE = { ziel: '#1F8A4C', verleitung: '#2F6FB3', material: '#8A4FB5', eigen: '#E07B1F', leer: '#55636E' };
  const ABST = 15; // 1,50 m
  const DIAS = { '6 mm': 6, '7 mm': 7, '8 mm': 8 };
  const MOUNTS = { 'Geschraubt': 1, 'Genietet': 1, 'Geklebt': 1 };

  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const fmt = (x, d) => x.toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d });
  const rnd = n => Math.floor(Math.random() * n);
  const shuffle = a => { for (let i = a.length - 1; i > 0; i--) { const j = rnd(i + 1); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const meter = i => fmt(i * 1.5, 2) + ' m';

  // ---------- Zustand ----------
  const S = { modus: 'einzel', lk: 1, form: 'rund', lk3: M.LK3[0].id };
  const CFG = {}, LEVEL = {}, BALLAST = {}, STRECKE = {};
  const keyEinzel = () => S.lk === 1 ? 'lk1' : S.lk === 2 ? 'lk2-' + S.form : S.lk3;
  function cfg(k) {
    if (!CFG[k]) { CFG[k] = M.defaultMounts(k); CFG[k].forEach(j => { j.removed = false; j.lift = 0; }); }
    return CFG[k];
  }
  const level = k => LEVEL[k] != null ? LEVEL[k] : (LEVEL[k] = M.roundDefaultLevel(cfg(k)));
  const ballast = k => BALLAST[k] || (BALLAST[k] = { h: 0.4, art: 'Beton' });
  function resetAll() {
    [CFG, LEVEL, BALLAST].forEach(o => Object.keys(o).forEach(k => delete o[k]));
  }

  // ---------- Szene ----------
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.outputEncoding = T.sRGBEncoding;
  stage.appendChild(renderer.domElement);

  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(35, 1, 0.05, 800);
  const controls = new T.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.dampingFactor = 0.08;
  controls.minDistance = 1.2; controls.maxDistance = 20;
  controls.maxPolarAngle = Math.PI;
  controls.autoRotate = !reduceMotion; controls.autoRotateSpeed = 1.1;
  controls.addEventListener('start', () => { controls.autoRotate = false; });

  scene.add(new T.HemisphereLight(0xffffff, 0x8a9299, 0.8));
  const sun = new T.DirectionalLight(0xffffff, 0.85);
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
  scene.add(sun); scene.add(sun.target);
  const fill = new T.DirectionalLight(0xdfe8ff, 0.3); fill.position.set(-4, 2, -3); scene.add(fill);
  const under = new T.DirectionalLight(0xffffff, 0.45); under.position.set(1, -6, 2); scene.add(under);
  function setSun(cx, half, height) {
    sun.position.set(cx + half * 0.6, height * 2.2 + 5, half * 0.5 + 3); sun.target.position.set(cx, 0, 0);
    Object.assign(sun.shadow.camera, { left: -half, right: half, top: half, bottom: -half, near: 0.5, far: height * 4 + half * 3 + 20 });
    sun.shadow.camera.updateProjectionMatrix();
  }

  const floor = new T.Mesh(new T.PlaneGeometry(600, 600), new T.ShadowMaterial({ opacity: 0.22 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

  let freeW = 1;
  const viewAspect = () => freeW / Math.max(stage.clientHeight, 1);
  function fitTo(obj, dir, factor) {
    const box = new T.Box3().setFromObject(obj), c = box.getCenter(new T.Vector3()), size = box.getSize(new T.Vector3());
    const r = size.length() / 2; // Radius der Hüllkugel
    const vfov = T.MathUtils.degToRad(camera.fov / 2), hfov = Math.atan(Math.tan(vfov) * viewAspect());
    const d = r * (factor || 1.25) / Math.sin(Math.min(vfov, hfov));
    camera.position.copy(c).add(dir.clone().normalize().multiplyScalar(d));
    controls.target.copy(c); controls.maxDistance = d * 3; controls.minDistance = Math.min(1.2, r);
    controls.update();
  }

  // ===================================================================================
  // Einzelbehältnis
  // ===================================================================================
  let model = null, modelKey = null, interior = null;
  let xray = false, openTarget = 0, openNow = 0;

  function buildModel() {
    const k = keyEinzel();
    if (model && modelKey === k) return false;
    if (interior) { interior.cleanup(); interior = null; }
    if (model) { scene.remove(model.group); M.disposeObject(model.group); }
    model = M.makeModel(k); modelKey = k; scene.add(model.group);
    openNow = openTarget; M.setLid(model, openNow);
    return true;
  }
  function rebuildInterior() {
    if (interior) interior.cleanup();
    const k = modelKey;
    interior = model.kind === 'rund'
      ? M.buildRoundInterior(model, cfg(k), level(k))
      : M.buildBoxInterior(model, cfg(k), k === 'lk2-eckig' ? ballast(k) : null);
    applyXray();
  }
  function applyXray() {
    const sh = m => { m.transparent = xray; m.opacity = xray ? 0.17 : 1; m.depthWrite = !xray; m.needsUpdate = true; };
    if (model) model.shellMats.forEach(sh);
    [M.MATS.concrete, M.MATS.sand, M.MATS.cavityWall, M.MATS.pocket].forEach(m => { m.transparent = xray; m.opacity = xray ? 0.28 : 1; m.depthWrite = !xray; m.needsUpdate = true; });
  }
  function resetEinzelView() {
    if (!model) return;
    fitTo(model.group, new T.Vector3(3.6, 3.0, 5.0));
    const half = Math.max(model.width, model.depth, model.top) * 1.3 + 1;
    setSun(0, half, model.top);
  }

  function showEinzel(resetCam) {
    const changed = buildModel();
    rebuildInterior();
    if (changed || resetCam) resetEinzelView();
  }

  // ===================================================================================
  // Behältnisstrecke
  // ===================================================================================
  let streckeGroup = null, streckeHits = [], markSlot = -1;

  function wuerfeln(lk) {
    const n = N[lk], soll = SOLL[lk], K = KAMMERN[lk];
    const slots = Array.from({ length: n }, () => ({ rolle: 'leer', kammer: null, gegenstand: null, eigen: false }));
    const idx = shuffle([...Array(n).keys()]);
    let k = 0;
    const z = slots[idx[k++]]; z.rolle = 'ziel'; z.kammer = 1 + rnd(K);
    const items = shuffle(VERLEITUNGEN.slice());
    for (let v = 0; v < soll.verleitung; v++) { const s = slots[idx[k++]]; s.rolle = 'verleitung'; s.gegenstand = items[v]; }
    for (let v = 0; v < soll.material; v++) { const s = slots[idx[k++]]; s.rolle = 'material'; s.kammer = 1 + rnd(K); }
    if (soll.eigen) {
      const cand = slots.filter(s => s.rolle === 'leer' || s.rolle === 'verleitung');
      cand[rnd(cand.length)].eigen = true;
    }
    STRECKE[lk] = { slots, order: lk === 3 ? shuffle(M.LK3.map(v => v.id)) : null };
  }
  const strecke = () => { if (!STRECKE[S.lk]) wuerfeln(S.lk); return STRECKE[S.lk]; };
  const slotKey = i => S.lk === 1 ? 'lk1' : S.lk === 2 ? 'lk2-' + S.form : strecke().order[i];
  const slotName = i => S.lk === 3 ? M.typeOf(slotKey(i)).name : (S.lk === 2 && S.form === 'eckig' ? 'Eckiger Mehrkammereimer' : 'Runder Mehrkammereimer');

  function pruefen(lk, st) {
    const soll = SOLL[lk], s = st.slots, out = [];
    const cnt = r => s.filter(x => x.rolle === r).length;
    const ziel = cnt('ziel');
    out.push({ ok: ziel === 1, text: 'Suchgegenstand: ' + ziel + ' von 1 Behältnis' });
    if (soll.verleitung || cnt('verleitung')) {
      const v = cnt('verleitung');
      out.push({ ok: v === soll.verleitung, text: 'Verleitungen: ' + v + ' von ' + soll.verleitung });
      const g = s.filter(x => x.rolle === 'verleitung').map(x => x.gegenstand);
      if (new Set(g).size !== g.length) out.push({ ok: false, text: 'Die Verleitungen müssen verschieden sein.' });
    }
    if (soll.material || cnt('material')) {
      const m = cnt('material');
      out.push({ ok: m === soll.material, text: 'Materialähnliche Gegenstände: ' + m + ' von ' + soll.material + (soll.material ? ' (je eigenes Behältnis)' : '') });
    }
    const e = s.filter(x => x.eigen);
    if (soll.eigen || e.length) {
      out.push({ ok: e.length === soll.eigen, text: 'Eigengeruchsverleitung: ' + e.length + ' von ' + soll.eigen + ' Behältnis' });
      if (e.some(x => x.rolle === 'ziel')) out.push({ ok: false, text: 'Eigengeruch liegt am Behältnis mit dem Suchgegenstand.' });
      if (e.some(x => x.rolle === 'material')) out.push({ ok: false, text: 'Eigengeruch liegt an einem Behältnis mit materialähnlichem Gegenstand.' });
    }
    return out;
  }

  // Beschriftung über einem Behältnis (feste Größe in der 3D-Welt, siehe sizeSprites)
  function labelSprite(nr, slot) {
    const c = document.createElement('canvas'); c.width = 320; c.height = 160;
    const x = c.getContext('2d');
    const font = '"Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif';
    const lines = [];
    if (slot.rolle === 'ziel') lines.push(['Suchgegenstand', FARBE.ziel], ['Kammer ' + slot.kammer, FARBE.ziel]);
    if (slot.rolle === 'verleitung') lines.push(['Verleitung', FARBE.verleitung], [slot.gegenstand || '', FARBE.verleitung]);
    if (slot.rolle === 'material') lines.push(['materialähnlich', FARBE.material], ['Kammer ' + slot.kammer, FARBE.material]);
    if (slot.eigen) lines.push(['Eigengeruch', FARBE.eigen]);
    x.fillStyle = 'rgba(255,255,255,0.92)';
    const h = 64 + lines.length * 30;
    x.beginPath(); x.moveTo(20, 0); x.arcTo(320, 0, 320, h, 20); x.arcTo(320, h, 0, h, 20); x.arcTo(0, h, 0, 0, 20); x.arcTo(0, 0, 320, 0, 20); x.fill();
    x.fillStyle = '#1E2A33'; x.font = '800 48px ' + font; x.textAlign = 'center'; x.textBaseline = 'top';
    x.fillText(String(nr), 160, 8);
    x.font = '700 26px ' + font;
    lines.forEach((l, i) => { x.fillStyle = l[1]; x.fillText(l[0], 160, 60 + i * 30); });
    const tex = new T.CanvasTexture(c); tex.encoding = T.sRGBEncoding; tex.shsTemp = true;
    const sp = new T.Sprite(new T.SpriteMaterial({ map: tex, depthTest: false }));
    sp.renderOrder = 10;
    sp.userData.ratio = 320 / 160;
    sp.center.set(0.5, 1 - h / 160); // Unterkante der Beschriftung sitzt auf der Position
    return sp;
  }

  // Verleitung auf dem Behältnis
  function verleitungObj(name) {
    const g = new T.Group(), m = (c, r) => M.std(c, r || 0.6);
    const add = (geo, mat, x, y, z, rx, rz) => { const o = M.cast(new T.Mesh(geo, mat)); o.position.set(x || 0, y || 0, z || 0); o.rotation.set(rx || 0, 0, rz || 0); g.add(o); return o; };
    switch (name) {
      case 'Ball': add(new T.SphereGeometry(0.35, 24, 16), m(0xD23A2E, 0.5), 0, 0.35); break;
      case 'Kong': { const r = m(0xC0262D, 0.55); add(new T.SphereGeometry(0.34, 20, 14), r, 0, 0.34); add(new T.SphereGeometry(0.26, 20, 14), r, 0, 0.78); add(new T.SphereGeometry(0.18, 20, 14), r, 0, 1.08); break; }
      case 'Beißwurst': { const r = m(0x2E7D6B, 0.8); add(new T.CylinderGeometry(0.22, 0.22, 1.4, 20), r, 0, 0.22, 0, 0, Math.PI / 2); add(new T.TorusGeometry(0.2, 0.05, 8, 20), m(0x1E2A33), 0.85, 0.3); break; }
      case 'Stofftier': { const r = m(0x9C6B3C, 0.95); add(new T.SphereGeometry(0.42, 20, 14), r, 0, 0.42); add(new T.SphereGeometry(0.28, 20, 14), r, 0, 0.98); [-1, 1].forEach(s => add(new T.SphereGeometry(0.1, 12, 8), r, s * 0.2, 1.22)); break; }
      case 'Dummy': { add(new T.CylinderGeometry(0.28, 0.28, 1.3, 20), m(0xE87A1F, 0.7), 0, 0.28, 0, 0, Math.PI / 2); add(new T.TorusGeometry(0.22, 0.04, 8, 20), m(0x8C9399, 0.6), 0.8, 0.28, 0, 0, Math.PI / 2); break; }
      default: { const w = M.std(0xC49A64, 0.8); add(new T.CylinderGeometry(0.1, 0.1, 1.2, 14), w, 0, 0.22, 0, 0, Math.PI / 2); [-0.6, 0.6].forEach(x => add(new T.BoxGeometry(0.16, 0.44, 0.44), w, x, 0.22)); }
    }
    return g;
  }

  function buildStrecke() {
    clearStrecke();
    const st = strecke(), n = N[S.lk], g = new T.Group();
    streckeHits = [];
    let maxTop = 0;
    st.slots.forEach((slot, i) => {
      const mdl = M.makeModel(slotKey(i), { light: true });
      const x = i * ABST;
      mdl.group.position.x = x; g.add(mdl.group);
      maxTop = Math.max(maxTop, mdl.top);
      const rad = Math.hypot(mdl.width, mdl.depth) / 2;
      // Bodenmarkierung nach Belegung
      if (slot.rolle !== 'leer') {
        const ring = new T.Mesh(new T.RingGeometry(rad + 0.3, rad + 0.7, 48), new T.MeshBasicMaterial({ color: new T.Color(FARBE[slot.rolle]), side: T.DoubleSide }));
        ring.rotation.x = -Math.PI / 2; ring.position.set(x, 0.01, 0); g.add(ring);
      }
      if (slot.eigen) {
        const band = new T.Mesh(new T.TorusGeometry(rad + 0.08, 0.07, 8, 48), new T.MeshBasicMaterial({ color: new T.Color(FARBE.eigen) }));
        band.rotation.x = Math.PI / 2; band.position.set(x, mdl.top * 0.5, 0); g.add(band);
      }
      let labelY = mdl.top + 0.6;
      if (slot.rolle === 'verleitung' && slot.gegenstand) {
        const v = verleitungObj(slot.gegenstand); v.position.set(x, mdl.top, 0); g.add(v);
        labelY = mdl.top + 1.8;
      }
      const sp = labelSprite(i + 1, slot); sp.position.set(x, labelY, 0); g.add(sp);
      const hit = new T.Mesh(new T.BoxGeometry(Math.max(mdl.width, 3) + 1, mdl.top + 1.5, Math.max(mdl.depth, 3) + 1), M.MATS.invisible);
      hit.position.set(x, (mdl.top + 1.5) / 2, 0); hit.userData.slot = i; g.add(hit); streckeHits.push(hit);
    });
    // Strecke am Boden, Mittenmarken, Ansatz und Maß 1,50 m
    const len = (n - 1) * ABST;
    const strip = new T.Mesh(new T.PlaneGeometry(len + 2 * ABST, 9), new T.MeshBasicMaterial({ color: 0x1E2A33, transparent: true, opacity: 0.06, depthWrite: false }));
    strip.rotation.x = -Math.PI / 2; strip.position.set(len / 2, 0.005, 0); g.add(strip);
    const lineMat = new T.MeshBasicMaterial({ color: 0x55636E });
    const axis = new T.Mesh(new T.BoxGeometry(len + ABST, 0.02, 0.06), lineMat); axis.position.set(len / 2, 0.02, 3.6); g.add(axis);
    for (let i = 0; i < n; i++) { const t = new T.Mesh(new T.BoxGeometry(0.06, 0.02, 0.8), lineMat); t.position.set(i * ABST, 0.02, 3.6); g.add(t); }
    const dim = textSprite('1,50 m', '#1E2A33'); dim.position.set(ABST / 2, 0.3, 3.6); g.add(dim);
    const flagPole = new T.Mesh(new T.CylinderGeometry(0.06, 0.06, 3, 8), lineMat); flagPole.position.set(-ABST * 0.6, 1.5, 0); g.add(flagPole);
    const flag = new T.Mesh(new T.BoxGeometry(1.2, 0.7, 0.04), new T.MeshBasicMaterial({ color: 0xE8B500 })); flag.position.set(-ABST * 0.6 + 0.6, 2.6, 0); g.add(flag);
    const ans = textSprite('Ansatz', '#1E2A33'); ans.position.set(-ABST * 0.6, 3.3, 0); g.add(ans);
    streckeGroup = g; scene.add(g);
    streckeGroup.userData.len = len; streckeGroup.userData.top = maxTop;
    sizeSprites();
  }
  function textSprite(text, color) {
    const c = document.createElement('canvas'); c.width = 256; c.height = 64;
    const x = c.getContext('2d');
    x.fillStyle = 'rgba(255,255,255,0.85)'; x.fillRect(0, 8, 256, 48);
    x.fillStyle = color; x.font = '700 34px "Segoe UI", system-ui, -apple-system, Arial, sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle';
    x.fillText(text, 128, 33);
    const tex = new T.CanvasTexture(c); tex.encoding = T.sRGBEncoding; tex.shsTemp = true;
    const sp = new T.Sprite(new T.SpriteMaterial({ map: tex, depthTest: false }));
    sp.renderOrder = 9; sp.userData.ratio = 4; sp.userData.small = true;
    return sp;
  }
  function sizeSprites() {
    if (!streckeGroup) return;
    // Beschriftungen in fester Weltgröße (schmaler als der Abstand von 1,50 m), damit sie sich nie überdecken
    streckeGroup.traverse(o => {
      if (!o.isSprite) return;
      const s = o.userData.small ? 1.8 : 5;
      o.scale.set(s * o.userData.ratio, s, 1);
    });
  }
  function clearStrecke() {
    if (!streckeGroup) return;
    scene.remove(streckeGroup); M.disposeObject(streckeGroup); streckeGroup = null; streckeHits = [];
  }
  function resetStreckeView() {
    if (!streckeGroup) return;
    const len = streckeGroup.userData.len, cx = len / 2;
    // Schräg von vorn links: die ganze Strecke im Bild, vorn etwas größer
    fitTo(streckeGroup, viewAspect() < 1 ? new T.Vector3(-1, 0.55, 0.5) : new T.Vector3(-0.75, 0.5, 0.9), 0.52);
    const shift = new T.Vector3(-len * 0.1, 0, 0); camera.position.add(shift); controls.target.add(shift);
    controls.maxDistance = 400; controls.minDistance = 3;
    controls.update();
    setSun(cx, cx + ABST + 5, streckeGroup.userData.top);
  }

  // ===================================================================================
  // Panel
  // ===================================================================================
  const rowsEl = document.getElementById('rows'), sumEl = document.getElementById('summary');
  const opts = (obj, sel) => Object.keys(obj).map(k => '<option' + (k === sel ? ' selected' : '') + '>' + esc(k) + '</option>').join('');
  const optList = (list, sel) => list.map(([v, t]) => '<option value="' + esc(v) + '"' + (String(v) === String(sel) ? ' selected' : '') + '>' + esc(t) + '</option>').join('');
  const ul = items => '<ul>' + items.map(t => '<li>' + esc(t) + '</li>').join('') + '</ul>';

  function formSwitch() {
    if (S.lk !== 2) return '';
    return '<div class="row"><div class="row-title">Eimerform<small>Für alle Teilnehmer gleich (5.7)</small></div>' +
      '<div class="seg" role="group" aria-label="Eimerform">' +
      ['rund', 'eckig'].map(f => '<button type="button" data-form="' + f + '" aria-pressed="' + (S.form === f) + '">' + f + '</button>').join('') + '</div></div>';
  }
  function poBlock(items, title) {
    return '<div class="row po"><h2>' + esc(title) + '</h2>' + ul(items) + '</div>';
  }

  function renderPanel() {
    if (S.modus === 'strecke') return renderStreckePanel();
    document.getElementById('panelTitle').textContent = 'Vorgabe und Bauvorschlag';
    const k = modelKey, list = cfg(k), lk3 = S.lk === 3, eckig = k === 'lk2-eckig', rund = model.kind === 'rund';
    const poKey = S.lk === 2 ? '2-' + S.form : S.lk;
    let html = formSwitch();
    if (lk3) html += '<div class="row"><label class="fields-one">Behältnis<select id="lk3sel">' + optList(M.LK3.map(v => [v.id, v.name]), S.lk3) + '</select></label></div>';
    html += poBlock(PO_BEHAELTNIS[poKey], 'Vorgabe der PO (5.7)');
    html += '<div class="row"><h2>Bauvorschlag</h2><p class="note">Maße, Glasbefestigung, Abdichtung und Gewicht sind ein Vorschlag, keine Vorgabe der PO.' +
      (lk3 ? ' Das Material der Riechkammern ist in LK 3 frei (z. B. Glas, Metalldose, fester Kunststoff), Hauptsache nach innen luftdicht; das Modell zeigt Gläser als Beispiel.' : '') + '</p></div>';
    if (rund) {
      html += '<div class="row"><div class="row-head"><span class="row-title">Betonhöhe <span id="cHeight">' + fmt(M.roundConcrete(list, level(k)).cm, 1) + ' cm</span>' +
        '<small>über dem Innenboden, Standard: untere Gläser zu etwa einem Drittel bedeckt</small></span></div>' +
        '<input type="range" id="cLevel" min="' + (M.RB.FLOOR + 0.1) + '" max="' + M.RB.LEVEL + '" step="0.05" value="' + level(k) + '" aria-label="Betonhöhe">' +
        '<p class="stats" id="cStats">' + statsText() + '</p></div>';
    }
    if (eckig) {
      const b = ballast(k);
      html += '<div class="row"><div class="row-head"><span class="row-title">Beschwerter Boden <span id="cHeight">' + fmt(b.h * 10, 1) + ' cm</span>' +
        '<small>Innenboden mit Sand oder Beton beschwert (5.7)</small></span></div>' +
        '<input type="range" id="bLevel" min="0.1" max="0.5" step="0.05" value="' + b.h + '" aria-label="Höhe der Beschwerung">' +
        '<div class="fields"><label class="wide">Material<select id="bArt">' + opts({ Beton: 1, Sand: 1 }, b.art) + '</select></label></div>' +
        '<p class="stats" id="cStats">' + statsText() + '</p></div>';
    }
    html += list.map((j, i) => {
      const pos = rund ? Math.round(j.y * 10) + ' cm Höhe' : (j.wall === 'top' ? 'Oberseite' : M.WALL_NAMES[j.wall] + ', ' + Math.round((M.boxMountPose(model, j).yAbs - model.p.ft) * 10) + ' cm Höhe');
      return '<div class="row"><div class="row-head"><span class="badge">' + (i + 1) + '</span>' +
        '<span class="row-title">Kammer ' + (i + 1) + '<small>' + esc(pos) + ', ' + j.dia + ' mm</small></span>' +
        '<button type="button" data-remove="' + i + '" aria-pressed="' + j.removed + '">' + (j.removed ? 'Glas einsetzen' : 'Glas entnehmen') + '</button></div>' +
        '<div class="fields"><label class="wide">Abdichtung<select data-seal="' + i + '">' + opts(M.SEALANTS, j.seal) + '</select>' +
        '<span class="note">' + esc(M.SEALANTS[j.seal].note) + '</span></label>' +
        (lk3 ? '<label>Lochgröße<select data-dia="' + i + '">' + opts(DIAS, j.dia + ' mm') + '</select></label>' : '') +
        (!rund ? '<label' + (lk3 ? '' : ' class="wide"') + '>Glasdeckel<select data-mount="' + i + '">' + opts(MOUNTS, j.mount) + '</select></label>' : '') +
        '</div></div>';
    }).join('');
    rowsEl.innerHTML = html;
    renderSummary();
  }
  function statsText() {
    const k = modelKey, list = cfg(k);
    if (model.kind === 'rund') {
      const st = M.roundConcrete(list, level(k));
      return 'Beton ca. ' + fmt(st.liters, 1) + ' l, ca. ' + fmt(st.kg, 1) + ' kg. Eimer gesamt ca. ' + fmt(st.total, 1) + ' kg.';
    }
    const b = ballast(k), p = model.p, v = 2 * p.ix * 2 * p.iz * b.h, kg = v * (b.art === 'Sand' ? 1.6 : 2.3);
    return b.art + ' ca. ' + fmt(v, 1) + ' l, ca. ' + fmt(kg, 1) + ' kg. Eimer gesamt ca. ' + fmt(kg + 0.6 + 0.15 * list.length, 1) + ' kg.';
  }
  function renderSummary() {
    if (S.modus !== 'einzel') return;
    const k = modelKey, list = cfg(k), t = M.typeOf(k);
    const count = key => list.reduce((m, j) => (m[j[key]] = (m[j[key]] || 0) + 1, m), {});
    const li = m => Object.entries(m).map(([a, b]) => '<li>' + esc(a) + ' (' + b + '×)</li>').join('');
    const inside = list.filter(j => !j.removed).length;
    let first;
    if (model.kind === 'rund') {
      first = '<li>Runder Kunststoffeimer 5 Liter, weiß, mit Deckel und Henkel, 3 Schrauben durch den Boden</li><li>Beton ' + fmt(M.roundConcrete(list, level(k)).cm, 1) + ' cm hoch, ca. ' + fmt(M.roundConcrete(list, level(k)).kg, 1) + ' kg</li>';
    } else {
      const p = model.p, l = model.liters, grenze = S.lk === 3 ? [10, 30] : [5, 10];
      const ok = l >= grenze[0] - 1e-9 && l <= grenze[1] + 1e-9;
      first = '<li>' + esc(t.name) + ', innen ' + fmt(p.ix * 20, 0) + ' × ' + fmt(p.iz * 20, 0) + ' × ' + fmt(p.ih * 10, 0) + ' cm</li>' +
        '<li class="' + (ok ? 'ok' : 'warn') + '">Fassungsvermögen ca. ' + fmt(l, 1) + ' Liter (PO: ' + grenze[0] + ' bis ' + grenze[1] + ' l)</li>' +
        (k === 'lk2-eckig' ? '<li>Boden mit ' + esc(ballast(k).art) + ' beschwert, ' + fmt(ballast(k).h * 10, 1) + ' cm</li>' : '');
    }
    const diaCount = list.reduce((m, j) => (m[j.dia + ' mm'] = (m[j.dia + ' mm'] || 0) + 1, m), {});
    const hasTop = list.some(j => j.wall === 'top');
    sumEl.innerHTML = '<h2>Verbaut</h2><ul>' + first +
      '<li>' + list.length + ' Riechkammern, ' + inside + ' Gläser eingesetzt</li>' +
      (S.lk === 3 ? '<li class="' + (hasTop ? 'ok' : 'warn') + '">' + (hasTop ? 'Eine Öffnung an der Oberseite (PO 5.7)' : 'Keine Öffnung an der Oberseite (PO 5.7 verlangt auch dort eine)') + '</li>' : '') + '</ul>' +
      '<h2>Lochgröße</h2><ul>' + li(diaCount) + '</ul>' +
      (model.kind !== 'rund' ? '<h2>Glasdeckel befestigt</h2><ul>' + li(count('mount')) + '</ul>' : '') +
      '<h2>Abdichtung</h2><ul>' + li(count('seal')) + '</ul>';
  }

  function renderStreckePanel() {
    document.getElementById('panelTitle').textContent = 'Belegung der Strecke';
    const st = strecke(), lk = S.lk, K = KAMMERN[lk];
    const rollen = [['leer', 'leer'], ['ziel', 'Suchgegenstand']];
    if (lk >= 2) rollen.push(['verleitung', 'Verleitung']);
    if (lk === 3) rollen.push(['material', 'materialähnlicher Gegenstand']);
    let html = formSwitch();
    html += poBlock(PO_STRECKE[lk].concat([PO_GERADE]), 'Vorgabe der PO (12.3)');
    html += '<div class="row"><h2>Prüfung der Belegung</h2><ul class="check" id="check"></ul></div>';
    html += st.slots.map((s, i) => {
      return '<div class="row slot' + (i === markSlot ? ' mark' : '') + '" id="slot' + i + '"><div class="row-head"><span class="badge" style="background:' + FARBE[s.rolle] + '">' + (i + 1) + '</span>' +
        '<span class="row-title">' + esc(slotName(i)) + '<small>' + (i === 0 ? 'erstes Behältnis' : meter(i) + ' vom ersten') + '</small></span></div>' +
        '<div class="fields"><label' + (s.rolle === 'leer' ? ' class="wide"' : '') + '>Belegung<select data-rolle="' + i + '">' + optList(rollen, s.rolle) + '</select></label>' +
        (s.rolle === 'ziel' || s.rolle === 'material' ? '<label>Kammer<select data-kammer="' + i + '">' + optList([...Array(K).keys()].map(x => [x + 1, 'Kammer ' + (x + 1)]), s.kammer) + '</select></label>' : '') +
        (s.rolle === 'verleitung' ? '<label>Gegenstand<select data-gegenstand="' + i + '">' + optList(VERLEITUNGEN.map(v => [v, v]), s.gegenstand) + '</select></label>' : '') +
        (lk >= 2 ? '<label class="wide check-label"><input type="checkbox" data-eigen="' + i + '"' + (s.eigen ? ' checked' : '') + '> Eigengeruchsverleitung an diesem Behältnis</label>' : '') +
        '</div></div>';
    }).join('');
    rowsEl.innerHTML = html;
    renderCheck();
    sumEl.innerHTML = '<p class="note">Verleitungen liegen auf dem Behältnis, Suchgegenstand und materialähnliche Gegenstände in einer Riechkammer. ' +
      '„Neu würfeln“ verteilt alles neu; jede Belegung lässt sich hier von Hand ändern.</p>';
  }
  function renderCheck() {
    const el = document.getElementById('check'); if (!el) return;
    el.innerHTML = pruefen(S.lk, strecke()).map(c => '<li class="' + (c.ok ? 'ok' : 'warn') + '">' + (c.ok ? '✓ ' : '⚠ ') + esc(c.text) + '</li>').join('');
  }

  rowsEl.addEventListener('change', e => {
    const t = e.target;
    if (S.modus === 'strecke') {
      const st = strecke(), d = t.dataset;
      if (d.rolle != null) {
        const s = st.slots[+d.rolle]; s.rolle = t.value;
        s.kammer = (s.rolle === 'ziel' || s.rolle === 'material') ? (s.kammer || 1) : null;
        if (s.rolle === 'verleitung' && !s.gegenstand) {
          const used = st.slots.filter(x => x.rolle === 'verleitung' && x !== s).map(x => x.gegenstand);
          s.gegenstand = VERLEITUNGEN.find(v => !used.includes(v)) || VERLEITUNGEN[0];
        }
        if (s.rolle !== 'verleitung') s.gegenstand = null;
        markSlot = +d.rolle; renderPanel();
        const sel = rowsEl.querySelector('[data-rolle="' + d.rolle + '"]'); if (sel) sel.focus();
      }
      if (d.kammer != null) st.slots[+d.kammer].kammer = +t.value;
      if (d.gegenstand != null) st.slots[+d.gegenstand].gegenstand = t.value;
      if (d.eigen != null) st.slots[+d.eigen].eigen = t.checked;
      renderCheck(); buildStrecke(); renderPlanIfOpen();
      return;
    }
    if (t.id === 'lk3sel') { S.lk3 = t.value; showEinzel(true); setHeader(); renderPanel(); return; }
    if (t.id === 'cLevel' || t.id === 'bLevel') return;
    const list = cfg(modelKey);
    if (t.id === 'bArt') { ballast(modelKey).art = t.value; document.getElementById('cStats').textContent = statsText(); rebuildInterior(); renderSummary(); return; }
    if (t.dataset.seal) { list[+t.dataset.seal].seal = t.value; t.parentNode.querySelector('.note').textContent = M.SEALANTS[t.value].note; }
    if (t.dataset.dia) { list[+t.dataset.dia].dia = DIAS[t.value]; }
    if (t.dataset.mount) list[+t.dataset.mount].mount = t.value;
    rebuildInterior(); renderSummary();
    if (t.dataset.dia) renderPanel();
  });
  let levelPending = false;
  rowsEl.addEventListener('input', e => {
    const t = e.target;
    if (t.id !== 'cLevel' && t.id !== 'bLevel') return;
    if (t.id === 'cLevel') { LEVEL[modelKey] = +t.value; document.getElementById('cHeight').textContent = fmt(M.roundConcrete(cfg(modelKey), level(modelKey)).cm, 1) + ' cm'; }
    else { ballast(modelKey).h = +t.value; document.getElementById('cHeight').textContent = fmt(+t.value * 10, 1) + ' cm'; }
    document.getElementById('cStats').textContent = statsText();
    if (!levelPending) { levelPending = true; requestAnimationFrame(() => { levelPending = false; rebuildInterior(); renderSummary(); }); }
  });
  rowsEl.addEventListener('click', e => {
    const f = e.target.closest('[data-form]');
    if (f) { S.form = f.dataset.form; refresh(true); return; }
    const b = e.target.closest('[data-remove]'); if (b) toggleJar(+b.dataset.remove);
  });

  function toggleJar(i) {
    const j = cfg(modelKey)[i];
    j.removed = !j.removed;
    if (j.removed && !openTarget) toggleLid();
    if (reduceMotion) { j.lift = j.removed ? (interior.jarObjs[i].target()) : 0; interior.jarObjs[i].apply(j.lift); }
    renderPanel();
  }

  // ===================================================================================
  // Moduswechsel, Werkzeugleiste
  // ===================================================================================
  const titleEl = document.getElementById('title'), subEl = document.getElementById('subtitle');
  function setHeader() {
    if (S.modus === 'strecke') {
      titleEl.textContent = 'Behältnisstrecke LK ' + S.lk;
      subEl.textContent = N[S.lk] + (S.lk === 3 ? ' unterschiedliche Behältnisse' : ' baugleiche Mehrkammereimer') + ' in einer Geraden, 1,50 m von Mitte zu Mitte. Behältnis antippen zum Belegen.';
    } else {
      titleEl.textContent = 'SHS-Behältnis LK ' + S.lk;
      subEl.textContent = S.lk === 1 ? 'Runder 5-Liter-Eimer, 3 Riechkammern, 8-mm-Öffnungen auf unterschiedlichen Höhen.'
        : S.lk === 2 ? (S.form === 'rund' ? 'Runder 5-Liter-Eimer' : 'Eckiger Eimer mit beschwertem Boden') + ', 4 Riechkammern, 8-mm-Öffnungen.'
        : M.typeOf(S.lk3).name + ', 5 Riechkammern, 6- bis 8-mm-Öffnungen, auch an der Oberseite.';
    }
  }
  function refresh(resetCam) {
    const einzel = S.modus === 'einzel';
    document.querySelectorAll('[data-modus]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.modus === S.modus)));
    document.querySelectorAll('[data-lk]').forEach(b => b.setAttribute('aria-pressed', String(+b.dataset.lk === S.lk)));
    document.querySelectorAll('.nur-einzel').forEach(b => { b.hidden = !einzel; });
    document.querySelectorAll('.nur-strecke').forEach(b => { b.hidden = einzel; });
    if (einzel) {
      clearStrecke(); floor.visible = true;
      showEinzel(resetCam);
      model.group.visible = true;
    } else {
      if (model) model.group.visible = false;
      controls.autoRotate = false;
      buildStrecke();
      if (resetCam) resetStreckeView();
    }
    setHeader(); renderPanel(); renderPlanIfOpen();
  }
  document.querySelectorAll('[data-modus]').forEach(b => b.addEventListener('click', () => {
    if (S.modus === b.dataset.modus) return;
    S.modus = b.dataset.modus; markSlot = -1;
    if (S.modus === 'strecke' && xray) { xray = false; xrayBtn.setAttribute('aria-pressed', 'false'); applyXray(); }
    refresh(true);
  }));
  document.querySelectorAll('[data-lk]').forEach(b => b.addEventListener('click', () => {
    if (S.lk === +b.dataset.lk) return;
    S.lk = +b.dataset.lk; markSlot = -1; refresh(true);
  }));

  const xrayBtn = document.getElementById('xray');
  xrayBtn.addEventListener('click', () => { xray = !xray; xrayBtn.setAttribute('aria-pressed', String(xray)); applyXray(); });
  const lidBtn = document.getElementById('lid');
  function toggleLid() {
    openTarget = openTarget ? 0 : 1;
    lidBtn.setAttribute('aria-pressed', String(!!openTarget));
    lidBtn.textContent = openTarget ? 'Deckel schließen' : 'Deckel öffnen';
    if (reduceMotion) { openNow = openTarget; if (model) M.setLid(model, openNow); }
  }
  lidBtn.addEventListener('click', toggleLid);
  document.getElementById('below').addEventListener('click', () => {
    controls.autoRotate = false;
    fitTo(model.group, new T.Vector3(0.25, -3.2, 1.0));
  });
  document.getElementById('reset').addEventListener('click', () => {
    resetAll();
    if (openTarget) toggleLid();
    if (xray) { xray = false; xrayBtn.setAttribute('aria-pressed', 'false'); }
    if (interior) { interior.cleanup(); interior = null; }
    if (model) { scene.remove(model.group); M.disposeObject(model.group); model = null; modelKey = null; }
    refresh(true);
  });
  document.getElementById('wuerfeln').addEventListener('click', () => { wuerfeln(S.lk); markSlot = -1; buildStrecke(); renderPanel(); renderPlanIfOpen(); });
  document.getElementById('ansicht').addEventListener('click', resetStreckeView);

  // ---------- Antippen: Glas (Einzel) oder Behältnis (Strecke) ----------
  const ray = new T.Raycaster(), ptr = new T.Vector2();
  let down = null;
  renderer.domElement.addEventListener('pointerdown', e => { down = { x: e.clientX, y: e.clientY }; });
  renderer.domElement.addEventListener('pointerup', e => {
    if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) { down = null; return; }
    down = null;
    const r = renderer.domElement.getBoundingClientRect();
    ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ptr, camera);
    if (S.modus === 'strecke') {
      const first = ray.intersectObjects(streckeHits, false)[0];
      if (!first) return;
      selectSlot(first.object.userData.slot);
      return;
    }
    const targets = interior.jarObjs.map(o => o.hit).concat(xray ? [] : model.blockers.concat(interior.concreteParts));
    const first = ray.intersectObjects(targets, false)[0];
    if (!first) return;
    const o = interior.jarObjs.find(o => o.hit === first.object);
    if (o) toggleJar(o.idx);
  });
  function selectSlot(i) {
    markSlot = i;
    panel.open = true;
    rowsEl.querySelectorAll('.slot').forEach(el => el.classList.toggle('mark', el.id === 'slot' + i));
    const row = document.getElementById('slot' + i);
    if (row) { row.scrollIntoView({ block: 'nearest', behavior: reduceMotion ? 'auto' : 'smooth' }); const sel = row.querySelector('select'); if (sel) sel.focus({ preventScroll: true }); }
  }
  renderer.domElement.addEventListener('dblclick', () => { if (S.modus === 'strecke') resetStreckeView(); else resetEinzelView(); });

  // ===================================================================================
  // Aufbauplan (2D, zum Drucken)
  // ===================================================================================
  const planEl = document.getElementById('plan');
  const KURZ = { Holzkiste: 'HK', Werkzeugkoffer: 'WK', Aktenkoffer: 'AK', Rucksack: 'RS', Handtasche: 'HT' };
  function planSvg(st) {
    const n = st.slots.length, x0 = 110, x1 = 950, dx = (x1 - x0) / (n - 1), base = 150;
    let s = '<svg viewBox="0 0 1000 230" role="img" aria-label="Skizze der Behältnisstrecke" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, system-ui, Arial, sans-serif">';
    s += '<line x1="' + (x0 - 40) + '" y1="' + (base + 28) + '" x2="' + (x1 + 20) + '" y2="' + (base + 28) + '" stroke="#55636E" stroke-width="1.5"/>';
    // Ansatz
    s += '<line x1="40" y1="' + (base + 28) + '" x2="40" y2="' + (base - 30) + '" stroke="#1E2A33" stroke-width="2"/><polygon points="40,' + (base - 30) + ' 66,' + (base - 22) + ' 40,' + (base - 14) + '" fill="#E8B500" stroke="#1E2A33"/>';
    s += '<text x="40" y="' + (base + 48) + '" font-size="14" text-anchor="middle" fill="#1E2A33">Ansatz</text>';
    // Maß 1,50 m
    s += '<line x1="' + x0 + '" y1="40" x2="' + (x0 + dx) + '" y2="40" stroke="#1E2A33" stroke-width="1.2" marker-start="url(#pf)" marker-end="url(#pf)"/>';
    s += '<defs><marker id="pf" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#1E2A33"/></marker></defs>';
    s += '<text x="' + (x0 + dx / 2) + '" y="32" font-size="14" text-anchor="middle" fill="#1E2A33">1,50 m</text>';
    st.slots.forEach((sl, i) => {
      const x = x0 + i * dx, col = FARBE[sl.rolle];
      s += '<line x1="' + x + '" y1="' + (base + 22) + '" x2="' + x + '" y2="' + (base + 34) + '" stroke="#55636E"/>';
      if (sl.eigen) s += '<circle cx="' + x + '" cy="' + base + '" r="34" fill="none" stroke="' + FARBE.eigen + '" stroke-width="4" stroke-dasharray="6 4"/>';
      const key = slotKey(i), t = M.typeOf(key);
      if (key === 'lk1' || key === 'lk2-rund') s += '<circle cx="' + x + '" cy="' + base + '" r="24" fill="#fff" stroke="#1E2A33" stroke-width="2"/>';
      else if (key === 'lk2-eckig') s += '<rect x="' + (x - 22) + '" y="' + (base - 22) + '" width="44" height="44" rx="4" fill="#fff" stroke="#1E2A33" stroke-width="2"/>';
      else {
        const w = Math.min(54, dx - 14);
        s += '<rect x="' + (x - w / 2) + '" y="' + (base - 18) + '" width="' + w + '" height="36" rx="5" fill="#fff" stroke="#1E2A33" stroke-width="2"/>';
        s += '<text x="' + x + '" y="' + (base + 6) + '" font-size="15" font-weight="700" text-anchor="middle" fill="#1E2A33">' + KURZ[t.typ] + '</text>';
      }
      if (sl.rolle !== 'leer') {
        const letter = { ziel: 'S', verleitung: 'V', material: 'M' }[sl.rolle];
        s += '<circle cx="' + x + '" cy="' + (base - 62) + '" r="15" fill="' + col + '"/><text x="' + x + '" y="' + (base - 57) + '" font-size="15" font-weight="700" text-anchor="middle" fill="#fff">' + letter + '</text>';
        if (sl.kammer) s += '<text x="' + x + '" y="' + (base - 84) + '" font-size="12" text-anchor="middle" fill="' + col + '">K ' + sl.kammer + '</text>';
      }
      if (sl.eigen) s += '<text x="' + (x + 30) + '" y="' + (base - 30) + '" font-size="13" font-weight="700" text-anchor="middle" fill="' + FARBE.eigen + '">E</text>';
      s += '<text x="' + x + '" y="' + (base + 56) + '" font-size="18" font-weight="800" text-anchor="middle" fill="#1E2A33">' + (i + 1) + '</text>';
    });
    return s + '</svg>';
  }
  function renderPlan() {
    const st = strecke(), lk = S.lk;
    const form = lk === 2 ? ' · Eimer ' + S.form : '';
    const rows = st.slots.map((sl, i) => '<tr><td>' + (i + 1) + '</td><td>' + meter(i) + '</td><td>' + esc(slotName(i)) + '</td>' +
      '<td>' + (sl.rolle === 'leer' ? '–' : '<span class="dot" style="background:' + FARBE[sl.rolle] + '"></span>' + esc(ROLLEN[sl.rolle]) + (sl.rolle === 'verleitung' && sl.gegenstand ? ': ' + esc(sl.gegenstand) + ' (auf dem Behältnis)' : '')) + '</td>' +
      '<td>' + (sl.kammer ? sl.kammer : '') + '</td><td>' + (sl.eigen ? 'ja' : '') + '</td><td class="frei"></td></tr>').join('');
    const checks = pruefen(lk, st);
    planEl.querySelector('.plan-blatt').innerHTML =
      '<header><h2>Aufbauplan Behältnisstrecke LK ' + lk + '</h2>' +
      '<p>Nach der VDH-Prüfungsordnung Spürhundsport ab 01.01.2027 (5.7, 12.3)' + esc(form) + ' · ' + N[lk] + ' Behältnisse, 1,50 m von Mitte zu Mitte, Gesamtlänge ' + meter(N[lk] - 1) + '</p>' +
      '<p class="plan-felder"><span>Datum: ______________</span><span>SHS-R: ______________________</span><span>Start-Nr.: ________</span></p></header>' +
      planSvg(st) +
      '<p class="legende"><span><b style="background:' + FARBE.ziel + '">S</b> Suchgegenstand</span>' +
      (lk >= 2 ? '<span><b style="background:' + FARBE.verleitung + '">V</b> Verleitung (auf dem Behältnis)</span>' : '') +
      (lk === 3 ? '<span><b style="background:' + FARBE.material + '">M</b> materialähnlicher Gegenstand</span>' : '') +
      (lk >= 2 ? '<span><i style="border-color:' + FARBE.eigen + '"></i> E = Eigengeruchsverleitung</span>' : '') + '<span>K = Kammer</span>' +
      (lk === 3 ? '<span>HK Holzkiste · WK Werkzeugkoffer · AK Aktenkoffer · RS Rucksack · HT Handtasche</span>' : '') + '</p>' +
      '<table><thead><tr><th>Nr.</th><th>Lage</th><th>Behältnis</th><th>Belegung</th><th>Kammer</th><th>Eigengeruch</th><th>Bemerkung</th></tr></thead><tbody>' + rows + '</tbody></table>' +
      '<ul class="check">' + checks.map(c => '<li class="' + (c.ok ? 'ok' : 'warn') + '">' + (c.ok ? '✓ ' : '⚠ ') + esc(c.text) + '</li>').join('') + '</ul>' +
      '<p class="plan-fuss">Erstellt mit der Behältnis-Seite des SHS-Prüfungsprogramms. Es wird nichts gespeichert. Den Ansatzpunkt und das Behältnis für die Eigengeruchsverleitung bestimmt der SHS-R.</p>';
  }
  const renderPlanIfOpen = () => { if (!planEl.hidden && S.modus === 'strecke') renderPlan(); };
  const planBtn = document.getElementById('planBtn');
  // Solange der Plan offen ist, ist die Seite dahinter nicht erreichbar (inert)
  const appEl = document.querySelector('.app');
  function openPlan() { renderPlan(); planEl.hidden = false; appEl.inert = true; document.body.classList.add('plan-offen'); planEl.querySelector('#planDruck').focus(); }
  function closePlan() { planEl.hidden = true; appEl.inert = false; document.body.classList.remove('plan-offen'); planBtn.focus(); }
  planBtn.addEventListener('click', openPlan);
  document.getElementById('planZurueck').addEventListener('click', closePlan);
  document.getElementById('planDruck').addEventListener('click', () => window.print());
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !planEl.hidden) closePlan(); });

  // ===================================================================================
  // Start und Schleife
  // ===================================================================================
  // Ist das Panel rechts offen (breiter Bildschirm), rückt die Bildmitte in die freie Fläche links davon
  function resize() {
    const w = stage.clientWidth, h = stage.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(h, 1);
    const side = panel.open && w >= 700 ? Math.min(panel.offsetWidth + 24, w * 0.5) : 0;
    freeW = w - side;
    if (side) camera.setViewOffset(w, h, side / 2, 0, w, h); else camera.clearViewOffset();
    camera.updateProjectionMatrix();
    sizeSprites();
  }
  new ResizeObserver(resize).observe(stage);
  panel.addEventListener('toggle', resize);
  // Direktlink, z. B. #strecke-lk3 (Strecke LK 3) oder #lk2 (Behältnis LK 2)
  const hash = location.hash.toLowerCase();
  if (hash.includes('strecke')) S.modus = 'strecke';
  const hlk = /lk([123])/.exec(hash); if (hlk) S.lk = +hlk[1];
  resize();
  refresh(true);

  (function loop() {
    requestAnimationFrame(loop);
    if (S.modus === 'einzel' && model) {
      if (Math.abs(openTarget - openNow) > 0.001) { openNow += (openTarget - openNow) * 0.12; M.setLid(model, openNow); }
      if (interior) interior.jarObjs.forEach(o => {
        const target = o.target(), c = o.cfg;
        if (Math.abs(target - c.lift) > 0.001) c.lift += (target - c.lift) * 0.1; else c.lift = target;
        o.apply(c.lift);
      });
    }
    controls.update();
    renderer.render(scene, camera);
  })();
})();
