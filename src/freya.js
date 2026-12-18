// v2.19 Bu Freya, the 3-C art teacher (assets/models/npc_freya.glb, blender/build_freya.py).
// Alive, hiding in the building, once per story chapter. She waits in a room near your way in,
// calls you over when she sees you ("Psst… Laura!"), tells you what this chapter's resident used to
// be and what Proyek Absen was (the story told by someone who was there), gives you what she has
// (battery, eraser, alarm clock, door wedge), then goes back into hiding. She is human: she takes
// fright and runs when a resident comes near or a chase starts, and she is never there in a chase.
import * as THREE from 'three';
import { clone as skClone } from 'three/addons/utils/SkeletonUtils.js';
import { bakeMaterial } from './render/bake.js';
import { findPath, randomReachableCell } from './ai/path.js';
import { FREYA } from './story.js';

const rnd = (a, b) => a + Math.random() * (b - a);
const turnTo = (o, want, k) => { o.rotation.y += Math.atan2(Math.sin(want - o.rotation.y), Math.cos(want - o.rotation.y)) * Math.min(1, k); };

export class FreyaNPC {
  constructor(rules) {
    this.r = rules; this.g = rules.g; this.id = rules.id;
    this.state = 'off';      // off | wait | talked | leave | gone
    this.ok = !!(this.id && FREYA.talk[this.id] && this.g.assets.models.npc_freya && (this.g.assets.animations.npc_freya || []).length);
    if (this.ok) this.spawn();
  }

  build() {
    const g = this.g;
    const root = skClone(g.assets.models.npc_freya);
    const mats = new Map();
    root.traverse((o) => {
      if (!o.isMesh) return;
      o.frustumCulled = false;
      const conv = (src) => { if (!mats.has(src)) mats.set(src, bakeMaterial(src, 'uniform')); return mats.get(src); };
      o.material = Array.isArray(o.material) ? o.material.map(conv) : conv(o.material);
    });
    this.mats = [...mats.values()];
    this.mixer = new THREE.AnimationMixer(root);
    this.actions = {};
    for (const c of g.assets.animations.npc_freya) this.actions[c.name] = this.mixer.clipAction(c);
    return root;
  }

