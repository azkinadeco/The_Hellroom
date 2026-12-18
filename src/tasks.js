// v2.18 Tugas Bab: one task of its own per story chapter, on top of the fuse hunt, and the
// emergency door stays shut until it is done. Each is a few stations in rooms far apart; working one
// takes a few seconds on the spot (walk off and it stops, progress kept) and makes the noise its
// kind makes, so every chapter asks for something different: quiet reading in I, a tape that
// plays out loud in II, candles in III, one broadcast that the whole mall hears in IV, iron valves
// in V, the class photo put back together in VI. Each station tells a piece of Jojo's story.
import * as THREE from 'three';
import { bakeMaterial } from './render/bake.js';
import { NOISE } from './config.js';

export const TASKS = {
  1: {
    name: 'Absen Jojo', icon: '📄', verb: 'Cabut lembar absen', doing: 'Mencabut lembar absen', count: 3, hold: 1.6, noise: 0.25, every: 0.8, model: 'paper',
    intro: 'Di setiap kelas ada lembar absen yang ditempel. Nama Jojo masih diisi HADIR. Cabut ketiganya.',
    lines: [
      'Lembar 1, tanggal 3 Maret: JOJO PRATAMA, HADIR. Ia hilang tanggal 1.',
      'Lembar 2: tulisan HADIR di samping namanya bukan tulisan guru. Itu tulisan Jojo sendiri.',
      'Lembar 3: di baliknya, pensil tipis: "Kak, kalau baca ini, jangan cari aku lewat pintu depan."',
    ],
    done: 'Tiga lembar absen. Kamu melipatnya ke saku. Pintu darurat sekarang mau terbuka.',
  },
  2: {
    name: 'Rekaman Sel', icon: '📼', verb: 'Putar rekaman', doing: 'Rekaman diputar', count: 3, hold: 4.5, noise: 0.7, every: 0.9, model: 'recorder',
    intro: 'Tiga perekam kaset tertinggal di blok sel. Putar sampai habis. Suaranya keras: Bu Ratna mendengar.',
    lines: [
      'Suara Jojo, berbisik: "Hari ketiga. Mereka nggak absen kami pakai nama. Pakai nomor. Aku nomor sembilan."',
      'Suara Jojo: "Rina udah nggak ngomong. Dia cuma lihatin pintu. Katanya kalau kedip, pintunya pindah."',
      'Suara Jojo, sangat dekat ke mikrofon: "Kak Laura. Aku dengar kakak manggil. Jangan berhenti manggil."',
    ],
    done: 'Kaset terakhir berhenti berputar. Di blok sel, semua pintu terdengar terbuka sekali. Pintu darurat tidak lagi terkunci.',
  },
  3: {
    name: 'Lilin untuk Sekar', icon: '🕯', verb: 'Nyalakan lilin', doing: 'Menyalakan lilin', count: 3, hold: 2.6, noise: 0.35, every: 0.7, model: 'candle',
    intro: 'Sekar bilang lilinnya hampir habis. Ada tiga lilin padam di bangsal ini. Nyalakan semuanya.',
    lines: [
      'Lilin pertama menyala. Di dinding sebelahnya tergores: SEKAR 27. Hurufnya kecil, rapi.',
      'Lilin kedua. Bau kapur barus. Kamu ingat bau seragam Jojo waktu pulang sekolah.',
      'Lilin ketiga. Sesaat bayanganmu berdua di dinding, padahal kamu sendirian.',
    ],
    done: 'Tiga lilin menyala. Dari ujung lorong, suara Sekar: "Makasih, Kak." Pintu darurat terbuka.',
  },
  4: {
    name: 'Pengumuman', icon: '📢', verb: 'Bicara di pengeras suara', doing: 'Mengumumkan', count: 1, hold: 6, noise: 1.4, every: 0.8, model: 'intercom', alarm: true,
    intro: 'Pak Harjo dulu mengumumkan anak hilang lewat pengeras suara mal. Cari mikrofonnya dan panggil Jojo. Seluruh mal akan mendengar.',
    lines: [
      'Suaramu menggema ke seluruh mal: "Jojo Pratama, kelas 3-C, ditunggu kakaknya di pintu darurat." Lalu dari setiap pengeras suara, sangat pelan: "…iya, Kak."',
    ],
    done: 'Semua yang ada di mal ini tahu di mana kamu. Lari ke pintu darurat, atau sembunyi dulu.',
  },
  5: {
    name: 'Katup Kolam', icon: '🔧', verb: 'Putar katup', doing: 'Memutar katup', count: 2, hold: 4, noise: 1.0, every: 0.6, model: 'valve',
    intro: 'Pintu darurat terendam. Kuras kolamnya: dua katup besi, berderit keras setiap putaran.',
    lines: [
      'Katup pertama berputar. Air mulai turun. Di dasar kolam, peluit pelatih tersangkut di saringan.',
      'Katup kedua. Air surut sampai lantai. Di keramik dasar kolam tertulis dengan spidol: JOJO 9, RINA 22, SEKAR 27.',
    ],
    done: 'Kolam kering. Jalan ke pintu darurat terbuka.',
  },
  6: {
    name: 'Foto Kelas 3-C', icon: '🖼', verb: 'Pasang potongan foto', doing: 'Memasang foto', count: 4, hold: 1.5, noise: 0.2, every: 1.0, model: 'frame',
    intro: 'Foto kelas 3-C dirobek dan dipajang terpisah di museum. Kembalikan keempat potongannya ke bingkai.',
    lines: [
      'Potongan 1: barisan belakang. Rina, tertawa, menutupi mulut.',
      'Potongan 2: Bu Ratna di pinggir, satu-satunya yang menatap kamera.',
      'Potongan 3: Sekar memegang papan nama kelas. Lilin belum ada di tangannya.',
      'Potongan 4: Jojo, bangku nomor dua dari jendela, menoleh ke samping. Ke arah kamera yang kamu pegang sekarang.',
    ],
    done: 'Fotonya utuh lagi. Tiga puluh satu anak. Pintu darurat terbuka ke kelas 3-C.',
  },
};

