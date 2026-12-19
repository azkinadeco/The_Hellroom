// v2.17 Viola: the ghost student with the candle (assets/models/ghost_viola.glb, blender/build_viola.py: the original model, untouched).
// A few times in every story chapter she stands somewhere you can see her, waits to be noticed, turns
// toward where you need to go and tells you (floor + room of the next fuse / key / panel / exit),
// walks a few steps that way and is gone in a glitch of the tape. She is solid (never see-through),
// she never appears during a chase or while you hide, and she never blocks a doorway for long.
import * as THREE from 'three';
import { clone as skClone } from 'three/addons/utils/SkeletonUtils.js';
import { bakeMaterial } from './render/bake.js';
import { findPath, randomReachableCell } from './ai/path.js';
import { CELL } from './config.js';
import { VIOLA } from './story.js';

const rnd = (a, b) => a + Math.random() * (b - a);
const TMP = new THREE.Vector3();
const WALK = 0.85;   // m/s

export class ViolaGhost {
  constructor(rules) {
    this.r = rules;
    this.g = rules.g;
    this.id = rules.id;
    this.obj = null;
    this.state = 'off';          // off | wait | point | walk
    this.shown = 0;              // appearances this chapter
    this.max = this.g.diffKey === 'mimpi' ? 1 : this.g.diffKey === 'sulit' ? 2 : 3;
    this.next = rnd(28, 45);     // first appearance
    this.t = 0;
    this.metOnce = false;
  }

  // one skinned instance per chapter, in the level's baked-light material
  build() {
    if (this.root) return this.root;
    const g = this.g;
    const root = skClone(g.assets.models.ghost_viola);
    const mats = new Map();
    root.traverse((o) => {
      if (!o.isMesh) return;
      o.frustumCulled = false;
      const conv = (src) => {
        if (!mats.has(src)) {
          const m = bakeMaterial(src, 'uniform');
          if (!(src.userData && src.userData.emissive)) m.color.multiplyScalar(0.92);
          mats.set(src, m);
        }
        return mats.get(src);
      };
      o.material = Array.isArray(o.material) ? o.material.map(conv) : conv(o.material);
    });
    this.mats = [...mats.values()];
    this.mixer = new THREE.AnimationMixer(root);
    this.actions = {};
    for (const c of g.assets.animations.ghost_viola) this.actions[c.name] = this.mixer.clipAction(c);
    this.root = root;
    return root;
  }

