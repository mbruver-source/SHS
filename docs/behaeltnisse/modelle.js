/*
 * SHS-Behältnisse nach der VDH PO-SHS ab 01.01.2027 (5.7, 12.3): 3D-Modelle für three.js r128.
 * Maßstab: 1 Einheit = 10 cm, also 1 Einheit³ = 1 Liter.
 * Die Vorgaben der PO stehen in app.js (PO_BEHAELTNIS, PO_STRECKE); Maße, Glasbefestigung und Abdichtung sind Bauvorschläge.
 * Klassisches Skript (kein ES-Modul), damit die Seite auch über file:// ohne Server läuft.
 */
(function () {
  'use strict';
  const T = window.THREE;
  if (!T) return;

  const deg = d => d * Math.PI / 180;
  const std = (color, rough, metal) => new T.MeshStandardMaterial({ color, roughness: rough, metalness: metal || 0 });
  const cast = m => { m.castShadow = true; m.receiveShadow = true; return m; };
  const keep = m => { m.userData.keep = true; return m; };

  // ---------- Texturen (einmal erzeugt, von allen Modellen geteilt) ----------
  function canvasTex(w, h, draw, srgb) {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    draw(c.getContext('2d'), w, h);
    const t = new T.CanvasTexture(c);
    if (srgb !== false) t.encoding = T.sRGBEncoding;
    return t;
  }
  const woodTex = canvasTex(512, 128, (c, w, h) => {
    c.fillStyle = '#CFA06A'; c.fillRect(0, 0, w, h);
    for (let i = 0; i < 70; i++) {
      const y = Math.random() * h, amp = 0.5 + Math.random() * 1.2, ph = Math.random() * 6;
      c.strokeStyle = 'rgba(' + (110 + Math.random() * 40 | 0) + ',70,35,' + (0.12 + Math.random() * 0.25).toFixed(2) + ')';
      c.lineWidth = 0.5 + Math.random() * 1.5; c.beginPath();
      for (let x = 0; x <= w; x += 8) c.lineTo(x, y + Math.sin(x / 90 + ph) * amp);
      c.stroke();
    }
  });
  // Stoff: helles Gewebe, die Farbe kommt aus dem Material
  const fabricTex = canvasTex(128, 128, (c, w, h) => {
    c.fillStyle = '#F2F2F2'; c.fillRect(0, 0, w, h);
    c.strokeStyle = 'rgba(0,0,0,0.10)'; c.lineWidth = 1;
    for (let i = 0; i < w; i += 4) { c.beginPath(); c.moveTo(i, 0); c.lineTo(i, h); c.stroke(); c.beginPath(); c.moveTo(0, i + 2); c.lineTo(w, i + 2); c.stroke(); }
  });
  fabricTex.wrapS = fabricTex.wrapT = T.RepeatWrapping; fabricTex.repeat.set(3, 3);
  // Leder: leichte Narbung
  const leatherTex = canvasTex(256, 256, (c, w, h) => {
    c.fillStyle = '#EDEDED'; c.fillRect(0, 0, w, h);
    for (let i = 0; i < 1600; i++) {
      c.fillStyle = 'rgba(0,0,0,' + (0.03 + Math.random() * 0.06).toFixed(3) + ')';
      c.beginPath(); c.arc(Math.random() * w, Math.random() * h, 0.6 + Math.random() * 1.8, 0, Math.PI * 2); c.fill();
    }
  });
  const noiseTex = canvasTex(256, 256, (c, w, h) => {
    const img = c.createImageData(w, h);
    for (let i = 0; i < img.data.length; i += 4) {
      const v = 150 + Math.random() * 60 - (Math.random() < 0.04 ? 70 : 0);
      img.data[i] = v; img.data[i + 1] = v + 2; img.data[i + 2] = v + 4; img.data[i + 3] = 255;
    }
    c.putImageData(img, 0, 0);
  }, false);
  noiseTex.wrapS = noiseTex.wrapT = T.RepeatWrapping; noiseTex.repeat.set(2, 2);

  function labelTexture(n) {
    const t = canvasTex(128, 128, (x) => {
      x.fillStyle = '#1E2A33'; x.font = '800 112px "Segoe UI Variable Display", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif';
      x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(String(n), 64, 70);
    });
    t.shsTemp = true; // Texture.userData gibt es in r128 noch nicht
    return t;
  }

  // Geteilte Materialien des Innenlebens (Innenansicht schaltet ihre Transparenz)
  const MATS = {
    concrete: keep(new T.MeshStandardMaterial({ color: 0xB4B8BA, map: noiseTex, roughness: 0.97 })),
    sand: keep(new T.MeshStandardMaterial({ color: 0xD8C08A, map: noiseTex, roughness: 1 })),
    cavityWall: keep(new T.MeshStandardMaterial({ color: 0x9A9EA1, map: noiseTex, roughness: 1, side: T.BackSide })),
    pocket: keep(new T.MeshStandardMaterial({ color: 0x8E9295, map: noiseTex, roughness: 1 })),
    daylight: keep(new T.MeshBasicMaterial({ color: 0xF4F6F7 })),
    glass: keep(new T.MeshStandardMaterial({ color: 0xCFE6EA, roughness: 0.08, metalness: 0.1, transparent: true, opacity: 0.4 })),
    wood: keep(std(0xC49A64, 0.85)),
    hole: keep(new T.MeshBasicMaterial({ color: 0x1B1F22 })),
    invisible: keep(new T.MeshBasicMaterial({ visible: false }))
  };

  // Abdichtung: dichtet die Verbindung Glas/Wand ab und soll möglichst keinen Geruch aufnehmen (Bauvorschlag)
  const SEALANTS = {
    'MS-Polymer (Hybrid)': { color: 0xDCDFE1, opacity: 1, rough: 0.5, note: 'Geruchsneutral, dauerelastisch, haftet auf Glas, Holz und vielen Kunststoffen.' },
    '2K-Epoxidharz': { color: 0xD9A441, opacity: 0.85, rough: 0.2, note: 'Nimmt kaum Geruch an, sehr dicht, aber hart und nicht elastisch.' },
    'Silikon, neutralvernetzend': { color: 0xEEF4F6, opacity: 0.75, rough: 0.35, note: 'Glatt und dicht, geruchsarm ausgehärtet. Haftet schlecht auf PE/PP.' },
    'Acryl': { color: 0xF7F7F4, opacity: 1, rough: 0.8, note: 'Wasserbasiert und günstig, aber leicht porös und wenig elastisch.' },
    'Montagekleber': { color: 0xD6CBB0, opacity: 1, rough: 0.7, note: 'Hält fest. Lösemittelfreie Sorte wählen, sonst Eigengeruch.' }
  };
  const sealMat = name => {
    const s = SEALANTS[name];
    return new T.MeshStandardMaterial({ color: s.color, roughness: s.rough, transparent: s.opacity < 1, opacity: s.opacity });
  };

  function disposeObject(obj) {
    obj.traverse(o => {
      if (o.geometry && !o.isSprite) o.geometry.dispose(); // Sprites teilen sich eine Geometrie
      const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : [];
      ms.forEach(m => {
        if (m.userData.keep) return;
        if (m.map && m.map.shsTemp) m.map.dispose();
        m.dispose();
      });
    });
  }

  // Bügelhenkel aus Draht mit Griff, über die Breite 2*half gespannt, in der Höhe y
  function makeBail(half, y, plastic) {
    const g = new T.Group();
    [-1, 1].forEach(s => {
      const ear = cast(new T.Mesh(new T.BoxGeometry(0.06, 0.16, 0.14), plastic));
      ear.position.set(s * (half - 0.04), y, 0); g.add(ear);
    });
    const handle = new T.Group(); handle.position.set(0, y, 0);
    const hr = half + 0.02, tilt = deg(100), hp = [];
    for (let i = 0; i <= 40; i++) {
      const t = Math.PI * i / 40;
      hp.push(new T.Vector3(hr * Math.cos(t), hr * Math.sin(t) * Math.cos(tilt), hr * Math.sin(t) * Math.sin(tilt)));
    }
    handle.add(cast(new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(hp), 80, 0.016, 8, false), std(0x8C9399, 0.35, 0.9))));
    const grip = cast(new T.Mesh(new T.CylinderGeometry(0.045, 0.045, 0.5, 20), plastic));
    grip.rotation.z = Math.PI / 2; grip.position.set(0, hr * Math.cos(tilt), hr * Math.sin(tilt));
    handle.add(grip); g.add(handle);
    return g;
  }

  // ===================================================================================
  // Runder Mehrkammereimer (LK 1, LK 2 rund): 5-Liter-Kunststoffeimer mit Deckel und Henkel
  // ===================================================================================
  const RB = { H: 1.9, R0: 0.95, R1: 1.10, WALL: 0.025, FLOOR: 0.07, BASE: 0.04, LEVEL: 1.30, JAR_R: 0.28, JAR_D: 0.62, HOLE_R: 0.04, LIFT_TO: 2.3 };
  const rOut = y => RB.R0 + (RB.R1 - RB.R0) * y / RB.H;
  const rIn = y => rOut(y) - RB.WALL;

  function makeRoundBucket(opt) {
    opt = opt || {};
    const { H, R0, FLOOR, BASE } = RB;
    const plastic = std(opt.color || 0xF5F6F3, 0.42); plastic.side = T.DoubleSide;
    const g = new T.Group();
    const prof = [
      new T.Vector2(0, BASE), new T.Vector2(0.86, BASE), new T.Vector2(0.885, 0), new T.Vector2(R0 - 0.02, 0), new T.Vector2(R0, 0.02),
      new T.Vector2(rOut(1.76), 1.76), new T.Vector2(1.16, 1.78), new T.Vector2(1.17, 1.84),
      new T.Vector2(1.14, H), new T.Vector2(rIn(H), H), new T.Vector2(rIn(FLOOR), FLOOR), new T.Vector2(0, FLOOR)
    ];
    const bucket = cast(new T.Mesh(new T.LatheGeometry(prof, opt.light ? 48 : 96), plastic));
    g.add(bucket);
    const blockers = [bucket];
    [1.62, 1.70].forEach(y => {
      const rib = cast(new T.Mesh(new T.TorusGeometry(rOut(y) + 0.004, 0.012, 8, 64), plastic));
      rib.rotation.x = Math.PI / 2; rib.position.y = y; g.add(rib);
    });
    g.add(makeBail(rOut(1.58) + 0.04, 1.58, plastic));

    const LID_R = 1.19;
    const lid = new T.Group(); lid.position.set(0, H, -LID_R);
    const lidTop = cast(new T.Mesh(new T.CylinderGeometry(LID_R, LID_R, 0.05, 96), plastic));
    lidTop.position.set(0, 0.035, LID_R); lid.add(lidTop);
    const skirt = cast(new T.Mesh(new T.CylinderGeometry(LID_R, LID_R + 0.01, 0.15, 96, 1, true), plastic));
    skirt.position.set(0, -0.05, LID_R); lid.add(skirt);
    const lidRing = cast(new T.Mesh(new T.TorusGeometry(0.92, 0.02, 8, 96), plastic));
    lidRing.rotation.x = Math.PI / 2; lidRing.position.set(0, 0.062, LID_R); lid.add(lidRing);
    const tab = cast(new T.Mesh(new T.BoxGeometry(0.22, 0.12, 0.05), plastic));
    tab.position.set(0, -0.06, 2 * LID_R + 0.02); lid.add(tab);
    g.add(lid);
    blockers.push(lidTop, skirt);
    return {
      kind: 'rund', group: g, lid, lidMax: 1.85, blockers, shellMats: [plastic],
      top: H + 0.07, width: 2 * LID_R, depth: 2 * LID_R, liters: 5, wallNames: null
    };
  }

  // Innenleben des runden Eimers: Gläser stehend im Beton, Kanal zur 8-mm-Öffnung (BLV-Bauweise)
  function buildRoundInterior(model, list, level) {
    const { LEVEL, JAR_R, JAR_D, HOLE_R, FLOOR, BASE, H, R0, R1 } = RB;
    const g = new T.Group();
    const jarObjs = [], concreteParts = [];
    const CR = JAR_R + 0.006, L = level;
    const side = cast(new T.Mesh(new T.CylinderGeometry(rIn(L), rIn(FLOOR), L - FLOOR, 96, 1, true), MATS.concrete));
    side.position.y = FLOOR + (L - FLOOR) / 2; g.add(side);
    const shape = new T.Shape(); shape.absarc(0, 0, rIn(L), 0, Math.PI * 2, false);
    list.forEach(j => {
      if (LEVEL - j.h >= L) return;
      const a = deg(j.a), hole = new T.Path();
      hole.absarc(Math.sin(a) * JAR_D, -Math.cos(a) * JAR_D, CR, 0, Math.PI * 2, true);
      shape.holes.push(hole);
    });
    const top = cast(new T.Mesh(new T.ShapeGeometry(shape, 48), MATS.concrete));
    top.rotation.x = -Math.PI / 2; top.position.y = L; g.add(top);
    concreteParts.push(side, top);

    // 3 Schrauben durch den Eimerboden, damit sich der Beton nicht dreht
    const bolt = std(0x9AA1A7, 0.3, 0.9), boltDark = std(0x5E656B, 0.4, 0.85);
    const shaft = Math.min(0.35, L - FLOOR - 0.03);
    [0, 120, 240].forEach(d => {
      const a = deg(d), x = Math.sin(a) * 0.32, z = Math.cos(a) * 0.32;
      const head = cast(new T.Mesh(new T.CylinderGeometry(0.04, 0.04, 0.012, 24), bolt));
      head.position.set(x, BASE - 0.012, z); g.add(head);
      const washer = cast(new T.Mesh(new T.CylinderGeometry(0.07, 0.07, 0.006, 32), bolt));
      washer.position.set(x, BASE - 0.003, z); g.add(washer);
      [0, Math.PI / 2].forEach(r => {
        const slot = new T.Mesh(new T.BoxGeometry(0.06, 0.006, 0.008), MATS.hole);
        slot.position.set(x, BASE - 0.0185, z); slot.rotation.y = r; g.add(slot);
      });
      const rod = new T.Mesh(new T.CylinderGeometry(0.02, 0.02, shaft + (FLOOR - BASE), 12), boltDark);
      rod.position.set(x, BASE + (shaft + FLOOR - BASE) / 2, z); g.add(rod);
      const iw = new T.Mesh(new T.CylinderGeometry(0.06, 0.06, 0.006, 24), boltDark);
      iw.position.set(x, FLOOR + shaft - 0.02, z); g.add(iw);
      const nut = new T.Mesh(new T.CylinderGeometry(0.035, 0.035, 0.03, 6), boltDark);
      nut.position.set(x, FLOOR + shaft - 0.002, z); g.add(nut);
    });

    list.forEach((j, idx) => {
      const a = deg(j.a), bottom = LEVEL - j.h;
      const dir = new T.Vector3(Math.sin(a), 0, Math.cos(a));

      // Kammernummer außen
      const lm = new T.MeshBasicMaterial({ map: labelTexture(idx + 1), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 });
      const lY0 = j.y + 0.07, lY1 = j.y + 0.21, lW = 0.14 / rOut(j.y);
      const label = new T.Mesh(new T.CylinderGeometry(rOut(lY1) + 0.004, rOut(lY0) + 0.004, lY1 - lY0, 8, 1, true, a - lW / 2, lW), lm);
      label.position.y = (lY0 + lY1) / 2; label.renderOrder = 5; g.add(label);

      // Öffnung außen (8 mm)
      const n = new T.Vector3(Math.sin(a), -(R1 - R0) / H, Math.cos(a)).normalize();
      const p = dir.clone().multiplyScalar(rOut(j.y) + 0.002).setY(j.y);
      const hole = new T.Mesh(new T.CircleGeometry(HOLE_R, 24), MATS.hole);
      hole.position.copy(p); hole.lookAt(p.clone().add(n)); g.add(hole);
      const rim = new T.Mesh(new T.RingGeometry(HOLE_R, HOLE_R + 0.012, 24), std(0xDADCD8, 0.5));
      rim.position.copy(p).addScaledVector(n, 0.001); rim.lookAt(p.clone().add(n)); g.add(rim);

      // Holzklötzchen unter dem Glas
      const bh = bottom - FLOOR;
      if (bh > 0.02) {
        const block = cast(new T.Mesh(new T.BoxGeometry(0.4, bh, 0.4), MATS.wood));
        block.position.set(dir.x * JAR_D, FLOOR + bh / 2, dir.z * JAR_D); block.rotation.y = a; g.add(block);
      }

      // Vertiefung im Beton mit Tasche zur Austrittsöffnung (sichtbar, wenn das Glas entnommen ist)
      const slot = new T.Group();
      slot.position.set(dir.x * JAR_D, 0, dir.z * JAR_D); slot.rotation.y = a;
      const gapW = rIn(j.y) - JAR_D - JAR_R, PH = 0.1, pa = Math.asin(PH / CR);
      const wallPart = (y0, y1, ts, tl) => {
        if (y1 - y0 < 0.002) return;
        const m = cast(new T.Mesh(new T.CylinderGeometry(CR, CR, y1 - y0, 48, 1, true, ts, tl), MATS.cavityWall));
        m.position.y = (y0 + y1) / 2; slot.add(m); concreteParts.push(m);
      };
      const inConcrete = L > bottom;
      if (inConcrete) {
        wallPart(bottom, Math.min(j.y - PH, L), 0, Math.PI * 2);
        wallPart(j.y + PH, L, 0, Math.PI * 2);
        wallPart(j.y - PH, Math.min(j.y + PH, L), pa, Math.PI * 2 - 2 * pa);
      }
      const z0 = CR * Math.cos(pa), z1 = JAR_R + gapW + 0.012, dz = z1 - z0, zc = (z0 + z1) / 2;
      const pl = (w, h, x, y, z, rx, ry) => {
        const m = cast(new T.Mesh(new T.PlaneGeometry(w, h), MATS.pocket));
        m.position.set(x, y, z); m.rotation.set(rx, ry, 0); slot.add(m); concreteParts.push(m);
      };
      if (inConcrete && j.y - PH < L) {
        const pTop = Math.min(j.y + PH, L), pH = pTop - (j.y - PH), pY = (pTop + j.y - PH) / 2;
        if (j.y + PH < L) pl(2 * PH, dz, 0, j.y + PH, zc, Math.PI / 2, 0);
        pl(2 * PH, dz, 0, j.y - PH, zc, -Math.PI / 2, 0);
        pl(dz, pH, PH, pY, zc, 0, -Math.PI / 2);
        pl(dz, pH, -PH, pY, zc, 0, Math.PI / 2);
      }
      const light = new T.Mesh(new T.CircleGeometry(HOLE_R, 24), MATS.daylight);
      light.position.set(0, j.y, JAR_R + gapW - 0.004); light.rotation.y = Math.PI; slot.add(light);
      const floorDisc = new T.Mesh(new T.CircleGeometry(CR, 40), bh > 0.02 ? MATS.wood : MATS.pocket);
      floorDisc.rotation.x = -Math.PI / 2; floorDisc.position.y = bottom + 0.002; floorDisc.receiveShadow = true;
      floorDisc.visible = inConcrete;
      slot.add(floorDisc); concreteParts.push(floorDisc);
      g.add(slot);

      // Glas mit Abdichtung (wird gemeinsam entnommen)
      const jar = new T.Group();
      jar.position.set(dir.x * JAR_D, bottom, dir.z * JAR_D);
      jar.rotation.y = a;
      const bodyH = j.h - 0.1;
      const body = new T.Mesh(new T.CylinderGeometry(JAR_R, JAR_R, bodyH, 40), MATS.glass);
      body.position.y = bodyH / 2; jar.add(body);
      const neck = new T.Mesh(new T.CylinderGeometry(JAR_R - 0.04, JAR_R, 0.1, 40), MATS.glass);
      neck.position.y = bodyH + 0.05; jar.add(neck);
      [0.02, 0.05].forEach(dy => {
        const th = new T.Mesh(new T.TorusGeometry(JAR_R - 0.035, 0.008, 6, 40), MATS.glass);
        th.rotation.x = Math.PI / 2; th.position.y = j.h - dy; jar.add(th);
      });
      const base = new T.Mesh(new T.CylinderGeometry(JAR_R - 0.01, JAR_R - 0.03, 0.03, 40), MATS.glass);
      base.position.y = 0.015; jar.add(base);
      const cap = cast(new T.Mesh(new T.CylinderGeometry(JAR_R - 0.03, JAR_R - 0.03, 0.07, 40), std(j.lid, 0.35, 0.6)));
      cap.position.y = j.h + 0.035; jar.add(cap);
      const hit = new T.Mesh(new T.CylinderGeometry(JAR_R + 0.02, JAR_R + 0.02, j.h + 0.08, 16), MATS.invisible);
      hit.position.y = (j.h + 0.08) / 2; jar.add(hit);

      const ly = j.y - bottom, gap = rIn(j.y) - JAR_D - JAR_R;
      const fixMat = sealMat(j.seal);
      const plug = cast(new T.Mesh(new T.CylinderGeometry(0.1, 0.11, gap, 32), fixMat));
      plug.rotation.x = Math.PI / 2; plug.position.set(0, ly, JAR_R + gap / 2); jar.add(plug);
      const edge = new T.Mesh(new T.TorusGeometry(0.105, 0.014, 8, 32), fixMat);
      edge.position.set(0, ly, JAR_R + gap - 0.006); jar.add(edge);
      const channel = new T.Mesh(new T.CylinderGeometry(HOLE_R, HOLE_R, gap + 0.03, 16), MATS.hole);
      channel.rotation.x = Math.PI / 2; channel.position.set(0, ly, JAR_R + gap / 2); jar.add(channel);

      g.add(jar);
      const liftTo = RB.LIFT_TO - (LEVEL - j.h);
      const o = { jar, hit, cfg: j, idx, target: () => j.removed ? liftTo : 0,
        apply: l => { jar.position.y = bottom + l; light.visible = l > 0.2; } };
      o.apply(j.lift || 0);
      jarObjs.push(o);
    });
    model.group.add(g);
    return { group: g, jarObjs, concreteParts, cleanup: () => { model.group.remove(g); disposeObject(g); } };
  }

  // Betonmenge im runden Eimer (Liter, kg), Rechnung wie bisher
  function roundConcrete(list, level) {
    const { LEVEL, FLOOR, JAR_R } = RB;
    const L = level, h = L - FLOOR, r1 = rIn(FLOOR), r2 = rIn(L);
    let v = Math.PI * h / 3 * (r1 * r1 + r1 * r2 + r2 * r2);
    list.forEach(j => {
      const bottom = LEVEL - j.h, bh = Math.max(0, bottom - FLOOR);
      if (L > bottom) v -= Math.PI * (JAR_R + 0.006) ** 2 * (L - bottom);
      v -= 0.16 * Math.min(bh, h);
    });
    const kg = v * 2.3;
    return { liters: v, kg, total: kg + 0.35 + 0.15 * list.length, cm: h * 10 };
  }
  function roundDefaultLevel(list) {
    const avg = list.reduce((s, j) => s + (RB.LEVEL - j.h) + j.h / 3, 0) / list.length;
    return Math.round(avg * 20) / 20;
  }

  // ===================================================================================
  // Kastenförmige Behältnisse mit Klappdeckel (eckiger Eimer, Holzkiste, Koffer, Rucksack, Handtasche)
  // p: ix/iz = halbe Innenbreite/-tiefe, ih = Innenhöhe, cw = Wand, ft = Boden, lt = Deckel
  // ===================================================================================
  const STYLES = {
    eimer_eckig(p, h) {
      const plastic = h.mat(std(p.color || 0xF5F6F3, 0.42));
      return {
        body: plastic, lid: plastic, rim: plastic, lidMax: 1.85,
        deco() {
          // umlaufender Rand oben und Deckelschürze
          const { OX, OZ, TOP } = h;
          h.box(2 * OX + 0.08, 0.1, 0.04, 0, TOP - 0.08, OZ + 0.02, plastic);
          h.box(2 * OX + 0.08, 0.1, 0.04, 0, TOP - 0.08, -OZ - 0.02, plastic);
          h.box(0.04, 0.1, 2 * OZ + 0.08, OX + 0.02, TOP - 0.08, 0, plastic);
          h.box(0.04, 0.1, 2 * OZ + 0.08, -OX - 0.02, TOP - 0.08, 0, plastic);
          h.box(2 * OX + 0.12, 0.12, 0.03, 0, -0.03, 2 * OZ + 0.06, plastic, h.lid);
          h.box(0.03, 0.12, 2 * OZ + 0.12, OX + 0.06, -0.03, OZ, plastic, h.lid);
          h.box(0.03, 0.12, 2 * OZ + 0.12, -OX - 0.06, -0.03, OZ, plastic, h.lid);
          h.box(0.22, 0.12, 0.05, 0, -0.06, 2 * OZ + 0.1, plastic, h.lid);
          h.g.add(makeBail(OX + 0.08, TOP - 0.3, plastic));
        }
      };
    },
    holz(p, h) {
      const mat = h.mat(new T.MeshStandardMaterial({ color: p.color || 0xFFFFFF, map: woodTex, roughness: 0.8 }));
      const dark = h.mat(new T.MeshStandardMaterial({ color: p.color2 || 0xB08A5C, map: woodTex, roughness: 0.85 }));
      const iron = std(0x5B6166, 0.45, 0.8);
      return {
        body: mat, lid: mat, rim: iron, lidMax: 1.85,
        deco() {
          const { OX, OZ, TOP } = h;
          [-1, 1].forEach(s => {
            const bar = cast(new T.Mesh(new T.BoxGeometry(0.05, 0.05, 0.8), iron));
            bar.position.set(s * (OX + 0.12), TOP - 0.45, 0); h.g.add(bar);
            [-0.4, 0.4].forEach(z => { const post = cast(new T.Mesh(new T.BoxGeometry(0.12, 0.05, 0.05), iron)); post.position.set(s * (OX + 0.06), TOP - 0.45, z); h.g.add(post); });
          });
          [-0.7, 0, 0.7].forEach(f => h.box(0.22, 0.06, 2 * OZ, f * OX, p.lt + 0.03, OZ, dark, h.lid));
          [-0.65, 0.65].forEach(f => { const hg = cast(new T.Mesh(new T.BoxGeometry(0.4, 0.14, 0.04), iron)); hg.position.set(f * OX, TOP, -OZ - 0.02); h.g.add(hg); });
        }
      };
    },
    werkzeugkoffer(p, h) {
      const shell = h.mat(std(p.color, 0.5));
      const dark = h.mat(std(0x2A2E31, 0.6));
      return {
        body: shell, lid: shell, rim: dark, lidMax: 1.7,
        deco() {
          const { OX, OZ, TOP } = h;
          h.box(2 * OX + 0.04, 0.12, 2 * OZ + 0.04, 0, 0.06, 0, dark);              // Fußleiste
          h.box(2 * OX + 0.03, 0.06, 2 * OZ + 0.03, 0, TOP - 0.05, 0, dark);       // Trennfuge
          // Griff auf dem Deckel
          [-0.45, 0.45].forEach(x => h.box(0.1, 0.22, 0.14, x, p.lt + 0.11, OZ, dark, h.lid));
          h.box(1.1, 0.1, 0.16, 0, p.lt + 0.27, OZ, dark, h.lid);
          // zwei Verschlüsse vorn
          [-0.6, 0.6].forEach(f => h.box(0.28, 0.34, 0.06, f * OX, TOP, OZ + 0.03, dark));
        }
      };
    },
    aktenkoffer(p, h) {
      const shell = h.mat(std(p.color, p.metal ? 0.32 : 0.55, p.metal ? 0.75 : 0.05));
      const edge = h.mat(std(0x2A2E31, 0.5, 0.2));
      const chrome = std(0xC9CED2, 0.25, 0.95);
      return {
        body: shell, lid: shell, rim: chrome, lidMax: 1.6,
        deco() {
          const { OX, OZ, TOP } = h;
          // Kantenschutz an der Trennfuge
          h.box(2 * OX + 0.05, 0.08, 0.05, 0, TOP, OZ + 0.01, edge);
          h.box(2 * OX + 0.05, 0.08, 0.05, 0, TOP, -OZ - 0.01, edge);
          h.box(0.05, 0.08, 2 * OZ + 0.05, OX + 0.01, TOP, 0, edge);
          h.box(0.05, 0.08, 2 * OZ + 0.05, -OX - 0.01, TOP, 0, edge);
          // Griff und Schlösser vorn
          [-0.35, 0.35].forEach(x => { const m = cast(new T.Mesh(new T.BoxGeometry(0.08, 0.1, 0.18), chrome)); m.position.set(x, TOP - 0.02, OZ + 0.09); h.g.add(m); });
          h.box(0.86, 0.1, 0.1, 0, TOP - 0.02, OZ + 0.22, edge);
          [-0.72, 0.72].forEach(f => { const m = cast(new T.Mesh(new T.BoxGeometry(0.24, 0.16, 0.05), chrome)); m.position.set(f * OX, TOP, OZ + 0.04); h.g.add(m); });
        }
      };
    },
    rucksack(p, h) {
      const fabric = h.mat(new T.MeshStandardMaterial({ color: p.color, map: fabricTex, roughness: 0.95 }));
      const strap = h.mat(new T.MeshStandardMaterial({ color: p.color2 || 0x2A2E31, map: fabricTex, roughness: 0.9 }));
      const metal = std(0xB8BDC1, 0.3, 0.9);
      return {
        body: fabric, lid: fabric, rim: metal, lidMax: 1.85,
        deco() {
          const { OX, OZ, TOP } = h;
          // Deckelklappe mit vorderem Überschlag und Tragschlaufe
          h.box(2 * OX + 0.06, 0.9, 0.05, 0, p.lt - 0.45, 2 * OZ + 0.03, fabric, h.lid);
          h.box(0.18, 0.5, 0.03, 0, -0.55, 2 * OZ + 0.07, strap, h.lid);
          const loop = cast(new T.Mesh(new T.TorusGeometry(0.22, 0.04, 8, 24, Math.PI), strap));
          loop.position.set(0, p.lt, OZ * 0.4); h.lid.add(loop);
          // Fronttasche
          h.box(2 * OX * 0.8, (TOP) * 0.32, 0.35, 0, p.ft + TOP * 0.16, OZ + 0.17, fabric);
          h.box(2 * OX * 0.8 + 0.02, 0.06, 0.37, 0, p.ft + TOP * 0.32, OZ + 0.17, strap);
          // Schultergurte hinten
          [-0.45, 0.45].forEach(f => {
            const x = f * OX, pts = [
              new T.Vector3(x, TOP - 0.2, -OZ), new T.Vector3(x, TOP - 0.6, -OZ - 0.35),
              new T.Vector3(x * 1.1, TOP * 0.45, -OZ - 0.45), new T.Vector3(x * 1.2, 0.5, -OZ - 0.2), new T.Vector3(x * 1.2, 0.3, -OZ)
            ];
            h.g.add(cast(new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(pts), 40, 0.09, 8, false), strap)));
          });
        }
      };
    },
    handtasche(p, h) {
      const leather = h.mat(new T.MeshStandardMaterial({ color: p.color, map: leatherTex, roughness: 0.55 }));
      const gold = std(0xC9A43A, 0.3, 0.9);
      return {
        body: leather, lid: leather, rim: gold, lidMax: 1.15,
        deco() {
          const { OX, OZ, TOP } = h;
          // Überschlag mit Verschluss
          h.box(2 * OX + 0.04, 0.8, 0.04, 0, p.lt - 0.4, 2 * OZ + 0.02, leather, h.lid);
          const clasp = cast(new T.Mesh(new T.BoxGeometry(0.3, 0.18, 0.05), gold)); clasp.position.set(0, -0.7, 2 * OZ + 0.06); h.lid.add(clasp);
          // zwei Henkel vorn und hinten
          [OZ - 0.06, -OZ + 0.06].forEach(z => {
            const pts = [];
            for (let i = 0; i <= 24; i++) { const t = Math.PI * i / 24; pts.push(new T.Vector3(-Math.cos(t) * OX * 0.55, TOP + Math.sin(t) * 1.1, z)); }
            h.g.add(cast(new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(pts), 40, 0.05, 8, false), leather)));
            [-1, 1].forEach(s => { const r = cast(new T.Mesh(new T.TorusGeometry(0.08, 0.025, 8, 16), gold)); r.position.set(s * OX * 0.55, TOP, z); h.g.add(r); });
          });
        }
      };
    }
  };

  function makeBox(p) {
    const g = new T.Group(), blockers = [], mats = [];
    const OX = p.ix + p.cw, OZ = p.iz + p.cw, TOP = p.ft + p.ih;
    const lid = new T.Group(); lid.position.set(0, TOP, -OZ);
    const h = {
      g, lid, OX, OZ, TOP,
      mat: m => { mats.push(m); return m; },
      box: (w, hh, d, x, y, z, m, parent) => {
        const b = cast(new T.Mesh(new T.BoxGeometry(w, hh, d), m));
        b.position.set(x, y, z); (parent || g).add(b); blockers.push(b); return b;
      }
    };
    const S = STYLES[p.style](p, h);
    h.box(2 * OX, p.ft, 2 * OZ, 0, p.ft / 2, 0, S.body);
    h.box(2 * OX, p.ih, p.cw, 0, p.ft + p.ih / 2, p.iz + p.cw / 2, S.body);
    h.box(2 * OX, p.ih, p.cw, 0, p.ft + p.ih / 2, -p.iz - p.cw / 2, S.body);
    h.box(p.cw, p.ih, 2 * p.iz, p.ix + p.cw / 2, p.ft + p.ih / 2, 0, S.body);
    h.box(p.cw, p.ih, 2 * p.iz, -p.ix - p.cw / 2, p.ft + p.ih / 2, 0, S.body);
    h.box(2 * OX + 0.02, p.lt, 2 * OZ + 0.02, 0, p.lt / 2, OZ, S.lid, lid);
    g.add(lid);
    S.deco();
    return {
      kind: 'kasten', group: g, lid, lidMax: S.lidMax, blockers, shellMats: mats, rimMat: S.rim, p,
      OX, OZ, TOP, top: TOP + p.lt, width: 2 * OX, depth: 2 * OZ, liters: 2 * p.ix * 2 * p.iz * p.ih
    };
  }

  // Lage einer Riechkammer im Kasten: Wände vorn/hinten/links/rechts, oder oben im Deckel
  const WALL_NAMES = { front: 'Vorderseite', back: 'Rückseite', left: 'linke Seite', right: 'rechte Seite', top: 'Oberseite' };
  const JAR_R = 0.28;
  function boxMountPose(m, j) {
    const p = m.p, yAbs = p.ft + JAR_R + 0.04 + j.y * Math.max(0, p.ih - 2 * (JAR_R + 0.04));
    const ux = j.u * Math.max(0, p.ix - 0.4), uz = j.u * Math.max(0, p.iz - 0.4);
    switch (j.wall) {
      case 'front': return { pos: [ux, yAbs, p.iz], ry: 0, t: p.cw, parent: m.group, yAbs };
      case 'back': return { pos: [ux, yAbs, -p.iz], ry: Math.PI, t: p.cw, parent: m.group, yAbs };
      case 'right': return { pos: [p.ix, yAbs, uz], ry: Math.PI / 2, t: p.cw, parent: m.group, yAbs };
      case 'left': return { pos: [-p.ix, yAbs, uz], ry: -Math.PI / 2, t: p.cw, parent: m.group, yAbs };
      default: return { pos: [ux, 0, m.OZ + (j.v || 0) * Math.max(0, p.iz - 0.4)], rx: -Math.PI / 2, t: p.lt, parent: m.lid, yAbs: p.ft + p.ih, top: true };
    }
  }

  // Innenleben der Kästen: Gläser liegend, mit dem Deckel an der Innenwand fixiert; optional beschwerter Boden
  function buildBoxInterior(m, list, ballast) {
    const p = m.p, g = new T.Group(), jarObjs = [], concreteParts = [], extra = [];
    const rimMat = m.rimMat.clone(); // eigene Kopie: das Original gehört zur Schale und bleibt beim Neuaufbau erhalten
    if (ballast && ballast.h > 0) {
      const b = cast(new T.Mesh(new T.BoxGeometry(2 * p.ix - 0.01, ballast.h, 2 * p.iz - 0.01), ballast.art === 'Sand' ? MATS.sand : MATS.concrete));
      b.position.y = p.ft + ballast.h / 2; g.add(b); concreteParts.push(b);
    }
    list.forEach((j, idx) => {
      const pose = boxMountPose(m, j), hr = j.dia / 200, t = pose.t;
      const mount = new T.Group();
      mount.position.set(pose.pos[0], pose.pos[1], pose.pos[2]);
      if (pose.rx) mount.rotation.x = pose.rx; else mount.rotation.y = pose.ry;

      // Öffnung außen, Kanal durch die Wand, Öse/Ring, Nummer
      const outer = new T.Mesh(new T.CircleGeometry(hr, 24), MATS.hole); outer.position.z = t + 0.004; mount.add(outer);
      const chan = new T.Mesh(new T.CylinderGeometry(hr, hr, t, 16), MATS.hole); chan.rotation.x = Math.PI / 2; chan.position.z = t / 2; mount.add(chan);
      const ring = new T.Mesh(new T.RingGeometry(hr, hr + 0.03, 24), rimMat); ring.position.z = t + 0.005; mount.add(ring);
      const lm = new T.MeshBasicMaterial({ map: labelTexture(idx + 1), transparent: true, depthWrite: false });
      const label = new T.Mesh(new T.PlaneGeometry(0.22, 0.22), lm); label.position.set(0, 0.2, t + 0.006); mount.add(label);

      // Abdichtung an der Wand, Glasdeckel mit Loch, Befestigung
      const fixMat = sealMat(j.seal);
      const bed = cast(new T.Mesh(new T.CylinderGeometry(0.29, 0.29, 0.026, 40), fixMat));
      bed.rotation.x = Math.PI / 2; bed.position.z = -0.013; mount.add(bed);
      const capLen = 0.07, capZ = -0.026 - capLen / 2, capFace = -0.026 - capLen;
      const cap = cast(new T.Mesh(new T.CylinderGeometry(0.25, 0.25, capLen, 40), std(j.lid, 0.35, 0.6))); cap.rotation.x = Math.PI / 2; cap.position.z = capZ; mount.add(cap);
      const edge = new T.Mesh(new T.TorusGeometry(0.262, 0.014, 8, 40), fixMat); edge.position.z = -0.03; mount.add(edge);
      const lidHole = new T.Mesh(new T.CircleGeometry(hr, 24), MATS.hole); lidHole.position.z = capFace - 0.002; lidHole.rotation.y = Math.PI; mount.add(lidHole);
      const day = new T.Mesh(new T.CircleGeometry(hr * 0.8, 24), MATS.daylight); day.position.z = capFace - 0.003; day.rotation.y = Math.PI; mount.add(day);
      [0, 2.094, 4.189].forEach(a => {
        const x = Math.cos(a) * 0.17, y = Math.sin(a) * 0.17, z = capFace - 0.004;
        if (j.mount === 'Genietet') {
          const r = cast(new T.Mesh(new T.SphereGeometry(0.028, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), std(0xD4D8DB, 0.3, 0.9)));
          r.rotation.x = -Math.PI / 2; r.position.set(x, y, z + 0.003); mount.add(r);
        } else if (j.mount === 'Geschraubt') {
          const hd = cast(new T.Mesh(new T.CylinderGeometry(0.03, 0.03, 0.012, 16), std(0x7C8288, 0.35, 0.85)));
          hd.rotation.x = Math.PI / 2; hd.position.set(x, y, z); mount.add(hd);
          const sl = new T.Mesh(new T.BoxGeometry(0.045, 0.008, 0.004), MATS.hole); sl.rotation.z = a; sl.position.set(x, y, z - 0.007); mount.add(sl);
        }
      });

      // Glas liegend, mit dem Hals im Deckel verschraubt
      const jar = new T.Group();
      const cyl = (rt, rb, len, zc, mat) => { const c = new T.Mesh(new T.CylinderGeometry(rt, rb, len, 40), mat); c.rotation.x = Math.PI / 2; c.position.z = zc; jar.add(c); return c; };
      cyl(0.235, 0.235, 0.1, -0.09, MATS.glass);
      cyl(0.235, JAR_R, 0.08, -0.18, MATS.glass);
      cyl(JAR_R, JAR_R, j.len, -0.22 - j.len / 2, MATS.glass);
      cyl(JAR_R - 0.03, JAR_R - 0.01, 0.03, -0.22 - j.len + 0.015, MATS.glass);
      const hit = cyl(0.3, 0.3, j.len + 0.25, -0.12 - j.len / 2, MATS.invisible);
      mount.add(jar);
      if (pose.top) { pose.parent.add(mount); extra.push(mount); } else g.add(mount);
      const rise = m.TOP + 1.0 - pose.yAbs;
      const o = { jar, hit, cfg: j, idx, target: () => j.removed ? 1 : 0,
        apply: l => {
          const p1 = Math.min(l * 2, 1), p2 = Math.max(l * 2 - 1, 0);
          if (pose.top) { jar.position.set(0, 0, -0.5 * l); jar.visible = l < 0.97; }
          else jar.position.set(0, p2 * rise, -0.45 * p1);
          day.visible = l > 0.15;
        } };
      o.apply(j.lift || 0);
      jarObjs.push(o);
    });
    m.group.add(g);
    return {
      group: g, jarObjs, concreteParts,
      cleanup: () => { m.group.remove(g); disposeObject(g); extra.forEach(e => { e.parent.remove(e); disposeObject(e); }); }
    };
  }

  // ===================================================================================
  // Behältnistypen und Standard-Bestückung (Bauvorschlag)
  // ===================================================================================
  const LIDS = [0xC9A43A, 0xE9E9E6, 0x3B6EA5, 0xB33A3A, 0x4E7A4A];
  const SEALS = Object.keys(SEALANTS);
  const MOUNT_ART = ['Geschraubt', 'Genietet', 'Geschraubt', 'Geklebt', 'Genietet'];
  const fill = (arr, dias) => arr.map((j, i) => Object.assign({ len: 0.6, dia: dias ? dias[i % dias.length] : 8, lid: LIDS[i % 5], seal: SEALS[i % 5], mount: MOUNT_ART[i % 5] }, j));

  // Kammeranordnung je Bauform: u = Lage längs der Wand (-1…1), y = Höhe (0…1), v = Tiefe auf der Oberseite
  const LAYOUTS = {
    eimer_eckig: [{ wall: 'front', u: -0.4, y: 0.30 }, { wall: 'right', u: 0.4, y: 0.52 }, { wall: 'back', u: 0.1, y: 0.74 }, { wall: 'left', u: -0.3, y: 0.95 }],
    holz: [{ wall: 'front', u: -0.8, y: 0.05 }, { wall: 'front', u: 0.7, y: 0.75 }, { wall: 'right', u: -0.2, y: 0.40 }, { wall: 'back', u: -0.2, y: 0.95 }, { wall: 'top', u: -0.5, v: 0.3, len: 0.5 }],
    werkzeugkoffer: [{ wall: 'front', u: -0.6, y: 0.10 }, { wall: 'front', u: 0.55, y: 0.80 }, { wall: 'left', u: 0, y: 0.50 }, { wall: 'back', u: 0.3, y: 0.30 }, { wall: 'top', u: 0.7, v: -0.2, len: 0.45 }],
    aktenkoffer: [{ wall: 'front', u: -0.55, y: 0.2 }, { wall: 'front', u: 0.3, y: 0.9 }, { wall: 'right', u: 0, y: 0.55 }, { wall: 'left', u: 0.3, y: 0.0 }, { wall: 'top', u: -0.2, v: 0.1, len: 0.35 }],
    rucksack: [{ wall: 'front', u: -0.5, y: 0.55 }, { wall: 'front', u: 0.5, y: 0.80 }, { wall: 'left', u: 0, y: 0.25 }, { wall: 'right', u: 0, y: 0.65 }, { wall: 'top', u: 0.3, v: -0.3, len: 0.5 }],
    handtasche: [{ wall: 'front', u: -0.5, y: 0.15 }, { wall: 'front', u: 0.5, y: 0.45 }, { wall: 'back', u: 0, y: 0.70 }, { wall: 'right', u: 0, y: 0.35 }, { wall: 'top', u: 0.2, v: 0, len: 0.5 }]
  };
  const DIAS_LK3 = [8, 6, 7, 8, 6];

  // Runde Eimer: a = Winkel, h = Glashöhe, y = Lochhöhe (wie bisher nach BLV-Bauweise)
  const ROUND_LAYOUTS = {
    1: [{ a: 60, h: 1.00, y: 0.45 }, { a: 180, h: 0.90, y: 0.80 }, { a: 300, h: 1.05, y: 1.10 }],
    2: [{ a: 45, h: 1.00, y: 0.40 }, { a: 135, h: 0.95, y: 0.70 }, { a: 225, h: 1.05, y: 0.95 }, { a: 315, h: 0.90, y: 1.15 }]
  };

  const BOX_TYPES = {
    eimer_eckig: { style: 'eimer_eckig', name: 'Eckiger Kunststoffeimer', ix: 1.0, iz: 1.0, ih: 2.2, cw: 0.03, ft: 0.05, lt: 0.06 }
  };
  // LK 3: fünf Bauformen aus der PO in je zwei Ausführungen = zehn unterschiedliche Behältnisse
  const LK3 = [
    { id: 'holz-natur', style: 'holz', typ: 'Holzkiste', name: 'Holzkiste natur', ix: 1.9, iz: 1.3, ih: 2.8, cw: 0.18, ft: 0.18, lt: 0.16 },
    { id: 'werkzeug-rot', style: 'werkzeugkoffer', typ: 'Werkzeugkoffer', name: 'Werkzeugkoffer rot', color: 0xC23B30, ix: 2.2, iz: 1.1, ih: 2.0, cw: 0.05, ft: 0.06, lt: 0.45 },
    { id: 'akten-alu', style: 'aktenkoffer', typ: 'Aktenkoffer', name: 'Aktenkoffer Aluminium', color: 0xC4C9CD, metal: true, ix: 2.2, iz: 1.6, ih: 1.1, cw: 0.06, ft: 0.06, lt: 0.45 },
    { id: 'ruck-gruen', style: 'rucksack', typ: 'Rucksack', name: 'Rucksack grün', color: 0x4F6B3A, color2: 0x2A2E31, ix: 1.4, iz: 0.8, ih: 4.0, cw: 0.04, ft: 0.06, lt: 0.25 },
    { id: 'tasche-braun', style: 'handtasche', typ: 'Handtasche', name: 'Handtasche braun', color: 0x7A4A2A, ix: 1.7, iz: 0.7, ih: 2.4, cw: 0.03, ft: 0.05, lt: 0.06 },
    { id: 'holz-dunkel', style: 'holz', typ: 'Holzkiste', name: 'Holzkiste dunkel lasiert', color: 0x9A7048, color2: 0x6E4C2E, ix: 1.6, iz: 1.2, ih: 2.2, cw: 0.16, ft: 0.16, lt: 0.14 },
    { id: 'werkzeug-blau', style: 'werkzeugkoffer', typ: 'Werkzeugkoffer', name: 'Werkzeugkoffer blau', color: 0x2F5E9E, ix: 2.0, iz: 1.0, ih: 1.6, cw: 0.05, ft: 0.06, lt: 0.4 },
    { id: 'akten-schwarz', style: 'aktenkoffer', typ: 'Aktenkoffer', name: 'Aktenkoffer schwarz', color: 0x2B2F33, ix: 2.1, iz: 1.5, ih: 1.0, cw: 0.06, ft: 0.06, lt: 0.4 },
    { id: 'ruck-grau', style: 'rucksack', typ: 'Rucksack', name: 'Rucksack grau', color: 0x6F757A, color2: 0xC23B30, ix: 1.5, iz: 0.9, ih: 4.6, cw: 0.04, ft: 0.06, lt: 0.25 },
    { id: 'tasche-rot', style: 'handtasche', typ: 'Handtasche', name: 'Handtasche rot', color: 0x9E2A2F, ix: 1.9, iz: 0.8, ih: 2.6, cw: 0.03, ft: 0.05, lt: 0.06 }
  ];

  function defaultMounts(key) {
    if (key === 'lk1' || key === 'lk2-rund') return fill(ROUND_LAYOUTS[key === 'lk1' ? 1 : 2].map(o => Object.assign({}, o)));
    if (key === 'lk2-eckig') return fill(LAYOUTS.eimer_eckig.map(o => Object.assign({}, o)));
    const v = LK3.find(x => x.id === key);
    return fill(LAYOUTS[v.style].map(o => Object.assign({}, o)), DIAS_LK3);
  }
  function typeOf(key) {
    if (key === 'lk1' || key === 'lk2-rund') return { kind: 'rund', name: 'Runder Kunststoffeimer 5 Liter' };
    if (key === 'lk2-eckig') return Object.assign({ kind: 'kasten' }, BOX_TYPES.eimer_eckig);
    return Object.assign({ kind: 'kasten' }, LK3.find(x => x.id === key));
  }
  function makeModel(key, opt) {
    const t = typeOf(key);
    return t.kind === 'rund' ? makeRoundBucket(opt) : makeBox(t);
  }

  window.SHSModelle = {
    RB, MATS, SEALANTS, WALL_NAMES, LK3, std, cast, disposeObject, labelTexture,
    makeModel, typeOf, defaultMounts, buildRoundInterior, buildBoxInterior, roundConcrete, roundDefaultLevel, boxMountPose,
    setLid: (m, a) => { m.lid.rotation.x = -a * m.lidMax; }
  };
})();