// tiny seeded rng so a checkpoint restore finds the stations in the same rooms
function rng(seed) {
  let s = seed >>> 0;
  return () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

const LAM = (color, emissive) => {
  const m = bakeMaterial(new THREE.MeshLambertMaterial({ color }), 'uniform');
  if (emissive) { m.emissive = new THREE.Color(emissive); m.emissiveIntensity = 1.6; m.userData.emissive = true; }
  return m;
};

// small procedural props: they only have to read clearly at arm's length
function buildProp(kind) {
  const g = new THREE.Group(), mats = [];
  const add = (geo, mat, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.rotation.set(rx, ry, rz); g.add(m); mats.push(mat); return m; };
  if (kind === 'paper') {
    add(new THREE.BoxGeometry(0.21, 0.004, 0.3), LAM(0xe8e2cf), 0, 0.002, 0);
    for (let i = 0; i < 7; i++) add(new THREE.BoxGeometry(0.15, 0.005, 0.006), LAM(0x3a3a48), 0, 0.004, -0.11 + i * 0.035);
    add(new THREE.BoxGeometry(0.06, 0.006, 0.02), LAM(0x9a1f1f), 0.05, 0.005, -0.075);
  } else if (kind === 'recorder') {
    add(new THREE.BoxGeometry(0.26, 0.08, 0.15), LAM(0x2b2b2e), 0, 0.04, 0);
    add(new THREE.BoxGeometry(0.12, 0.004, 0.07), LAM(0x111114), -0.03, 0.082, 0.01);
    add(new THREE.CylinderGeometry(0.02, 0.02, 0.006, 12), LAM(0xd8d0bc), -0.06, 0.085, 0.01);
    add(new THREE.CylinderGeometry(0.02, 0.02, 0.006, 12), LAM(0xd8d0bc), 0.0, 0.085, 0.01);
    add(new THREE.SphereGeometry(0.008, 8, 6), LAM(0x330000, 0xff2a1a), 0.1, 0.084, -0.05).name = 'Led';
  } else if (kind === 'candle') {
    add(new THREE.CylinderGeometry(0.05, 0.06, 0.02, 14), LAM(0x6a6058), 0, 0.01, 0);
    add(new THREE.CylinderGeometry(0.025, 0.027, 0.16, 12), LAM(0xe9e2cc), 0, 0.1, 0);
    add(new THREE.CylinderGeometry(0.002, 0.002, 0.02, 4), LAM(0x111111), 0, 0.19, 0);
    const fl = add(new THREE.SphereGeometry(0.014, 8, 6), LAM(0xffa040, 0xffa040), 0, 0.212, 0);
    fl.scale.set(0.8, 1.6, 0.8); fl.name = 'Flame'; fl.visible = false;
  } else if (kind === 'intercom') {
    add(new THREE.BoxGeometry(0.3, 0.06, 0.2), LAM(0x4a4a44), 0, 0.03, 0);
    add(new THREE.CylinderGeometry(0.008, 0.008, 0.22, 6), LAM(0x222222), 0.06, 0.16, 0.03, 0.25, 0, 0);
    add(new THREE.SphereGeometry(0.028, 10, 8), LAM(0x1a1a1a), 0.06, 0.27, 0.06);
    for (let i = 0; i < 4; i++) add(new THREE.BoxGeometry(0.03, 0.012, 0.03), LAM(0xb8b0a0), -0.1 + i * 0.04, 0.066, -0.05);
    add(new THREE.SphereGeometry(0.007, 8, 6), LAM(0x003300, 0x22ff55), 0.12, 0.066, -0.06).name = 'Led';
  } else if (kind === 'valve') {
    add(new THREE.CylinderGeometry(0.05, 0.05, 0.5, 12), LAM(0x5a5246), 0, 0.25, 0);
    add(new THREE.TorusGeometry(0.16, 0.018, 8, 20), LAM(0xa22a1e), 0, 0.52, 0, Math.PI / 2, 0, 0).name = 'Wheel';
    add(new THREE.BoxGeometry(0.3, 0.02, 0.02), LAM(0xa22a1e), 0, 0.52, 0).name = 'Spoke';
  } else {   // frame
    add(new THREE.BoxGeometry(0.34, 0.26, 0.02), LAM(0x3b2a1c), 0, 0.15, 0, -0.25, 0, 0);
    const ph = add(new THREE.BoxGeometry(0.29, 0.21, 0.004), LAM(0x1a1a1a), 0, 0.15, 0.013, -0.25, 0, 0);
    ph.name = 'Photo';
  }
  return { obj: g, mats };
}

export class ChapterTask {
  constructor(game) {
    this.g = game;
    const d = game.def;
    this.id = (d.endless || d.ng || d.training) ? 0 : d.id;
    this.def = TASKS[this.id] || null;
    this.stations = [];
    this.active = null;
    if (this.def) this.place();
  }

  get done() { return this.stations.filter((s) => s.done).length; }
  get complete() { return !this.def || this.done >= this.stations.length; }

  place() {
    const g = this.g, D = this.def, R = rng(this.id * 7919 + g.floors.reduce((a, f) => a + f.gen.rooms.length * 31, 0));
    const p = g.player.pos, k0 = g.floorK;
    const startRoom = g.floors[k0].gen.rooms.find((r) => { const [cx, cz] = g.floors[k0].map.cellOf(p.x, p.z); return cx >= r.x0 && cx <= r.x1 && cz >= r.z0 && cz <= r.z1; });
    const pool = g.floors.flatMap((f) => f.gen.rooms.filter((r) => r.spots && r.spots.length && !r.locked && !r.noItems && r !== startRoom && !['stairs', 'lift'].includes(r.type)));
    const pts = [[p.x, p.z, k0]], chosen = [];
    while (chosen.length < D.count && pool.length) {
      let bi = 0, bd = -1;
      pool.forEach((r, i) => {
        const cx = r.cx ?? (r.x0 + r.x1 + 1) * 1.5, cz = r.cz ?? (r.z0 + r.z1 + 1) * 1.5;
        const d = Math.min(...pts.map((q) => Math.hypot(q[0] - cx, q[1] - cz) + Math.abs(q[2] - r.k) * 20)) + R() * 8;
        if (d > bd) { bd = d; bi = i; }
      });
      const r = pool.splice(bi, 1)[0];
      chosen.push(r); pts.push([r.cx ?? 0, r.cz ?? 0, r.k]);
    }
    chosen.forEach((r, i) => {
      const s = r.spots.splice(Math.floor(R() * r.spots.length), 1)[0];
      const f = g.floors[r.k];
      const { obj, mats } = buildProp(D.model);
      obj.position.set(s[0], s[1], s[2]); obj.rotation.y = R() * Math.PI * 2;
      if (D.model === 'candle') obj.scale.setScalar(1.6);
      f.built.root.add(obj);
      const st = { i, k: r.k, x: s[0], y: s[1], z: s[2], room: r.id, sign: typeof r.sign === 'string' ? r.sign : '', obj, mats, done: false, t: 0 };
      const b = f.field ? f.field.sample(s[0], s[1] + 0.3, s[2], null, null, null, null) : [0.5, 0];
      for (const m of mats) if (m.userData.bake) m.userData.bake.value.set(Math.max(0.42, b[0]), b[1]);
      this.stations.push(st);
    });
  }

  // interaction targets on the floor you are on
  candidates() {
    if (!this.def) return [];
    return this.stations.filter((s) => !s.done && s.k === this.g.floorK).map((s) => ({ kind: 'task', ref: s, x: s.x, y: s.y + 0.15, z: s.z, r: 0.45 }));
  }
  label(s) { return `${this.def.icon} ${this.def.verb} (${this.done}/${this.stations.length})`; }

  start(s) {
    const g = this.g;
    if (s.done || this.active) return;
    if (!this.introShown) { this.introShown = true; g.hud.caption(this.def.intro, 6, 1); }
    this.active = { s, x: g.player.pos.x, z: g.player.pos.z, tick: 0 };
    g.hint('task', `Tugas bab ini butuh beberapa detik di tempat. Menjauh menghentikannya (kemajuannya tetap tersimpan).`, 5);
  }

  update(dt) {
    if (!this.def) return;
    const g = this.g, p = g.player, A = this.active, D = this.def;
    for (const s of this.stations) {
      if (s.done && D.model === 'candle') { const fl = s.obj.getObjectByName('Flame'); if (fl) { fl.visible = true; const k = 1 + Math.sin(g.time * 13 + s.i) * 0.12 + Math.sin(g.time * 31) * 0.06; fl.scale.set(0.8, 1.6 * k, 0.8); } }
      if (!s.done && (D.model === 'recorder' || D.model === 'intercom')) { const led = s.obj.getObjectByName('Led'); if (led) led.visible = Math.sin(g.time * 4) > 0; }
    }
    if (!A) return;
    const s = A.s;
    if (!p.alive || p.hidden || s.k !== g.floorK || Math.hypot(p.pos.x - A.x, p.pos.z - A.z) > 0.8) {
      this.active = null; g.hud.toast(`${D.doing}… berhenti (${Math.round(s.t / D.hold * 100)}%)`, 1.4); return;
    }
    s.t += dt; A.tick -= dt;
    if (A.tick <= 0) {
      A.tick = D.every;
      const pos = { x: s.x, y: s.y + 0.2, z: s.z };
      if (D.model === 'valve') { g.audio.scrape(pos, 0.3, 0.3); const w = s.obj.getObjectByName('Wheel'), sp = s.obj.getObjectByName('Spoke'); if (w) w.rotation.z += 0.9; if (sp) sp.rotation.y += 0.9; }
      else if (D.model === 'recorder' || D.model === 'intercom') g.audio.whisper(pos, 0.5 * D.noise);
      else g.audio.scrape(pos, 0.06, 0.1);
      g.emitNoise(s.x, s.z, NOISE.fuse * D.noise, 'task');
    }
    g.hud.caption(`${D.doing}… ${Math.round(Math.min(1, s.t / D.hold) * 100)}%`, 0.3);
    if (s.t >= D.hold) this.finish(s);
  }

  finish(s) {
    const g = this.g, D = this.def;
    this.active = null; s.done = true;
    g.stats.taskSteps = (g.stats.taskSteps || 0) + 1;
    g.audio.pickup();
    if (D.model === 'frame') { const ph = s.obj.getObjectByName('Photo'); if (ph) ph.material.color.set(0xb9ad92); }
    if (D.model === 'paper') s.obj.visible = false;
    const line = D.lines[(this.done - 1) % D.lines.length];
    const n = this.done, all = n >= this.stations.length;
    g.hud.caption(line, 7, 2);
    if (all) {
      g.schedule(7.2, () => g.hud.caption(D.done, 6, 2));
      g.hud.toast(`${D.icon} ${D.name} selesai`, 3);
      g.stats.taskDone = true;
    } else g.hud.toast(`${D.icon} ${D.name} (${n}/${this.stations.length})`, 2.4);
    // the broadcast: every resident learns where you are
    if (D.alarm) for (const e of g.entities) if (e.onNoise) e.onNoise(s.x, s.z, 1, 'alert');
  }

  // checkpoint
  dump() { return this.stations.filter((s) => s.done).map((s) => s.i); }
  load(list) {
    for (const s of this.stations) if ((list || []).includes(s.i)) { s.done = true; s.t = this.def.hold; if (this.def.model === 'paper') s.obj.visible = false; if (this.def.model === 'frame') { const ph = s.obj.getObjectByName('Photo'); if (ph) ph.material.color.set(0xb9ad92); } }
    this.active = null;
  }

  // the next station for the objective guide / Sekar
  next() {
    if (this.complete) return null;
    const g = this.g, p = g.player;
    const left = this.stations.filter((s) => !s.done)
      .sort((a, b) => (Math.abs(a.k - g.floorK) * 50 + Math.hypot(a.x - p.pos.x, a.z - p.pos.z)) - (Math.abs(b.k - g.floorK) * 50 + Math.hypot(b.x - p.pos.x, b.z - p.pos.z)));
    return left[0] || null;
  }
}
