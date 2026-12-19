// v2.15 chapter rules: each story chapter gets one rule of its own, tied to who
// its resident was, so no two chapters play the same beyond the fuse hunt.
//   BAB I   Suara      Murid Pucat (Jojo) stops once and listens to you, head tilted (foreshadowing)
//   BAB II  Absen      Bu Ratna calls the roll from the ceiling: make a sound while she says "Laura" and she knows where you are
//   BAB III Kedip      the handycam blinks now and then; in that dark frame Rina is not being watched
//   BAB IV  Padam      rolling blackout with a countdown: a torch left on in the dark gives you away to Pak Harjo
//   BAB V   Peluit     the coach's whistle: anyone still in the water when it ends is found
//   II-VI   Maya       the escaped Proyek Absen subject is glimpsed once per chapter; in III-V she tears a resident off you once
//   I-VI    Bu Freya   v2.19: the 3-C art teacher, alive, tells the story once per chapter and gives you something (src/freya.js)
//   I-VI    Viola      v2.17: the ghost student with the candle shows the way a few times per chapter (src/ghost.js)
//   all     Bel Terakhir  once the power is back, every few seconds the residents learn where you are, until you hide or get out
// Everything is telegraphed first (caption + sound), then judged; passing a test calms the resident down.
import * as THREE from 'three';
import { cloneWithBake } from './level/builder.js';
import { randomReachableCell } from './ai/path.js';
import { MAYA } from './story.js';
import { ViolaGhost } from './ghost.js';
import { FreyaNPC } from './freya.js';
const rnd = (a, b) => a + Math.random() * (b - a);
const TMP = new THREE.Vector3();

export class ChapterRules {
  constructor(game) {
    this.g = game;
    const d = game.def;
    this.id = (d.endless || d.ng || d.training) ? 0 : d.id;
    this.t = 0;
    this.next = rnd(40, 55);      // first event a while after you start
    this.ev = null;               // the running event
    this.blinkT = 0;
    this.heardOnce = false;
    this.final = null;
    this.maya = null;
    this.mayaAt = this.id >= 2 ? rnd(55, 95) : Infinity;   // when she shows herself
    this.mayaSaved = false;
    this.viola = new ViolaGhost(this);
    this.freya = new FreyaNPC(this);
  }

  // the resident(s) of the chapter
  each(fn) { for (const e of this.g.entities) fn(e); }
  locate(spread = 0) {
    const p = this.g.player.pos;
    const x = p.x + (Math.random() - 0.5) * spread, z = p.z + (Math.random() - 0.5) * spread;
    this.each((e) => e.onNoise && e.onNoise(x, z, 1, 'alert'));
  }
  calm() { this.each((e) => { e.awareness = Math.min(e.awareness || 0, 0.2); e.suspicion = Math.min(e.suspicion || 0, 0.2); }); }
  say(text, dur = 4.5) { this.g.hud.caption(text, dur); }

  update(dt) {
    const g = this.g, p = g.player;
    if (!this.id || !p.alive || g.winT >= 0) { this.blinkT = 0; return; }
    this.t += dt;
    this.updateFinal(dt);
    if (this.id === 1) this.updateListen();
    if (this.id === 3) this.updateBlink(dt);
    this.updateMaya(dt);
    this.viola.update(dt);
    this.freya.update(dt);
    if (this.ev) { this.runEvent(dt); return; }
    if (g.powered) return;                       // after the power: only the last bell
    this.next -= dt;
    if (this.next > 0 || g.chasers.size || p.hidden) return;
    if (this.id === 2) this.startAbsen();
    else if (this.id === 4) this.startPadam();
    else if (this.id === 5 && p.water && p.water.length) this.startPeluit();
    else this.next = 999;
  }

  // ---------------------------------------------------------------- BAB I
  updateListen() {
    if (this.heardOnce) return;
    const g = this.g, p = g.player;
    if (!(p.crouched || p.hidden) || this.t < 20) return;
    for (const e of g.entities) {
      if (e.state !== 'patrol' || (e.awareness || 0) > 0.4) continue;
      const d = Math.hypot(e.pos.x - p.pos.x, e.pos.z - p.pos.z);
      if (d < 4 || d > 9 || !g.map.los(e.pos.x, e.pos.z, p.pos.x, p.pos.z)) continue;
      this.heardOnce = true;
      e.listenT = 4.5; e.velocity = 0;
      e.yaw = Math.atan2(p.pos.x - e.pos.x, p.pos.z - e.pos.z);
      g.audio.sniff({ x: e.pos.x, y: 1, z: e.pos.z });
      g.schedule(1.6, () => { g.audio.whisper({ x: e.pos.x, y: 1, z: e.pos.z }, 0.55); this.say('Ia berhenti. Kepalanya miring ke arahmu… seperti mengenali sesuatu. Bisikannya hampir seperti kata: "…Kak?"', 6); });
      break;
    }
  }

