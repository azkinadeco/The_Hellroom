import { hideOf } from './config.js';
const $ = (id) => document.getElementById(id);

export class HUD {
  constructor() {
    this.el = $('hud');
    this.time = $('hud-time');
    this.batt = $('hud-batt'); this.battPct = $('hud-batt-pct'); this.mode = $('hud-mode');
    this.obj = $('hud-obj');
    this.prompt = $('prompt'); this.cross = $('crosshair');
    this.stam = $('m-stamina'); this.breath = $('m-breath'); this.gaze = $('m-gaze'); this.film = $('m-film'); this.fps = $('hud-fps'); this.fpsT = 0;
    this.toastEl = $('toast'); this.toastT = 0;
    this.louvers = $('louvers');
    this.objectives = $('objectives'); this.objT = 0;
    this.captionEl = $('caption'); this.capT = 0;
    this._last = {};
    this.noiseM = $('m-noise');
    this.cue = $('breath-cue'); this.cueBar = $('breath-cue-bar'); this.cueKey = $('breath-cue-key');
    this.watch = $('hud-watch'); this.watchFill = $('watch-fill');
    this.guide = $('hud-guide');
    this.wp = $('obj-wp');
    // where the resident noticing you is: an arc round the centre of the screen
    this.aware = document.createElement('div'); this.aware.id = 'aware-ind'; this.aware.innerHTML = '<i></i>'; this.el.appendChild(this.aware);
    this.ring = $('sound-ring'); this.pings = [];
  }
  show(v) { this.el.classList.toggle('hidden', !v); }
  toast(msg, dur = 2.6) {
    this.toastEl.textContent = msg;
    this.toastEl.classList.add('show');
    this.toastT = dur;
  }
  // prio: a caption that must be read (Sekar's directions) is not overwritten by sound captions
  caption(text, dur = 2.4, prio = 0) {
    if (this.capT > 0 && (this.capPrio || 0) > prio) return;
    this.capPrio = prio;
    this.captionEl.textContent = text;
    this.captionEl.classList.add('show');
    this.capT = dur;
  }
  // a sound at screen angle a (0 = straight ahead, clockwise), loudness 0..1
  ping(a, k, resident) {
    const near = this.pings.find((q) => Math.abs(((q.a - a + Math.PI * 3) % (Math.PI * 2)) - Math.PI) < 0.35 && q.res === resident);
    if (near) { near.a = a; near.k = Math.max(near.k, k); near.t = 1.6; return; }
    this.pings.push({ a, k, res: resident, t: 1.6, el: null });
    if (this.pings.length > 8) { const o = this.pings.shift(); if (o.el) o.el.remove(); }
  }
  updateRing(dt) {
    for (const q of this.pings) {
      q.t -= dt;
      if (!q.el) { q.el = document.createElementNS('http://www.w3.org/2000/svg', 'path'); this.ring.appendChild(q.el); }
      const R = 74, w = 0.22 + q.k * 0.25, a0 = q.a - w, a1 = q.a + w;
      const P = (a) => `${(Math.sin(a) * R).toFixed(1)} ${(-Math.cos(a) * R).toFixed(1)}`;
      q.el.setAttribute('d', `M ${P(a0)} A ${R} ${R} 0 0 1 ${P(a1)}`);
      q.el.setAttribute('class', q.res ? 'res' : 'env');
      q.el.style.opacity = (Math.min(1, q.t / 0.6) * (0.35 + 0.65 * q.k)).toFixed(2);
    }
    for (const q of this.pings) if (q.t <= 0 && q.el) q.el.remove();
    this.pings = this.pings.filter((q) => q.t > 0);
  }
  drawBrains(g) {
    const layer = $('brain-layer'), list = this._brains || (this._brains = []), V = this._bv || (this._bv = new g.camera.position.constructor());
    while (list.length < g.entities.length) { const el = document.createElement('div'); el.className = 'brain'; layer.appendChild(el); list.push(el); }
    while (list.length > g.entities.length) list.pop().remove();
    g.entities.forEach((e, i) => {
      const el = list[i]; V.set(e.pos.x, 2.3, e.pos.z).project(g.camera);
      if (V.z > 1 || Math.abs(V.x) > 1.2 || Math.abs(V.y) > 1.2) { el.style.display = 'none'; return; }
      el.style.display = 'block'; el.style.left = ((V.x + 1) / 2 * 100) + '%'; el.style.top = ((1 - V.y) / 2 * 100) + '%';
      const aw = Math.min(1, e.awareness || 0), hunt = g.chasers.has(e);
      const extra = [e.form && e.form !== 'free' ? e.form : '', e.listenT > 0 ? 'mendengar' : '', e.cautious ? 'hati-hati' : '', e.intercept ? 'menghadang' : '', e.stunT > 0 ? 'silau' : '', e.culled ? 'tak digambar' : ''].filter(Boolean).join(' · ');
      el.className = 'brain' + (hunt ? ' hunt' : '');
      el.innerHTML = `${e.kind} <b>${e.state || '-'}</b>${extra ? '\n' + extra : ''}\nwaspada ${aw.toFixed(2)} · ${Math.round(e.distTo(g.player.pos))} m<i style="width:${Math.round(aw * 100)}%"></i>`;
    });
  }
  showObjectives(text, dur = 4) { this.objectives.textContent = text; this.objectives.classList.add('show'); this.objT = dur; }
  // the first time a resident is seen: its blank card turns over
  meetCard(kind, name) {
    let c = this.meetEl;
    if (!c) { c = this.meetEl = document.createElement('div'); c.className = 'meet-card'; c.innerHTML = '<span class="mc-p"></span><span><small>PENGHUNI BARU</small><b></b></span>'; this.el.appendChild(c); }
    c.querySelector('.mc-p').style.backgroundImage = `url('assets/ui/portraits/${kind}.jpg')`;
    c.querySelector('b').textContent = name;
    c.classList.remove('show'); void c.offsetWidth; c.classList.add('show');
    clearTimeout(this.meetTO); this.meetTO = setTimeout(() => c.classList.remove('show'), 3200);
  }
  _set(el, key, val, prop = 'textContent') { if (this._last[key] !== val) { this._last[key] = val; el[prop] = val; } }