  play(name, once = false, fade = 0.35, speed = 1) {
    const a = this.actions[name];
    if (!a) return;
    a.timeScale = speed;
    if (this.cur === a) return;
    a.reset(); a.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, once ? 1 : Infinity); a.clampWhenFinished = once; a.play();
    if (this.cur) this.cur.crossFadeTo(a, fade, false);
    this.cur = a;
  }

  // a room cell a little way from where you start, out of the way of the resident
  spawn() {
    const g = this.g, m = g.map, p = g.player;
    const [px, pz] = m.cellOf(p.pos.x, p.pos.z);
    let best = null, bs = -Infinity;
    for (let i = 0; i < 60; i++) {
      const c = randomReachableCell(m, Math.random, px, pz, 4, 9);
      if (!c) continue;
      const [x, z] = m.center(c[0], c[1]);
      const room = m.reg(c[0], c[1]) !== 0;
      const ed = Math.min(...g.entities.map((e) => Math.hypot(e.pos.x - x, e.pos.z - z)), 99);
      const s = (room ? 6 : 0) + Math.min(ed, 30) * 0.3 + Math.random() * 2;
      if (ed > 14 && s > bs) { bs = s; best = [x, z]; }
    }
    if (!best) return;
    this.root = this.build();
    this.x = best[0]; this.z = best[1]; this.k = g.floorK;
    this.root.position.set(this.x, 0, this.z);
    this.root.rotation.y = Math.atan2(p.pos.x - this.x, p.pos.z - this.z);
    g.floors[this.k].built.root.add(this.root);
    const b = g.field ? g.field.sample(this.x, 1.3, this.z, null, null, null, null) : [0.5, 0];
    for (const mt of this.mats) if (mt.userData.bake) mt.userData.bake.value.set(Math.max(0.36, b[0]), b[1]);
    this.play('Idle', false, 0);
    this.state = 'wait';
  }

  candidates() {
    if (this.state !== 'wait' || this.g.floorK !== this.k || this.g.chasers.size) return [];
    return [{ kind: 'npc', ref: this, x: this.x, y: 1.4, z: this.z, r: 0.6 }];
  }

  talk() {
    const g = this.g, p = g.player, T = FREYA.talk[this.id];
    this.state = 'talked';
    this.play('Talk', false, 0.3);
    g.stats.freyaTalks = (g.stats.freyaTalks || 0) + 1;
    g.audio.whisper({ x: this.x, y: 1.5, z: this.z }, 0.35);
    const gift = T.gift;
    if (gift === 'battery') p.battery = Math.min(100, p.battery + 50);
    else if (gift === 'full') p.battery = 100;
    else if (gift === 'eraser') p.inventory.erasers = Math.min(3, (p.inventory.erasers || 0) + 2);
    else if (gift === 'alarm') p.inventory.alarms = Math.min(2, (p.inventory.alarms || 0) + 1);
    else if (gift === 'wedge') p.inventory.wedges = (p.inventory.wedges || 0) + 1;
    g.ui.showNote(FREYA.title, T.lines.join('\n\n') + '\n\n' + FREYA.gifts[gift]);
    this.leaveT = this.id === 6 ? Infinity : 2.5;      // in the museum she stays: someone has to wait for them
  }

  leave(run) {
    const g = this.g, m = g.map, p = g.player;
    const [sx, sz] = m.cellOf(this.x, this.z);
    let best = null, bd = -1;
    for (let i = 0; i < 30; i++) {
      const c = randomReachableCell(m, Math.random, sx, sz, 3, 7);
      if (!c) continue;
      const [x, z] = m.center(c[0], c[1]);
      const d = Math.hypot(x - p.pos.x, z - p.pos.z);
      if (d > bd) { bd = d; best = c; }
    }
    this.path = best ? (findPath(m, sx, sz, best[0], best[1], 'entity') || []) : [];
    this.pi = 0; this.run = run; this.state = 'leave'; this.lt = 12;
    this.play(run ? 'Walk' : 'Walk', false, 0.3, run ? 1.7 : 1);
  }

  update(dt) {
    if (!this.ok || !this.root || this.state === 'off' || this.state === 'gone') return;
    const g = this.g, p = g.player, R = this.r;
    this.mixer.update(dt);
    const here = g.floorK === this.k;
    const d = Math.hypot(this.x - p.pos.x, this.z - p.pos.z);
    const danger = g.chasers.size > 0 || g.entities.some((e) => Math.hypot(e.pos.x - this.x, e.pos.z - this.z) < 9);
    if (this.state === 'wait' || this.state === 'talked') {
      if (danger && this.state !== 'scared') {
        this.state = 'scared'; this.play('Scared', true, 0.2);
        if (here && d < 14) g.hud.caption(FREYA.scared, 2.5, 1);
        this.st = 1.3; return;
      }
      if (here && d < 11) turnTo(this.root, Math.atan2(p.pos.x - this.x, p.pos.z - this.z), dt * 2);
      if (this.state === 'wait' && here && d < 9 && !this.called && g.world.los(p.pos.x, p.pos.z, this.x, this.z)) {
        this.called = true;
        this.play('Beckon', false, 0.3);
        g.audio.whisper({ x: this.x, y: 1.5, z: this.z }, 0.5);
        g.hud.caption(FREYA.call[this.id] || FREYA.call[1], 4, 1);
        g.hint('freya', `Bu Freya memanggilmu. Dekati dan tekan ${g.input.touch ? 'AKSI' : g.input.keyName('interact')} untuk bicara.`, 5);
        this.bt = 3;
      }
      if (this.bt > 0) { this.bt -= dt; if (this.bt <= 0 && this.state === 'wait') this.play('Idle', false, 0.5); }
      if (this.state === 'talked' && g.state === 'playing') {
        this.leaveT -= dt;
        if (this.leaveT <= 0) { g.hud.caption(FREYA.bye[this.id] || FREYA.bye[1], 3.5, 1); this.leave(false); }
        else if (this.leaveT === Infinity && this.cur === this.actions.Talk && !this.idled) { this.idleAt = (this.idleAt || 0) + dt; if (this.idleAt > 4) { this.idled = true; this.play('Idle', false, 0.6); } }
      }
      return;
    }
    if (this.state === 'scared') {
      this.st -= dt;
      if (this.st <= 0) this.leave(true);
      return;
    }
    if (this.state === 'leave') {
      this.lt -= dt;
      const tgt = this.path[this.pi];
      if (tgt) {
        const [tx, tz] = g.map.center(tgt[0], tgt[1]);
        const dx = tx - this.x, dz = tz - this.z, dl = Math.hypot(dx, dz);
        if (dl < 0.25) this.pi++;
        else {
          const step = Math.min(dl, (this.run ? 2.3 : 1.05) * dt);
          this.x += dx / dl * step; this.z += dz / dl * step;
          turnTo(this.root, Math.atan2(dx, dz), dt * 6);
          this.root.position.set(this.x, 0, this.z);
        }
      }
      const seen = here && R.onScreen(this.x, 1.3, this.z, 1.05) && g.world.los(p.pos.x, p.pos.z, this.x, this.z);
      if ((!seen && (d > 6 || !tgt)) || this.lt <= 0) this.dispose();
    }
  }

  dispose() {
    if (this.root && this.root.parent) this.root.parent.remove(this.root);
    if (this.mixer) this.mixer.stopAllAction();
    this.state = 'gone';
  }
}