  // ---------------------------------------------------------------- BAB II
  startAbsen() {
    const g = this.g;
    this.ev = { kind: 'absen', t: 0, call: 5.5, end: 11, loud: 0 };
    const e = g.entities[0];
    if (e) g.audio.scream({ x: e.pos.x, y: 2.5, z: e.pos.z });
    this.say('🕷 Dari langit-langit, Bu Ratna mulai mengabsen: "…Anton. Rina. Viola…"', 5);
    g.hint('absen', 'Saat Bu Ratna memanggil namamu, JANGAN bersuara: berhenti atau jongkok. Kalau kamu bersuara, ia tahu kamu di mana.', 6);
  }
  // ---------------------------------------------------------------- BAB IV
  startPadam() {
    const g = this.g;
    this.ev = { kind: 'padam', t: 0, call: 4, end: 4 + 11, lit: 0 };
    g.audio.paChime();
    this.say('📢 "Pemadaman bergilir dalam tiga… dua… satu…"', 4);
    g.hint('padam', 'Saat listrik padam, Pak Harjo melihat setiap cahaya. Matikan senter (atau pakai mode malam) sampai lampu menyala lagi.', 6);
  }
  // ---------------------------------------------------------------- BAB V
  startPeluit() {
    const g = this.g, p = g.player.pos;
    this.ev = { kind: 'peluit', t: 0, call: 5, end: 5.6 };
    g.audio.whistle({ x: p.x + 12, y: 2, z: p.z + 6 });
    this.say('📣 Peluit pelatih: "Semua keluar dari air!" Lima detik.', 5);
    g.hint('peluit', 'Peluit pelatih: siapa pun yang masih di dalam air saat peluit kedua berbunyi akan ditemukan. Naik ke lantai kering.', 6);
  }

  runEvent(dt) {
    const g = this.g, p = g.player, E = this.ev;
    E.t += dt;
    if (E.kind === 'absen') {
      if (E.t >= E.call && !E.called) { E.called = true; this.say('🕷 "…Laura?"  — JANGAN BERSUARA', E.end - E.call); }
      if (E.called && E.t < E.end && (g.myNoise || 0) >= 5 && !p.hidden) E.loud += dt;
      if (E.t >= E.end) {
        if (E.loud > 0.25) { this.say('Kamu menjawab absen. Ia tahu di mana kamu.', 3.5); this.locate(1.5); g.stats.ruleFails = (g.stats.ruleFails || 0) + 1; }
        else { this.say('Ia melewatkan namamu. "…Alpa."', 3); this.calm(); g.stats.rulePasses = (g.stats.rulePasses || 0) + 1; }
        this.ev = null; this.next = rnd(60, 85);
      }
    } else if (E.kind === 'padam') {
      if (E.t >= E.call && !E.dark) { E.dark = true; g.blackoutT = E.end - E.call; g.audio.doorSlam({ x: p.pos.x + 10, y: 2, z: p.pos.z }); }
      if (E.dark && E.t < E.end && p.flashlight && !p.hidden) E.lit += dt;
      if (E.dark && E.lit > 1.5 && !E.caught) { E.caught = true; this.say('Di gelap, sentermu terlihat dari mana-mana. Matanya terbuka satu per satu…', 4); this.locate(2); g.stats.ruleFails = (g.stats.ruleFails || 0) + 1; }
      if (E.t >= E.end) {
        if (!E.caught) { this.calm(); g.stats.rulePasses = (g.stats.rulePasses || 0) + 1; }
        this.ev = null; this.next = rnd(65, 90);
      }
    } else if (E.kind === 'peluit') {
      if (E.t >= E.call && !E.judged) {
        E.judged = true;
        const pp = p.pos; g.audio.whistle({ x: pp.x - 10, y: 2, z: pp.z + 8 });
        if (p.wading && !p.hidden) { this.say('Kamu masih di air. Semua wajahnya menoleh ke arahmu.', 3.5); this.locate(1); g.audio.chorus({ x: pp.x + 8, y: 1, z: pp.z }); g.stats.ruleFails = (g.stats.ruleFails || 0) + 1; }
        else { this.say('Air kosong. Mereka berenang menjauh.', 3); this.calm(); g.stats.rulePasses = (g.stats.rulePasses || 0) + 1; }
      }
      if (E.t >= E.end) { this.ev = null; this.next = rnd(55, 80); }
    }
  }