  play(name, once = false, fade = 0.35) {
    const a = this.actions[name];
    if (!a || this.cur === a) return;
    a.reset();
    a.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, once ? 1 : Infinity);
    a.clampWhenFinished = once;
    a.play();
    if (this.cur) this.cur.crossFadeTo(a, fade, false);
    this.cur = a;
  }

  light(x, z) {
    const g = this.g;
    const b = g.field ? g.field.sample(x, 1.3, z, null, null, null, null) : [0.4, 0];
    // the candle keeps her face readable even in a dark corridor
    for (const m of this.mats) if (m.userData.bake) m.userData.bake.value.set(Math.max(0.38, b[0]), b[1]);
  }

  show(x, z, yaw) {
    const g = this.g;
    if (!g.levelRoot) return false;
    const root = this.build();
    root.position.set(x, 0, z); root.rotation.y = yaw;
    g.levelRoot.add(root);
    this.obj = root; this.x = x; this.z = z; this.floor = g.floorK;
    this.light(x, z);
    this.play('Idle', false, 0);
    return true;
  }

  hide(glitch = true) {
    const g = this.g;
    if (this.obj && this.obj.parent) this.obj.parent.remove(this.obj);
    if (glitch && this.obj && !g.clear && this.r.onScreen(this.x, 1.2, this.z, 1)) {
      g.glitch = Math.max(g.glitch || 0, 0.5); g.schedule(0.18, () => { g.glitch = 0; });
      g.audio.click();
    }
    this.obj = null; this.state = 'off'; this.cur = null;
    if (this.mixer) this.mixer.stopAllAction();
  }

  // "lantai ini / lantai 2 (naik)" + room
  place(o) {
    const g = this.g, n = o.floorK + 1;
    const fl = o.floorK === g.floorK ? 'lantai ini' : `lantai ${n} — ${o.floorK > g.floorK ? 'naik' : 'turun'}`;
    let room = o.roomName || '';
    if (room.startsWith('Ruang: ')) { room = room.slice(7); if (!/^ruang/i.test(room)) room = 'ruang ' + room; }
    else if (room.startsWith('Lantai')) room = '';
    return room ? `${room}, ${fl}` : fl;
  }

  hintText(o) {
    const lines = VIOLA.hint[o.type] || VIOLA.hint.fuse;
    return lines[this.shown % lines.length].replace('{place}', this.place(o)).replace('{task}', o.task || '');
  }

  // the model loads in the background after the title (assets.LATE_KEYS)
  get ok() { return !!(this.id && this.g.assets.models.ghost_viola && (this.g.assets.animations.ghost_viola || []).length); }

  // the model is big (the untouched original): upload it to the GPU once, out of sight, as the chapter
  // starts, so her first appearance does not stall a frame
  warm() {
    const g = this.g;
    if (this.warmed || !g.levelRoot) return;
    if (this.warmObj) { this.warmObj.parent && this.warmObj.parent.remove(this.warmObj); this.warmObj = null; this.warmed = true; return; }
    const root = this.build();
    root.position.set(g.player.pos.x, -40, g.player.pos.z);
    g.levelRoot.add(root); this.warmObj = root;
    if (g.renderer && g.renderer.compile && g.camera) try { g.renderer.compile(g.scene || g.levelRoot, g.camera); } catch (e) { /* first render compiles it */ }
  }

  update(dt) {
    if (!this.ok) return;
    if (!this.warmed) { this.warm(); return; }
    const g = this.g, p = g.player;
    this.t += dt;
    if (this.mixer && this.obj) this.mixer.update(dt);
    if (this.obj) {
      // a chase, a hiding player or a floor change ends her visit at once
      if (g.chasers.size || this.floor !== g.floorK || !p.alive) { this.hide(this.floor === g.floorK); this.next = this.t + rnd(40, 60); return; }
      const d = Math.hypot(this.x - p.pos.x, this.z - p.pos.z);
      if (this.state === 'wait') {
        this.life -= dt;
        // round a corner: a whisper every few seconds leads you to her
        this.wh = (this.wh ?? 5) - dt;
        if (this.wh <= 0) { this.wh = rnd(5, 7); g.audio.whisper({ x: this.x, y: 1.3, z: this.z }, 0.4); }
        // she turns her head to follow you while she waits
        const want = Math.atan2(p.pos.x - this.x, p.pos.z - this.z);
        this.obj.rotation.y += Math.atan2(Math.sin(want - this.obj.rotation.y), Math.cos(want - this.obj.rotation.y)) * Math.min(1, dt * 1.5);
        if (this.r.onScreen(this.x, 1.2, this.z, 0.8) && g.world.los(p.pos.x, p.pos.z, this.x, this.z)) this.seen += dt;
        if (this.seen > 0.7 || d < 4.5) this.startPoint();
        else if (this.life <= 0 || d > 26) { this.hide(true); this.next = this.t + rnd(20, 35); }
        return;
      }
      if (this.state === 'point') {
        this.pt -= dt;
        if (this.pt <= 0) this.startWalk();
        return;
      }
      if (this.state === 'walk') {
        this.wt -= dt;
        const tgt = this.path && this.path[this.pi];
        if (tgt) {
          const [tx, tz] = g.map.center(tgt[0], tgt[1]);
          const dx = tx - this.x, dz = tz - this.z, dl = Math.hypot(dx, dz);
          if (dl < 0.25) this.pi++;
          else {
            const step = Math.min(dl, WALK * dt);
            this.x += dx / dl * step; this.z += dz / dl * step;
            const want = Math.atan2(dx, dz);
            this.obj.rotation.y += Math.atan2(Math.sin(want - this.obj.rotation.y), Math.cos(want - this.obj.rotation.y)) * Math.min(1, dt * 4);
            this.obj.position.set(this.x, 0, this.z);
          }
        }
        const gone = !this.r.onScreen(this.x, 1.2, this.z, 1.05) || !g.world.los(p.pos.x, p.pos.z, this.x, this.z);
        if ((gone && this.wt < 3.2) || this.wt <= 0 || !tgt) this.hide(!gone);
        return;
      }
      return;
    }
    // ---- when to come
    if (this.shown >= this.max || this.t < this.next || g.chasers.size || p.hidden || this.r.ev || g.winT >= 0) return;
    if (this.r.final && this.r.final.t <= this.r.final.dur) return;      // not during the last bell
    if (g.entities.some((e) => (e.awareness || 0) > 0.4)) return;
    const o = g.getNextObjective();
    if (!o) return;
    const m = g.map, [px, pz] = m.cellOf(p.pos.x, p.pos.z);
    // first in sight down a corridor; after a few failed tries (tight maps), round a corner close by
    const loose = (this.tries || 0) >= 3;
    for (let i = 0; i < 32; i++) {
      const c = randomReachableCell(m, Math.random, px, pz, loose ? 1 : 2, loose ? 4 : 6);
      if (!c) continue;
      const [x, z] = m.center(c[0], c[1]);
      const d = Math.hypot(x - p.pos.x, z - p.pos.z);
      if (this.r.onScreen(x, 1.2, z, 1.1)) continue;
      if (loose ? (d < 3.5 || d > 11) : (d < 5 || d > 16 || !m.los(p.pos.x, p.pos.z, x, z))) continue;
      if (g.entities.some((e) => Math.hypot(e.pos.x - x, e.pos.z - z) < 8)) continue;
      if (this.r.maya && Math.hypot(this.r.maya.x - x, this.r.maya.z - z) < 6) continue;
      if (!this.show(x, z, Math.atan2(p.pos.x - x, p.pos.z - z))) break;
      this.state = 'wait'; this.seen = 0; this.life = 40; this.obj_ = o; this.tries = 0; this.wh = 5;
      g.audio.whisper({ x, y: 1.2, z }, 0.35);
      return;
    }
    this.tries = (this.tries || 0) + 1;
    this.next = this.t + 3;
  }

  startPoint() {
    const g = this.g;
    const o = g.getNextObjective() || this.obj_;
    this.state = 'point'; this.pt = 2.6;
    this.shown++;
    g.stats.violaHints = (g.stats.violaHints || 0) + 1;
    // turn toward the way she will go (the next waypoint: stairs, lift or the target itself)
    const nx = o ? o.navX : this.x, nz = o ? o.navZ : this.z;
    const [sx, sz] = g.map.cellOf(this.x, this.z), [tx, tz] = g.map.cellOf(nx, nz);
    this.path = findPath(g.map, sx, sz, tx, tz, 'entity') || [];
    this.pi = 0;
    const first = this.path[0] ? g.map.center(this.path[0][0], this.path[0][1]) : [nx, nz];
    this.obj.rotation.y = Math.atan2(first[0] - this.x, first[1] - this.z) + 0.35;   // body angled, the clip turns her head the rest
    this.play('Point', true, 0.25);
    const intro = !this.metOnce && VIOLA.meet[this.id];
    this.metOnce = true;
    const say = (t, dur) => g.hud.caption(t, dur, 2);
    this.next = this.t + rnd(85, 140);       // the next visit, a while later
    if (o) this.last = this.hintText(o);
    if (intro) { say(intro, 5); if (o) g.schedule(4.2, () => say(this.hintText(o), 6)); }
    else if (o) say(this.hintText(o), 6);
    // v2.20 on her last visit of the chapter she tells a piece of her own story
    const mem = this.shown >= this.max && VIOLA.memory && VIOLA.memory[this.id];
    if (mem) { this.pt = 3.4; g.schedule(intro ? 10.5 : 6.3, () => { if (g.player.alive && !g.chasers.size) { say(mem, 7); g.stats.violaMemory = this.id; } }); }
    g.audio.whisper({ x: this.x, y: 1.4, z: this.z }, 0.5);
  }

  startWalk() {
    this.state = 'walk'; this.wt = 6.5;
    this.play('Walk', false, 0.4);
    if (!this.path || !this.path.length) this.hide(true);
  }

  dispose() { this.hide(false); if (this.warmObj && this.warmObj.parent) this.warmObj.parent.remove(this.warmObj); this.warmObj = null; this.root = null; }
}
