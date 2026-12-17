// The finale: the last emergency door opens on Kelas 3-C, the Hellroom itself.
// A short directed scene in its own little world (classroom from the Blender props,
// Jojo from blender/props15.py, Maya from props16.py), seen through the handycam, with one choice:
//   leave - walk past him into the morning            -> BEL TERAKHIR
//   call  - call his name; with all six tapes and six residents on film he remembers -> PULANG
//           without them he does not                  -> HADIR
// The game hands over the renderer: Game.update/render forward to this while state === 'finale'.
import * as THREE from 'three';
import { cloneWithBake } from './level/builder.js';
import { applyEntityLook, lookIndex } from './render/entityLook.js';
import { FINALE } from './story.js';

const W = 10, D = 10, H = 3.2;        // room: x -5..5, z -5..5; chalkboard at z = +5, morning door at z = -5
const JOJO = new THREE.Vector3(1.8, 0, 1.5);   // desk no. 9 (row 2, column 4)
const smooth = (t) => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };
const lerp3 = (a, b, t, out) => out.set(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t);

export class Finale {
  constructor(game, { proof, tapes, films, needT, needF, onEnd }) {
    this.g = game; this.proof = proof; this.onEnd = onEnd;
    this.tapes = tapes; this.films = films; this.needT = needT; this.needF = needF;
    this.t = 0; this.phase = 'enter'; this.pt = 0; this.ending = null;
    this.scene = new THREE.Scene();
    this.scene.fog = new THREE.FogExp2(0x05060a, 0.06);
    this.cam = new THREE.PerspectiveCamera(60, game.camera.aspect, 0.05, 40);
    this.look = new THREE.Vector3(); this._p = new THREE.Vector3(); this._l = new THREE.Vector3();
    this.build();
    this.ui = document.getElementById('finale');
    this.linesEl = document.getElementById('finale-lines');
    this.choiceEl = document.getElementById('finale-choice');
    this.linesEl.innerHTML = ''; this.choiceEl.classList.add('hidden');
    this.ui.classList.remove('hidden'); document.body.classList.add('in-finale');
    this.queue(FINALE.enter, 0.8, 2.9);
    const A = game.audio; A.setAmbience(false);
    A.schoolBell({ x: 0, y: 2.6, z: 4.5 });
    this.toggle = 0;
  }