  // ---------------------------------------------------------------- BAB III
  // The handycam's eye blinks: REC stutters for a second (the warning), then one dark frame.
  updateBlink(dt) {
    const g = this.g, p = g.player;
    if (this.blinkT > 0) { this.blinkT -= dt; return; }
    const near = g.entities.some((e) => Math.hypot(e.pos.x - p.pos.x, e.pos.z - p.pos.z) < 16);
    if (!near) { this.blinkWarn = 0; return; }
    this.blinkIn = (this.blinkIn ?? rnd(10, 16)) - dt;
    if (this.blinkIn <= 1.1 && !this.blinkWarn) { this.blinkWarn = 1; document.body.classList.add('rec-stutter'); g.hint('kedip', 'Handycam-nya berkedip sesekali. Saat REC tersendat, sebentar lagi layar gelap, dan di saat itu Rina tidak sedang ditatap.', 6); }
    if (this.blinkIn <= 0) {
      this.blinkIn = rnd(11, 17); this.blinkWarn = 0; document.body.classList.remove('rec-stutter');
      this.blinkT = g.diffKey === 'mudah' ? 0.25 : g.diffKey === 'normal' ? 0.35 : 0.45;
      g.audio.click();
    }
  }

  // ---------------------------------------------------------------- Bel Terakhir (every chapter)
  startFinal() {
    if (!this.id || this.final) return;
    const dur = ({ mudah: 10, normal: 16, sulit: 20, mimpi: 24 })[this.g.diffKey] ?? 16;
    this.final = { t: 0, dur, ping: 3 };
    this.ev = null;
    this.say('🔔 BEL TERAKHIR — semua penghuni tahu kamu di mana. Lari ke pintu darurat, atau sembunyi.', 5);
  }
  updateFinal(dt) {
    const F = this.final, g = this.g;
    if (!F || F.t > F.dur) return;
    F.t += dt; F.ping -= dt;
    g.dread = Math.max(g.dread || 0, 0.45);
    if (F.ping <= 0) {
      F.ping = 4;
      if (!g.player.hidden) { this.locate(3); g.audio.schoolBell(g.player.pos); }
    }
    if (F.t > F.dur) this.say('Belnya berhenti.', 2.5);
  }