  update(dt, g) {
    const p = g.player;
    const t = Math.floor(g.time);
    const hh = String(Math.floor(t / 3600)).padStart(2, '0'), mm = String(Math.floor(t / 60) % 60).padStart(2, '0'), ss = String(t % 60).padStart(2, '0');
    this._set(this.time, 'time', `${hh}:${mm}:${ss}`);
    const b = Math.ceil(p.battery);
    this._set(this.battPct, 'bp', b + '%');
    this.batt.style.width = (b / 100 * 36) + 'px';
    this.batt.parentElement.classList.toggle('low', b < 20);
    this._set(this.mode, 'mode', (p.zooming ? `ZOOM ${(g.baseFov / g.camera.fov).toFixed(1)}x  ` : '') + (p.nightVision ? 'NIGHT' : p.flashlight ? 'LAMP' : 'SP'));
    const inv = p.inventory;
    const need = g.def.fuses;
    const lines = [`SEKRING  ${g.fusesInstalled + inv.fuses}/${need}${g.fusesInstalled ? `  (${g.fusesInstalled} terpasang)` : ''}`];
    if (inv.keys) lines.push(`KUNCI    ×${inv.keys}`);
    if (inv.erasers) lines.push(`PENGHAPUS ×${inv.erasers}  [${g.input.touch ? 'LEMPAR' : g.input.keyName('throw')}]`);
    if (g.settings.mic) lines.push(g.mic && g.mic.active ? `MIK ${'▮'.repeat(Math.round((g.voiceLv || 0) * 5)).padEnd(5, '▯')}` : 'MIK —');
    if (g.radioOn !== undefined) lines.push(`RADIO ${g.radioOn ? '▮'.repeat(1 + Math.round((g.radioK || 0) * 4)).padEnd(5, '▯') : 'mati'}  [${g.input.touch ? 'RADIO' : g.input.keyName('radio')}]`);
    if (inv.wedges) lines.push(`GANJAL PINTU ×${inv.wedges}  [jongkok + ${g.input.touch ? 'AKSI' : g.input.keyName('interact')} di pintu]`);
    if (inv.alarms) lines.push(`JAM WEKER ×${inv.alarms}  [${g.input.touch ? 'WEKER' : g.input.keyName('alarm')}]`);
    document.body.classList.toggle('can-throw', inv.erasers > 0 && !p.hidden);
    document.body.classList.toggle('can-alarm', inv.alarms > 0 && !p.hidden);
    if (g.input.touch) { this.knockT = (this.knockT || 0) - dt; if (this.knockT <= 0) { this.knockT = 0.25; document.body.classList.toggle('can-knock', !!g.wallAhead()); } }
    if (g.powered) lines.push('LISTRIK MENYALA — CARI PINTU KELUAR');
    this._set(this.obj, 'obj', lines.join('\n'));

    const target = g.interactor.target;
    const label = target ? g.interactor.label(target) : '';
    const key = g.input.touch ? 'AKSI' : g.input.keyName('interact');
    const html = label ? `<b>${key}</b>${label}` : '';
    this._set(this.prompt, 'prompt', html, 'innerHTML');
    this.cross.classList.toggle('on', !!label);

    const st = p.stamina / 100;
    this.stam.classList.toggle('show', st < 0.98 && !p.hidden);
    this.stam.classList.toggle('warn', p.exhausted);
    this.stam.querySelector('i').style.width = (st * 100) + '%';
    const br = p.breath / 100;
    this.breath.classList.toggle('show', !!p.hidden);
    this.breath.classList.toggle('warn', br < 0.3);
    this.breath.querySelector('i').style.width = (br * 100) + '%';
    // the gaze meter also shows the sky eye fixing on you (BAB I yard)
    const sky = g.def && g.def.sky === 'clouds' ? (g.eyeStare || 0) : 0, gz = Math.max(g.gazeFx || 0, sky);
    if (this._last.gzl !== (sky > (g.gazeFx || 0))) { this._last.gzl = sky > (g.gazeFx || 0); this.gaze.querySelector('label').textContent = this._last.gzl ? '👁 MATA LANGIT' : '👁 DITATAP'; }
    this.gaze.classList.toggle('show', gz > 0.02);
    this.gaze.classList.toggle('warn', gz > 0.6);
    this.gaze.querySelector('i').style.width = (gz * 100) + '%';
    const showFps = !!g.settings.fps;
    if (this._last.fpsOn !== showFps) { this._last.fpsOn = showFps; this.fps.classList.toggle('hidden', !showFps); }
    if (showFps && (this.fpsT -= dt) <= 0) { this.fpsT = 0.5; this.fps.textContent = `${Math.round(1 / Math.max(g.frameEma, 1e-3))} FPS · ${Math.round(g.vhs.scale * 100)}%`; }
    const fm = g.filmFx;
    this.film.classList.toggle('show', !!fm);
    if (fm) this.film.querySelector('i').style.width = (fm.f * 100) + '%';
    const gzs = gz.toFixed(2);
    if (this._last.gz !== gzs) { this._last.gz = gzs; this.el.style.setProperty('--gaze', gzs); }
    const ov = p.hidden ? hideOf(p.hidden).overlay : null;
    this.louvers.classList.toggle('show', ov === 'louvers');
    this.louvers.classList.toggle('peek', ov === 'peek');
    document.body.classList.toggle('hiding', !!p.hidden);
    // v2.15 HUD minimal (default on Mencekam / Mimpi Buruk): no noise meter, no eye, no direction arc - you read the world instead
    const hm = g.settings.hudMode || 'auto', minimal = hm === 'min' || (hm === 'auto' && (g.diffKey === 'sulit' || g.diffKey === 'mimpi'));
    { const on = !minimal && g.settings.noiseMeter !== false && p.alive && !p.hidden, lv = Math.min(1, (g.myNoise || 0) / 20);
      this.noiseM.classList.toggle('show', on && lv > 0.02); this.noiseM.classList.toggle('loud', lv > 0.6);
      if (on) this.noiseM.querySelector('i').style.width = Math.round(lv * 100) + '%'; }
    { // a resident is at your hiding spot: hold your breath, now
      const at = p.hidden && g.entities.some((e) => e.state === 'locker' && e.lockerTarget === p.hidden && e.distTo(p.hidden) < 6);
      this._set(this.cue, 'cue', at ? 'breath-cue show' + (p.holdingBreath ? ' held' : '') : 'breath-cue', 'className');
      if (at) { this.cueBar.style.width = Math.round(p.breath / 100 * 100) + '%'; this._set(this.cueKey, 'cuek', p.holdingBreath ? 'jangan dilepas…' : g.input.touch ? 'tahan tombol NAPAS' : 'tahan ' + g.input.keyName('breath')); }
    }
    document.body.classList.toggle('panting', !!p.exhausted && !p.hidden);
    document.body.classList.toggle('focusing', !!g.focusing);
    if (this._touch !== g.input.touch) { this._touch = g.input.touch; document.body.classList.toggle('touch', !!g.input.touch); }
    { // the eye: fills as the most alert resident notices you, red while you are hunted
      let w = 0; for (const e of g.entities) w = Math.max(w, e.awareness || 0);
      const hunt = g.chasers.size > 0 || (g.fakeHunt || 0) > 0;
      // while a hunter falters the eye half-closes: that is your moment
      let lull = false; for (const e of g.chasers) if (e.lullT > 0) lull = true;
      this.watch.classList.toggle('lull', lull);
      this.watchLv = (this.watchLv || 0) + ((hunt ? 1 : Math.min(w, 1)) - (this.watchLv || 0)) * Math.min(1, dt * 8);
      const show = (hunt || this.watchLv > 0.04) && p.alive && !minimal;
      this._set(this.watch, 'wshow', show ? 'watch show' + (hunt ? ' hunt' : '') : 'watch', 'className');
      const y = (24 - 24 * this.watchLv).toFixed(1);
      if (this._last.wy !== y) { this._last.wy = y; this.watchFill.setAttribute('y', y); }
    }
    { // the direction arc: the most alert resident that is not yet hunting you, if it is out of view
      let best = null, w = 0.15;
      if (!minimal && (g.diff.warn ?? 1) > 0 && p.alive && !p.hidden && g.settings.awareArrow !== false) for (const e of g.entities) if (!g.chasers.has(e) && (e.awareness || 0) > w) { w = e.awareness; best = e; }
      if (best) {
        const cd = g.camera.getWorldDirection(this._v || (this._v = new g.camera.position.constructor())), tx = best.pos.x - p.pos.x, tz = best.pos.z - p.pos.z;
        const a = Math.atan2(-tx * cd.z + tz * cd.x, tx * cd.x + tz * cd.z);
        const deg = Math.round(a * 180 / Math.PI), op = Math.min(1, w).toFixed(2);
        if (this._last.aw !== deg + op) { this._last.aw = deg + op; this.aware.style.transform = `rotate(${deg}deg)`; this.aware.style.opacity = op; }
        this._set(this.aware, 'awc', Math.abs(a) < 0.5 ? 'front' : 'show', 'className');
      } else this._set(this.aware, 'awc', '', 'className');
    }
    if (g.input.touch) {
      const tb = this._tb || (this._tb = Object.fromEntries([...document.querySelectorAll('.tbtn')].map((b) => [b.dataset.action, b])));
      if (tb.flashlight) tb.flashlight.classList.toggle('on', !!p.flashlight && !p.nightVision);
      if (tb.nightvision) tb.nightvision.classList.toggle('on', !!p.nightVision);
      if (tb.crouch) tb.crouch.classList.toggle('on', !!p.crouched);
      if (tb.map) tb.map.classList.toggle('on', !!(g.automap && g.automap.open));
      if (tb.cameraView) tb.cameraView.classList.toggle('on', !!p.tps);
    }

    this.updateRing(dt);
    // test rooms: a label over each resident with what it is thinking
    if (g.brainView) this.drawBrains(g); else if (this._brains) { this._brains.forEach((el) => el.remove()); this._brains = null; }
    if (this.toastT > 0) { this.toastT -= dt; if (this.toastT <= 0) this.toastEl.classList.remove('show'); }
    if (this.capT > 0) { this.capT -= dt; if (this.capT <= 0) this.captionEl.classList.remove('show'); }
    if (this.objT > 0) { this._set(this.objectives, 'objtxt', g.objectiveText()); this.objT -= dt; if (this.objT <= 0) this.objectives.classList.remove('show'); }

    // Live objective guide + 3D-to-2D waypoint marker (hidden on Mimpi Buruk / noAssist)
    // (v2.14: a live arrow + metres to the goal kills the dread of not knowing where to go, so by default only on Cerita)
    const gs = g.settings.guide || 'auto', guideOn = gs === 'on' || (gs === 'auto' && g.diffKey === 'mudah');
    if (this.guide && guideOn && g.getNextObjective && p.alive && !g.diff.noAssist && g.settings.assist !== false && !g.def.training) {
      const ob = g.getNextObjective();
      if (ob) {
        const cd = g.camera.getWorldDirection(this._gv || (this._gv = new g.camera.position.constructor()));
        const tx = ob.navX - p.pos.x, tz = ob.navZ - p.pos.z;
        const dist = Math.round(Math.hypot(tx, tz));
        const ang = Math.atan2(-tx * cd.z + tz * cd.x, tx * cd.x + tz * cd.z);
        const dirs = ['↑', '↗', '→', '↘', '↓', '↙', '←', '↖'];
        const arrow = dirs[((Math.round(ang / (Math.PI / 4)) % 8) + 8) % 8];
        const flr = ob.floorK !== g.floorK ? (ob.floorK > g.floorK ? `Naik ke Lantai ${ob.floorK + 1}` : `Turun ke Lantai ${ob.floorK + 1}`) : (ob.roomName || `Lantai ${ob.floorK + 1}`);
        const html = `▸ ${ob.label}<span class="dir-arrow">${arrow} ${dist}m</span><small>${flr}${ob.floorK !== g.floorK ? ` · menuju tangga/lift` : ''}</small>`;
        this._set(this.guide, 'guideHtml', html, 'innerHTML');
        this.guide.classList.add('show');

        // Screen-space waypoint marker when on the same floor (or pointing to stairs/lift)
        if (this.wp && !p.hidden && (dist <= 22 || this.objT > 0 || ob.type === 'exit' || ob.type === 'fusebox')) {
          const V = this._wv || (this._wv = new g.camera.position.constructor());
          V.set(ob.navX, ob.navY ?? 1.25, ob.navZ).project(g.camera);
          if (V.z < 1 && Math.abs(V.x) <= 0.96 && Math.abs(V.y) <= 0.92) {
            this.wp.style.left = ((V.x + 1) * 50).toFixed(1) + '%';
            this.wp.style.top = ((1 - V.y) * 50).toFixed(1) + '%';
            const tag = ob.floorK !== g.floorK ? (ob.floorK > g.floorK ? `▲ L${ob.floorK + 1} · ${dist}m` : `▼ L${ob.floorK + 1} · ${dist}m`) : `${ob.icon} ${dist}m`;
            this._set(this.wp, 'wpTxt', tag);
            this.wp.className = 'obj-wp show' + (ob.type === 'exit' ? ' exit' : '');
          } else {
            this.wp.classList.remove('show');
          }
        } else if (this.wp) {
          this.wp.classList.remove('show');
        }
      } else {
        this.guide.classList.remove('show');
        if (this.wp) this.wp.classList.remove('show');
      }
    } else {
      if (this.guide) this.guide.classList.remove('show');
      if (this.wp) this.wp.classList.remove('show');
    }
  }
}