  // ------------------------------------------------------------------ world
  build() {
    const g = this.g, S = this.scene, M = g.assets.models, T = g.assets.textures;
    const surf = (tex, rx, ry, col = 0xffffff) => {
      const t = T[tex] ? T[tex].clone() : null;
      if (t) { t.needsUpdate = true; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.colorSpace = THREE.SRGBColorSpace; }
      return new THREE.MeshLambertMaterial({ map: t, color: col });
    };
    const plane = (w, h, mat, pos, rot) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat); m.position.set(...pos); m.rotation.set(...rot); S.add(m); return m; };
    plane(W, D, surf('floor_classroom', 4, 4, 0xb8b0a4), [0, 0, 0], [-Math.PI / 2, 0, 0]);
    plane(W, D, surf('ceiling_tile', 5, 5, 0x9a968c), [0, H, 0], [Math.PI / 2, 0, 0]);
    const wall = surf('wall_classroom', 3, 1, 0xa49c8e);
    plane(W, H, wall, [0, H / 2, D / 2], [0, Math.PI, 0]);
    plane(D, H, wall, [-W / 2, H / 2, 0], [0, Math.PI / 2, 0]);
    plane(D, H, wall, [W / 2, H / 2, 0], [0, -Math.PI / 2, 0]);
    // back wall with the doorway to the morning (gap 1.3 m wide at x = 0)
    const back = (x0, x1) => plane(x1 - x0, H, wall, [(x0 + x1) / 2, H / 2, -D / 2], [0, 0, 0]);
    back(-W / 2, -0.65); back(0.65, W / 2);
    plane(1.3, H - 2.3, wall, [0, 2.3 + (H - 2.3) / 2, -D / 2], [0, 0, 0]);
    // beyond the doorway: a short corridor washed in morning light (its far wall is the glow)
    this.doorGlow = new THREE.MeshBasicMaterial({ color: 0xfff4dc });
    plane(3.2, H, this.doorGlow, [0, H / 2, -9], [0, 0, 0]);
    const lit = new THREE.MeshBasicMaterial({ color: 0xcfc2aa });
    plane(4, H, lit, [-1.6, H / 2, -7], [0, Math.PI / 2, 0]);
    plane(4, H, lit, [1.6, H / 2, -7], [0, -Math.PI / 2, 0]);
    plane(3.2, 4, new THREE.MeshBasicMaterial({ color: 0xe6dcc8 }), [0, H, -7], [Math.PI / 2, 0, 0]);
    // light spilling in from the doorway
    this.dayLight = new THREE.SpotLight(0xffe8c8, 6, 14, 0.75, 0.6, 1.4);
    this.dayLight.position.set(0, 2.1, -D / 2 - 0.3); this.dayLight.target.position.set(0, 0, 1.5);
    S.add(this.dayLight, this.dayLight.target);
    // a cold, failing tube over the desks + a faint moon fill
    this.tube = new THREE.PointLight(0xc8d8ff, 2.2, 9, 1.6); this.tube.position.set(1.2, 2.9, 1.0); S.add(this.tube);
    this.fill = new THREE.HemisphereLight(0x3a4660, 0x120e0a, 0.35); S.add(this.fill);
    this.camLight = new THREE.PointLight(0xfff0d8, 0.9, 5, 2); S.add(this.camLight);   // the handycam's lamp
    const put = (k, x, z, ry = 0, y = 0, bake = 0.22) => { if (!M[k]) return null; const o = cloneWithBake(M[k], [bake, 0]); o.position.set(x, y, z); o.rotation.y = ry; S.add(o); return o; };
    // 31 desks: 6 rows of 5, one more at the back; no. 9 is Jojo's
    this.desks = [];
    let n = 0;
    for (let r = 0; r < 6; r++) for (let c = 0; c < 5; c++) { n++; this.desks.push(put('student_desk', -3.6 + c * 1.8, 2.6 - r * 1.1)); }
    put('student_desk', -3.6, 2.6 - 6 * 1.1);
    // a few desks pushed crooked, one chair fallen
    this.desks.forEach((d, i) => { if (d && (i * 7) % 5 === 0) d.rotation.y = (i % 2 ? 1 : -1) * 0.12; });
    put('chair_fallen', -1.0, -2.4, 0.8);
    put('teacher_desk', -2.2, 3.9, Math.PI);
    put('wall_clock', 2.6, 5 - 0.03, Math.PI, 2.55);
    for (const [x, z] of [[-2.4, 2], [2.4, 2], [-2.4, -2], [2.4, -2]]) put('ceiling_light', x, z, 0, H, 0.3);
    put('chalkboard', 0, 5 - 0.03, Math.PI);
    // chalk on the board: a canvas we can rewrite
    this.board = document.createElement('canvas'); this.board.width = 1024; this.board.height = 400;
    this.boardTex = new THREE.CanvasTexture(this.board); this.boardTex.colorSpace = THREE.SRGBColorSpace;
    const bm = new THREE.MeshBasicMaterial({ map: this.boardTex, transparent: true, depthWrite: false });
    const bp = plane(3.0, 1.15, bm, [0, 1.53, 5 - 0.1], [0, Math.PI, 0]); bp.renderOrder = 2;
    this.chalk('HADIR 31  ·  PULANG 0');
    // the handycam on the teacher's desk, its REC lamp blinking
    this.cam1 = put('item_handycam', -2.0, 3.85, Math.PI * 0.85, 0.77, 0.4);
    this.rec = this.cam1 && this.cam1.getObjectByName('Rec');
    // Jojo: head down at desk no. 9
    this.boy = put('boy_seated', JOJO.x, JOJO.z, 0, 0, 0.3);
    this.boyStand = put('boy_stand', JOJO.x - 0.75, JOJO.z + 0.15, Math.PI * 0.1, 0, 0.45);
    if (this.boyStand) this.boyStand.visible = false;
    // what he is when he does not remember
    if (M.entity_pale) {
      this.pale = applyEntityLook(cloneWithBake(M.entity_pale, [0.4, 0], 0, lookIndex));
      this.pale.position.set(JOJO.x - 0.75, 0.74, JOJO.z - 0.45); this.pale.rotation.y = 1.0; this.pale.scale.setScalar(0.75);   // crouched on his desk, face towards you this.pale.visible = false;
      this.pale.traverse((o) => { if (o.isMesh) o.frustumCulled = false; });
      S.add(this.pale);
      this.mixer = new THREE.AnimationMixer(this.pale);
      const clips = this.g.assets.animations.entity_pale || [];
      const idle = clips.find((c) => /idle/i.test(c.name)) || clips[0];
      if (idle) this.mixer.clipAction(idle).play();
    }
    // the rest of 3-C: faceless figures in the corridor beyond the door (they turn in PULANG)
    this.figs = [];
    for (let i = 0; i < 5; i++) {
      const f = put(i % 2 ? 'figure_stand' : 'figure_kneel', -1.1 + i * 0.55, -6.6 - (i % 2) * 0.9, 0, 0, 0.5);
      if (f) { f.rotation.y = Math.PI / 2 + (i - 2) * 0.4; this.figs.push(f); }
    }
    // Maya waits in the corridor, just past the doorway, facing in
    this.maya = put('maya_half', 0.95, -5.8, -0.35, 0, 0.5);
    // the corridor beyond: a floor so the figures stand on something in the light
    plane(3.2, 4, new THREE.MeshBasicMaterial({ color: 0xd8cbb4 }), [0, 0.001, -7], [-Math.PI / 2, 0, 0]);
  }

  chalk(text, sub = '') {
    const c = this.board, x = c.getContext('2d');
    x.clearRect(0, 0, c.width, c.height);
    x.fillStyle = 'rgba(235,235,225,0.88)'; x.textAlign = 'center'; x.textBaseline = 'middle';
    x.font = 'bold 92px "Courier New", monospace';
    x.save(); x.translate(512, 170); x.rotate(-0.02); x.fillText(text, 0, 0); x.restore();
    if (sub) { x.font = '52px "Courier New", monospace'; x.fillText(sub, 512, 300); }
    this.boardTex.needsUpdate = true;
  }

  // ------------------------------------------------------------------ text
  queue(lines, start, gap) {
    this.lineQ = lines.map((txt, i) => ({ at: this.t + start + i * gap, txt }));
  }
  showLine(txt) {
    const p = document.createElement('p'); p.textContent = txt;
    this.linesEl.appendChild(p);
    while (this.linesEl.children.length > 3) this.linesEl.firstChild.remove();
  }

  choose(kind) {
    if (this.phase !== 'choice') return;
    this.choiceEl.classList.add('hidden');
    this.linesEl.innerHTML = '';
    this.ending = kind === 'leave' ? 'leave' : this.proof ? 'home' : 'stay';
    this.phase = this.ending; this.pt = 0;
    const E = FINALE.endings[this.ending];
    this.queue(E.lines, kind === 'leave' ? 1.5 : 1.0, 3.4);
    this.endAt = 1.0 + E.lines.length * 3.4 + 2.5;
    const A = this.g.audio, V = this.g.voice;
    if (kind === 'call') { A.whisper({ x: JOJO.x, y: 1, z: JOJO.z }, 0.6); if (V) V.play('finale_call', { delay: 0.1 }); }
    else if (V) V.play('finale_leave', { delay: 0.6 });
    if (this.ending === 'home' && V) V.play('ending_true', { delay: 9 });
    if (this.ending === 'stay' && V) V.play('finale_stay', { delay: 7 });
  }

  showChoice() {
    this.phase = 'choice';
    const box = this.choiceEl; box.innerHTML = '';
    const mk = (label, kind, hint) => {
      const b = document.createElement('button'); b.textContent = label; b.className = kind === 'call' ? 'primary' : '';
      b.onclick = () => this.choose(kind);
      const wrap = document.createElement('div'); wrap.className = 'fin-opt'; wrap.appendChild(b);
      if (hint) { const s = document.createElement('small'); s.textContent = hint; wrap.appendChild(s); }
      box.appendChild(wrap); return b;
    };
    const call = mk(FINALE.choiceCall, 'call', this.proof ? '' : FINALE.callHint(this.tapes, this.films, this.needT, this.needF));
    mk(FINALE.choiceLeave, 'leave');
    box.classList.remove('hidden');
    if (this.g.input.unlock) try { this.g.input.unlock(); } catch (_) { /* pointer lock may not be held */ }
    setTimeout(() => call.focus({ preventScroll: true }), 50);
  }

  // ------------------------------------------------------------------ direction
  update(dt) {
    this.t += dt; this.pt += dt;
    const t = this.t, pt = this.pt;
    if (this.mixer) this.mixer.update(dt);
    if (this.lineQ) while (this.lineQ.length && this.lineQ[0].at <= t) this.showLine(this.lineQ.shift().txt);
    if (this.rec) this.rec.visible = Math.sin(t * 5) > -0.2;
    // the tube light dies and comes back; the handheld lamp breathes
    const flick = Math.sin(t * 17) * Math.sin(t * 3.1) > 0.55 ? 0.15 : 1;
    this.tube.intensity = 2.2 * flick * (this.ending === 'home' ? Math.max(0, 1 - pt / 8) : 1);
    const sway = (k) => Math.sin(t * 0.9 + k) * 0.03 + Math.sin(t * 2.3 + k * 2) * 0.012;
    const P = this._p, L = this._l;
    const U = this.g.vhs.uniforms;
    if (this.phase === 'enter' || this.phase === 'choice') {
      const k = smooth(t / 9);
      lerp3([4.4, 1.62, 4.3], [3.3, 1.58, 3.0], k, P);
      lerp3([2.2, 1.0, 2.6], [JOJO.x, 0.55, JOJO.z], k, L);
      if (this.phase === 'enter' && t > 0.8 + FINALE.enter.length * 2.9 + 0.6) this.showChoice();
      U.uWhite.value = 0; U.uFade.value = Math.max(0, 1 - t / 1.5);
    } else if (this.ending === 'leave') {
      // walk down the aisle past desk no. 9, into the doorway
      const k = smooth(pt / 14);
      if (k < 0.5) { lerp3([3.3, 1.58, 3.0], [2.7, 1.6, 0.4], k * 2, P); lerp3([JOJO.x, 0.85, JOJO.z], [0, 1.4, -5], k * 2, L); }
      else { lerp3([2.7, 1.6, 0.4], [0, 1.6, -4.7], (k - 0.5) * 2, P); L.set(0, 1.4, -6); }
      this.dayLight.intensity = 6 + pt * 0.6;
      U.uWhite.value = smooth((pt - 10.5) / 4);
    } else if (this.ending === 'stay') {
      lerp3([3.3, 1.58, 3.0], [2.75, 1.5, 2.1], smooth(pt / 4), P);
      if (this.turned) L.set(JOJO.x - 0.25, 1.35, JOJO.z - 0.1); else L.set(JOJO.x - 0.1, 0.7, JOJO.z + 0.15);
      // on a dark flicker he is not a boy any more: he lifts his head
      if (pt > 3.2 && !this.turned) { this.turned = true; if (this.boy) this.boy.visible = false; if (this.pale) this.pale.visible = true; this.g.audio.sniff({ x: JOJO.x, y: 0.5, z: JOJO.z }); this.flash = 0.25; }
      if (this.pale && this.turned) this.pale.rotation.z = Math.sin(pt * 0.7) * 0.12;   // the head tilt, listening
      if (pt > 9) { lerp3([2.75, 1.5, 2.1], [2.75, 1.05, 1.35], smooth((pt - 9) / 3), P); L.set(JOJO.x - 0.3, 1.4, JOJO.z - 0.15); }
      if (pt > 13.5 && !this.chalked) { this.chalked = true; this.chalk('HADIR 32  ·  PULANG 0'); this.g.audio.chalkScreech({ x: 0, y: 1.5, z: 4.9 }); }
      if (pt > 13.5) L.set(0, 1.5, 5);
      this.dayLight.intensity = Math.max(0, 6 - pt * 0.5);
      this.doorGlow.color.setScalar(Math.max(0.05, 1 - pt / 12));
      U.uFade.value = smooth((pt - this.endAt + 3) / 3);
    } else if (this.ending === 'home') {
      lerp3([3.3, 1.58, 3.0], [2.9, 1.56, 2.4], smooth(pt / 5), P);
      L.set(JOJO.x - 0.2, 0.9, JOJO.z);
      // the tapes play; warm light comes in; he stands up as himself
      if (pt > 5.5 && !this.turned) { this.turned = true; if (this.boy) this.boy.visible = false; if (this.boyStand) { this.boyStand.visible = true; this.boyStand.rotation.y = 1.19; } this.flash = 0.6; this.g.audio.exhale && this.g.audio.exhale(); }
      if (this.turned) L.set(JOJO.x - 0.7, 1.35, JOJO.z + 0.15);
      if (pt > 11 && !this.chalked) { this.chalked = true; this.chalk('HADIR 31  ·  PULANG 31'); }
      if (pt > 11) {
        const k = smooth((pt - 11) / 7);
        lerp3([2.9, 1.56, 2.4], [0.3, 1.6, -3.4], k, P); L.set(0, 1.3, -8);
        // he leads: a step ahead of the camera, through the doorway into the light
        const kb = smooth((pt - 11.5) / 7);
        if (this.boyStand) { this.boyStand.position.set(JOJO.x - 0.75 + (-0.25 - (JOJO.x - 0.75)) * kb, 0, JOJO.z + 0.15 + (-6.2 - JOJO.z - 0.15) * kb); this.boyStand.rotation.y += (Math.PI - this.boyStand.rotation.y) * Math.min(1, dt * 2); }
        this.figs.forEach((f, i) => { f.rotation.y += (Math.PI - f.rotation.y) * Math.min(1, dt * (0.6 + i * 0.15)); });
      }
      this.dayLight.intensity = 6 + pt * 0.5;
      this.fill.intensity = 0.35 + Math.min(0.5, pt * 0.05);
      U.uWhite.value = smooth((pt - this.endAt + 3.5) / 3.5);
    }
    if (this.flash) { this.flash = Math.max(0, this.flash - dt); U.uFlash.value = this.flash; } else U.uFlash.value = 0;
    // handheld camera
    this.cam.position.set(P.x + sway(0), P.y + sway(1) * 0.6, P.z + sway(2));
    this.look.lerp(L, Math.min(1, dt * 2.2));
    if (t < 0.05) this.look.copy(L);
    this.cam.lookAt(this.look);
    this.camLight.position.copy(this.cam.position);
    if (this.ending && pt > this.endAt && !this.done) { this.done = true; this.finish(); }
  }

  finish() {
    this.ui.classList.add('hidden'); document.body.classList.remove('in-finale');
    const U = this.g.vhs.uniforms; U.uFlash.value = 0;
    if (this.onEnd) this.onEnd(this.ending);
  }

  render(t) {
    const g = this.g, U = g.vhs.uniforms;
    U.uDanger.value = 0; U.uChase.value = 0; U.uScare.value = 0; U.uGlitch.value = this.phase === 'stay' && this.turned ? 0.12 : 0.04;
    U.uNV.value = 0; U.uMist.value = 0; U.uBattery.value = 0.35;
    this.cam.aspect = g.camera.aspect; this.cam.updateProjectionMatrix();
    g.vhs.render(this.scene, this.cam, t);
  }

  dispose() {
    this.ui.classList.add('hidden'); document.body.classList.remove('in-finale');
    this.scene.traverse((o) => { if (o.isMesh && o.geometry && o.geometry.type === 'PlaneGeometry') o.geometry.dispose(); });
    this.boardTex.dispose();
  }
}