  // ---------------------------------------------------------------- Maya
  onScreen(x, y, z, m = 1) { TMP.set(x, y, z).project(this.g.camera); return TMP.z < 1 && Math.abs(TMP.x) < m && Math.abs(TMP.y) < m; }
  mayaModel(x, z, face) {
    const g = this.g, M = g.assets.models.maya_half;
    if (!M || !g.levelRoot) return null;
    const b = g.field ? g.field.sample(x, 1.3, z, null, null, null, null) : [0.4, 0];
    const obj = cloneWithBake(M, [Math.max(0.3, b[0]), b[1]], 0.25);
    obj.position.set(x, 0, z); obj.rotation.y = face;
    g.levelRoot.add(obj);
    return obj;
  }
  // once per chapter (II-VI): she stands somewhere you can see, waits to be seen, then walks away into the dark
  updateMaya(dt) {
    const g = this.g, p = g.player, m = g.map;
    if (this.maya) {
      const Y = this.maya; Y.life -= dt;
      const d = Math.hypot(Y.x - p.pos.x, Y.z - p.pos.z);
      if (!Y.leaving && this.onScreen(Y.x, 1.2, Y.z, 0.85) && g.world.los(p.pos.x, p.pos.z, Y.x, Y.z)) Y.seen += dt;
      if (!Y.leaving && (Y.seen > 0.9 || d < 5.5 || Y.life <= 0)) {
        Y.leaving = 2.2;
        if (Y.seen > 0.2) { if (!(this.id >= 3 && g.voice && g.voice.play('maya_seen_' + this.id, { delay: 0.2 }))) this.say(MAYA.seen[this.id], 6.5); g.stats.mayaSeen = (g.stats.mayaSeen || 0) + 1; }
        Y.obj.rotation.y += Math.PI;   // turns her back to you
      }
      if (Y.leaving) {
        Y.leaving -= dt;
        const a = Y.obj.rotation.y; Y.x += Math.sin(a) * dt * 1.1; Y.z += Math.cos(a) * dt * 1.1;
        Y.obj.position.set(Y.x, Math.abs(Math.sin(Y.leaving * 7)) * 0.03, Y.z);
        if (Y.leaving <= 0 || Y.floor !== g.floorK) { Y.obj.parent && Y.obj.parent.remove(Y.obj); this.maya = null; }
      }
      return;
    }
    if (this.t < this.mayaAt || g.chasers.size || p.hidden || this.ev) return;
    const [px, pz] = m.cellOf(p.pos.x, p.pos.z);
    for (let i = 0; i < 24; i++) {
      const c = randomReachableCell(m, Math.random, px, pz, 3, 7);
      if (!c) continue;
      const [x, z] = m.center(c[0], c[1]);
      const d = Math.hypot(x - p.pos.x, z - p.pos.z);
      if (d < 8 || d > 18 || !m.los(p.pos.x, p.pos.z, x, z) || this.onScreen(x, 1.2, z, 1.1)) continue;
      if (g.entities.some((e) => Math.hypot(e.pos.x - x, e.pos.z - z) < 8)) continue;
      const obj = this.mayaModel(x, z, Math.atan2(p.pos.x - x, p.pos.z - z));
      if (!obj) break;
      this.maya = { obj, x, z, seen: 0, life: 45, floor: g.floorK };
      this.mayaAt = Infinity;
      g.audio.creak({ x, y: 1, z }, 0.25);
      return;
    }
    this.mayaAt = this.t + 3;   // nowhere good right now (the only spots in sight are on screen): try again shortly
  }
  // BAB III-V: the first catch of the chapter, she tears the resident off you (not on Mimpi Buruk, not out of a hiding spot)
  tryRescue(entity, locker) {
    const g = this.g, p = g.player;
    if (this.mayaSaved || locker || this.id < 3 || this.id > 5 || g.diffKey === 'mimpi' || !g.assets.models.maya_half) return false;
    this.mayaSaved = true;
    // she comes from beside you; the resident is thrown back and reels
    const sx = p.pos.x + Math.cos(p.yaw) * 0.9, sz = p.pos.z - Math.sin(p.yaw) * 0.9;
    const obj = this.mayaModel(sx, sz, Math.atan2(entity.pos.x - sx, entity.pos.z - sz));
    const [cx, cz] = entity.cell();
    const t = randomReachableCell(g.map, Math.random, cx, cz, 3, 6);
    if (t && entity.kind !== 'eyes') { const [x, z] = g.map.center(...t); entity.pos.set(x, 0, z); }
    entity.state = entity.kind === 'shade' ? 'lurk' : 'patrol';
    entity.path = null; entity.suspicion = 0; entity.awareness = 0; entity.stunT = 4; entity.waitT = 4; entity.calmT = 6;
    if (entity.kind === 'echo' || entity.kind === 'gaper') { entity.aware = false; entity.target = null; }
    g.chasers.delete(entity); if (g.onChaseEnd) g.onChaseEnd(entity);
    g.audio.impact(); g.audio.scream(entity.pos); g.input.rumble(300, 0.9);
    if (!g.clear) { g.glitch = Math.max(g.glitch || 0, 0.6); g.schedule(0.4, () => { g.glitch = 0; }); }
    if (!(g.voice && g.voice.play('maya_rescue_' + (this.id - 2)))) this.say(MAYA.rescue[this.id - 3], 4.5);
    g.stats.mayaSaves = (g.stats.mayaSaves || 0) + 1;
    if (obj) g.schedule(2.4, () => { obj.parent && obj.parent.remove(obj); });
    return true;
  }

  dispose() { this.viola.dispose(); this.freya.dispose(); document.body.classList.remove('rec-stutter'); this.blinkT = 0; if (this.maya) { this.maya.obj.parent && this.maya.obj.parent.remove(this.maya.obj); this.maya = null; } }
}
