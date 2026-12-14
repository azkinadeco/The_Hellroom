// Fully procedural WebAudio sound design (no audio files needed).
export class Audio {
  constructor() {
    this.ctx = null;
    this.volume = 0.8;
    this.ready = false;
    this.chase = 0;
    this._nextAmb = 8;
    this._beat = 0;
    this.onCue = null; // (kind, pos) -> subtitles
  }
  _cue(kind, pos) { if (this.onCue && pos) this.onCue(kind, pos); }

  init() {
    if (this.ctx) { if (this.ctx.state !== 'running') this.ctx.resume(); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    const ctx = this.ctx = new AC();
    this.master = ctx.createGain(); this.master.gain.value = this.volume;
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -14; comp.ratio.value = 4;
    this.master.connect(comp).connect(ctx.destination);
    this.sfx = ctx.createGain(); this.sfx.connect(this.master);
    this.amb = ctx.createGain(); this.amb.gain.value = 0;
    this.ambDuck = ctx.createGain(); this.amb.connect(this.ambDuck).connect(this.master);   // pulled down while you listen
    // hallway reverb
    this.verb = ctx.createConvolver();
    this.verb.buffer = this._impulse(2.6, 2.2);
    this.verbIn = ctx.createGain(); this.verbIn.gain.value = 0.5;
    this.verbIn.connect(this.verb).connect(this.master);
    this.noiseBuf = this._noise(2, 'white');
    this.brownBuf = this._noise(4, 'brown');
    this._startAmbience();
    this._startChaseBed();
    this._startTension();
    this.ready = true;
    if (this._themeWanted !== undefined) this.setTheme(this._themeWanted);
  }

  // A held cluster under everything: silent while nobody has noticed you, a low beating
  // drone as a resident starts to, a thin high string on top when it is about to.
  _startTension() {
    const ctx = this.ctx;
    this.tension = ctx.createGain(); this.tension.gain.value = 0; this.tension.connect(this.master);
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 900; lp.connect(this.tension);
    this.tensionLP = lp;
    for (const [f, type, v] of [[55, 'sawtooth', 0.22], [55 * 1.0595, 'sawtooth', 0.16], [82.4, 'triangle', 0.2]]) {   // a semitone rub
      const o = ctx.createOscillator(); o.type = type; o.frequency.value = f;
      const g = ctx.createGain(); g.gain.value = v; o.connect(g).connect(lp); o.start();
    }
    this.tensionHi = ctx.createGain(); this.tensionHi.gain.value = 0; this.tensionHi.connect(this.master);
    for (const f of [1244.5, 1318.5]) {
      const o = ctx.createOscillator(); o.type = 'sine'; o.frequency.value = f;
      const lfo = ctx.createOscillator(), lg = ctx.createGain(); lfo.frequency.value = 5.5 + Math.random(); lg.gain.value = 6; lfo.connect(lg).connect(o.frequency); lfo.start();
      const g = ctx.createGain(); g.gain.value = 0.5; o.connect(g).connect(this.tensionHi); o.start();
    }
    this.watchLv = 0;
  }
  // thunder: a crack and a long low roll
  thunder(vol = 1) {
    if (!this.ready) return;
    const ctx = this.ctx, t = this.t, src = ctx.createBufferSource(); src.buffer = this.brownBuf;
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.setValueAtTime(900, t); lp.frequency.exponentialRampToValueAtTime(120, t + 4);
    const g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.5 * vol, t + 0.06); g.gain.exponentialRampToValueAtTime(0.0001, t + 5.5);
    src.connect(lp).connect(g).connect(this.master); src.start(t, Math.random() * 2); src.stop(t + 5.6);
    this._thud(null, t, 0.35 * vol);
  }
  // rain: a filtered noise bed, louder the more open sky is round the listener
  setRain(v, dt) {
    if (!this.ready) return;
    if (!this.rain) {
      const ctx = this.ctx, src = ctx.createBufferSource(); src.buffer = this.noiseBuf; src.loop = true;
      const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = 900;
      const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 6500;
      this.rain = ctx.createGain(); this.rain.gain.value = 0; this.rainLP = lp;
      src.connect(hp).connect(lp).connect(this.rain).connect(this.master); src.start();
      // big drops on the roof: brown noise, low
      const s2 = ctx.createBufferSource(); s2.buffer = this.brownBuf; s2.loop = true; const g2 = ctx.createGain(); g2.gain.value = 0.6; s2.connect(g2).connect(this.rain); s2.start();
      this.rainLv = 0;
    }
    this.rainLv += (v - this.rainLv) * Math.min(1, dt * 1.5);
    this.rain.gain.setTargetAtTime(this.rainLv * 0.11 * (1 - 0.6 * (this.focusLv || 0)), this.t, 0.2);
    this.rainLP.frequency.setTargetAtTime(1800 + this.rainLv * 5000, this.t, 0.3);   // muffled from indoors
  }
  // 0..1: how close the most alert resident is to noticing you (the chase bed takes over at 1)
  setWatch(w, chase, dt) {
    if (!this.ready || !this.tension) return;
    this.watchLv += (w - this.watchLv) * Math.min(1, dt * 3);
    const a = chase ? 0 : this.watchLv;
    this.tension.gain.setTargetAtTime(Math.pow(a, 1.3) * 0.075, this.t, 0.25);
    this.tensionLP.frequency.setTargetAtTime(250 + a * 1400, this.t, 0.3);
    this.tensionHi.gain.setTargetAtTime(a > 0.55 ? (a - 0.55) / 0.45 * 0.018 : 0, this.t, 0.2);
  }

  setVolume(v) { this.volume = v; if (this.master) this.master.gain.value = v; }
  suspend() { if (this.ctx && this.ctx.state === 'running') this.ctx.suspend(); }
  resume() { if (this.ctx && this.ctx.state !== 'running') this.ctx.resume(); }
  get t() { return this.ctx.currentTime; }

  _noise(sec, kind) {
    const ctx = this.ctx, len = sec * ctx.sampleRate;
    const b = ctx.createBuffer(1, len, ctx.sampleRate), d = b.getChannelData(0);
    let last = 0;
    for (let i = 0; i < len; i++) {
      const w = Math.random() * 2 - 1;
      if (kind === 'brown') { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; } else d[i] = w;
    }
    return b;
  }
  _impulse(sec, decay) {
    const ctx = this.ctx, len = sec * ctx.sampleRate;
    const b = ctx.createBuffer(2, len, ctx.sampleRate);
    for (let c = 0; c < 2; c++) {
      const d = b.getChannelData(c);
      for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay) * (i < 400 ? i / 400 : 1);
    }
    return b;
  }

  // ---------- routing helpers ----------
  _out(pos, wet = 0.35) {
    const g = this.ctx.createGain();
    let node = g;
    if (pos) {
      // behind walls the sound comes round through doorways: duller and quieter (game sets this.occlude)
      const k = this.occlude ? this.occlude(pos) : 1;
      if (k < 0.98) {
        const lp = this.ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 500 + k * k * 9000; lp.Q.value = 0.5;
        const og = this.ctx.createGain(); og.gain.value = 0.35 + 0.65 * k;
        g.connect(lp).connect(og); node = og;
      }
      const p = this.ctx.createPanner();
      p.panningModel = 'HRTF'; p.distanceModel = 'inverse';
      p.refDistance = 2.0; p.maxDistance = 60; p.rolloffFactor = 1.4;
      if (p.positionX) { p.positionX.value = pos.x; p.positionY.value = pos.y ?? 1.5; p.positionZ.value = pos.z; }
      else p.setPosition(pos.x, pos.y ?? 1.5, pos.z);
      node.connect(p); node = p;
    }
    node.connect(this.sfx);
    if (wet > 0) { const w = this.ctx.createGain(); w.gain.value = wet; node.connect(w).connect(this.verbIn); }
    return g;
  }
  _env(g, t0, a, peak, d, sustain = 0) {
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(Math.max(peak, 0.0002), t0 + a);
    g.gain.exponentialRampToValueAtTime(Math.max(sustain, 0.0001), t0 + a + d);
  }
  _noiseSrc(buf = this.noiseBuf) { const s = this.ctx.createBufferSource(); s.buffer = buf; s.loop = true; return s; }
  _osc(type, f) { const o = this.ctx.createOscillator(); o.type = type; o.frequency.value = f; return o; }
  _filter(type, f, q = 1) { const b = this.ctx.createBiquadFilter(); b.type = type; b.frequency.value = f; b.Q.value = q; return b; }

  updateListener(cam) {
    if (!this.ready) return;
    const l = this.ctx.listener, p = cam.position;
    const f = { x: -Math.sin(cam.rotation.y), z: -Math.cos(cam.rotation.y) };
    if (l.positionX) {
      l.positionX.value = p.x; l.positionY.value = p.y; l.positionZ.value = p.z;
      l.forwardX.value = f.x; l.forwardY.value = 0; l.forwardZ.value = f.z;
      l.upX.value = 0; l.upY.value = 1; l.upZ.value = 0;
    } else { l.setPosition(p.x, p.y, p.z); l.setOrientation(f.x, 0, f.z, 0, 1, 0); }
  }

  // ---------- ambience ----------
  _startAmbience() {
    const ctx = this.ctx;
    // fluorescent ballast hum
    const hum = ctx.createGain(); hum.gain.value = 0.022; hum.connect(this.amb);
    for (const [f, g] of [[120, 1], [240, 0.35], [360, 0.12]]) {
      const o = this._osc('sine', f), gg = ctx.createGain(); gg.gain.value = g;
      o.connect(gg).connect(hum); o.start();
    }
    const hiss = this._noiseSrc(), hf = this._filter('bandpass', 7000, 0.6), hg = ctx.createGain();
    hg.gain.value = 0.01; hiss.connect(hf).connect(hg).connect(this.amb); hiss.start();
    // room tone
    const room = this._noiseSrc(this.brownBuf), rf = this._filter('lowpass', 260), rg = ctx.createGain();
    rg.gain.value = 0.11; room.connect(rf).connect(rg).connect(this.amb); room.start();
    this.humGain = hum;
  }
  // swimming pool: water lapping + echoing drips layered on the ambience bus
  setPool(on) {
    if (!this.ready) { this._poolWanted = on; return; }
    if (!this.poolGain) {
      const ctx = this.ctx;
      this.poolGain = ctx.createGain(); this.poolGain.gain.value = 0; this.poolGain.connect(this.amb);
      const lap = this._noiseSrc(this.brownBuf), lf = this._filter('lowpass', 520, 0.7), lg = ctx.createGain();
      lg.gain.value = 0.12; lap.connect(lf).connect(lg).connect(this.poolGain); lap.start();
      const lfo = this._osc('sine', 0.23), lfg = ctx.createGain(); lfg.gain.value = 0.07; lfo.connect(lfg).connect(lg.gain); lfo.start();
      const wet = ctx.createGain(); wet.gain.value = 0.6; this.poolGain.connect(wet).connect(this.verbIn);
    }
    this.poolOn = on;
    this.poolGain.gain.setTargetAtTime(on ? 1 : 0, this.t, 0.5);
  }
  // per-map ambience: pool water, distant slowed mall music, louder backroom hum
  setTheme(theme) {
    if (!this.ready) { this._themeWanted = theme; return; }
    this.setPool(theme === 'pool');
    if (this.humGain) this.humGain.gain.setTargetAtTime(theme === 'backroom' ? 0.06 : 0.022, this.t, 0.5);
    if (theme === 'mall' && !this.mallGain) {
      const ctx = this.ctx;
      this.mallGain = ctx.createGain(); this.mallGain.gain.value = 0;
      const lp = this._filter('lowpass', 900, 0.5);
      lp.connect(this.mallGain); this.mallGain.connect(this.amb);
      const wet = ctx.createGain(); wet.gain.value = 1.2; this.mallGain.connect(wet).connect(this.verbIn);
      this.mallOsc = [0, 1, 2].map(() => { const o = this._osc('triangle', 220); const g = ctx.createGain(); g.gain.value = 0.33; o.connect(g).connect(lp); o.start(); return o; });
      this.mallStep = 0;
    }
    if (this.mallGain) this.mallGain.gain.setTargetAtTime(theme === 'mall' ? 0.05 : 0, this.t, 1.5);
    this.theme = theme;
  }
  // called every few seconds: next chord of a slow, slightly detuned muzak loop
  mallChord() {
    if (!this.ready || !this.mallOsc || this.theme !== 'mall') return;
    const chords = [[261.6, 329.6, 392], [220, 261.6, 329.6], [174.6, 220, 261.6], [196, 246.9, 293.7]];
    const c = chords[this.mallStep++ % chords.length];
    this.mallOsc.forEach((o, i) => o.frequency.setTargetAtTime(c[i] * 0.94 * (1 + (Math.random() - 0.5) * 0.006), this.t, 0.6));
  }
  drip() {
    if (!this.ready || !this.poolOn) return;
    const t = this.t, f = 900 + Math.random() * 900;
    const o = this._osc('sine', f), g = this.ctx.createGain(); g.gain.value = 0.0001;
    o.frequency.setValueAtTime(f, t); o.frequency.exponentialRampToValueAtTime(f * 2.2, t + 0.06);
    g.connect(this.poolGain); o.connect(g); this._env(g, t, 0.003, 0.05, 0.12); o.start(t); o.stop(t + 0.2);
  }
  // a splash somewhere else (a resident wading)
  splashAt(pos, vol = 0.7) {
    if (!this.ready) return;
    this._cue('squelch', pos);
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('bandpass', 1200 + Math.random() * 700, 0.9), g = this._out(pos, 0.5);
    f.frequency.exponentialRampToValueAtTime(450, t + 0.25);
    src.connect(f).connect(g); this._env(g, t, 0.01, 0.4 * vol, 0.3); src.start(t, Math.random()); src.stop(t + 0.35);
  }
  splash(vol = 0.7) {
    if (!this.ready) return;
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('bandpass', 1400 + Math.random() * 900, 0.9), g = this._out(null, 0.5);
    f.frequency.exponentialRampToValueAtTime(500, t + 0.25);
    src.connect(f).connect(g); this._env(g, t, 0.01, 0.35 * vol, 0.28); src.start(t, Math.random()); src.stop(t + 0.35);
    const o = this._osc('sine', 260 + Math.random() * 80), og = this._out(null, 0.3);
    o.frequency.exponentialRampToValueAtTime(140, t + 0.12); o.connect(og); this._env(og, t, 0.005, 0.12 * vol, 0.1); o.start(t); o.stop(t + 0.15);
  }
  setAmbience(on) {
    if (!this.ready) return;
    this.amb.gain.setTargetAtTime(on ? 1 : 0, this.t, 0.8);
  }
  _startChaseBed() {
    const ctx = this.ctx;
    this.chaseGain = ctx.createGain(); this.chaseGain.gain.value = 0; this.chaseGain.connect(this.master);
    const lp = this._filter('lowpass', 420, 2);
    lp.connect(this.chaseGain);
    for (const f of [41.2, 43.65, 61.7]) {
      const o = this._osc('sawtooth', f); const g = ctx.createGain(); g.gain.value = 0.08;
      o.connect(g).connect(lp); o.start();
    }
    const lfo = this._osc('sine', 2.2), lg = ctx.createGain(); lg.gain.value = 260;
    lfo.connect(lg).connect(lp.frequency); lfo.start();
  }

  // per-frame update: heartbeat, chase bed, random distant events
  update(dt, fear, chase, pos) {
    if (!this.ready) return;
    this.chase += (chase - this.chase) * Math.min(1, dt * 2);
    this.chaseGain.gain.setTargetAtTime(this.chase * 0.55, this.t, 0.3);
    if (fear > 0.15) {
      this._beat -= dt;
      if (this._beat <= 0) {
        this._beat = 60 / (70 + fear * 100);
        this.heartbeat(Math.min(1, fear));
        if (this.onBeat) this.onBeat(fear);
      }
    }
    this._nextAmb -= dt;
    if (this._nextAmb <= 0) {
      this._nextAmb = 18 + Math.random() * 30;
      const ang = Math.random() * Math.PI * 2, d = 18 + Math.random() * 15;
      const p = pos ? { x: pos.x + Math.cos(ang) * d, y: 2, z: pos.z + Math.sin(ang) * d } : null;
      const r = Math.random();
      if (r < 0.25) this.schoolBell(p);
      else if (r < 0.5) this.doorSlam(p);
      else if (r < 0.7) this.lockerClang(p, 0.5);
      else if (r < 0.85) this.distantSteps(p);
      else this.chalkScreech(p);
    }
  }

  // ---------- one-shots ----------
  footstep(kind, surf = 'tile') {
    if (!this.ready) return;
    const sv = surf === 'carpet' ? 0.45 : surf === 'tile' ? 1.1 : 0.9;
    const t = this.t, vol = (kind === 'sprint' ? 0.32 : kind === 'crouch' ? 0.07 : 0.17) * sv;
    const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter(surf === 'carpet' ? 'lowpass' : 'bandpass', surf === 'carpet' ? 500 : surf === 'wood' ? 700 + Math.random() * 300 : 1100 + Math.random() * 500, 1.1);
    const g = this._out(null, surf === 'tile' ? 0.45 : surf === 'carpet' ? 0.05 : 0.25);
    src.connect(f).connect(g);
    this._env(g, t, 0.004, vol, 0.09);
    src.start(t, Math.random()); src.stop(t + 0.15);
    const o = this._osc('sine', 85 + Math.random() * 20), og = this._out(null, 0.1);
    o.connect(og); this._env(og, t, 0.004, vol * 0.8, 0.08); o.start(t); o.stop(t + 0.12);
  }
  heavyStep(pos, vol = 0.5) {
    if (!this.ready) return;
    this._cue('step', pos);
    const t = this.t;
    const o = this._osc('sine', 60 + Math.random() * 10), g = this._out(pos, 0.4);
    o.connect(g); this._env(g, t, 0.005, vol, 0.18); o.start(t); o.stop(t + 0.25);
    const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('lowpass', 600), g2 = this._out(pos, 0.4);
    src.connect(f).connect(g2); this._env(g2, t, 0.003, vol * 0.6, 0.1); src.start(t, Math.random()); src.stop(t + 0.15);
  }
  heartbeat(f) {
    const t = this.t;
    for (const [dt, v] of [[0, 1], [0.16, 0.65]]) {
      const o = this._osc('sine', 52), g = this._out(null, 0);
      o.frequency.setValueAtTime(70, t + dt); o.frequency.exponentialRampToValueAtTime(40, t + dt + 0.12);
      o.connect(g); this._env(g, t + dt, 0.01, 0.35 * v * (0.4 + f * 0.6), 0.14); o.start(t + dt); o.stop(t + dt + 0.2);
    }
  }
  whistle(pos) {
    if (!this.ready) return;
    this._cue('whistle', pos);
    const t = this.t, g = this._out(pos, 0.6);
    const o = this._osc('sine', 2750), trem = this._osc('square', 28), tg = this.ctx.createGain();
    tg.gain.value = 140; trem.connect(tg).connect(o.frequency);
    const o2 = this._osc('sine', 3300); const g2 = this.ctx.createGain(); g2.gain.value = 0.3;
    o.connect(g); o2.connect(g2).connect(g); trem.frequency.setValueAtTime(28, t);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.32, t + 0.03);
    g.gain.setValueAtTime(0.32, t + 0.5);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.62);
    g.gain.setValueAtTime(0.0001, t + 0.7);
    g.gain.exponentialRampToValueAtTime(0.32, t + 0.74);
    g.gain.setValueAtTime(0.32, t + 1.4);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 1.55);
    for (const n of [o, o2, trem]) { n.start(t); n.stop(t + 1.6); }
  }
  scrape(pos, dur = 0.5, vol = 0.25) {
    if (!this.ready) return;
    this._cue('scrape', pos);
    const t = this.t, src = this._noiseSrc(), f = this._filter('bandpass', 500, 4), g = this._out(pos, 0.4);
    f.frequency.setValueAtTime(380, t); f.frequency.linearRampToValueAtTime(700 + Math.random() * 300, t + dur);
    src.connect(f).connect(g);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + 0.05);
    g.gain.setValueAtTime(vol, t + dur - 0.08); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    src.start(t, Math.random()); src.stop(t + dur + 0.05);
  }
  crack(pos) {
    if (!this.ready) return;
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('highpass', 1800), g = this._out(pos, 0.5);
    src.connect(f).connect(g); this._env(g, t, 0.002, 0.5, 0.06); src.start(t, Math.random()); src.stop(t + 0.1);
  }
  scream(pos) {
    if (!this.ready) return;
    this._cue('scream', pos);
    const t = this.t, g = this._out(pos, 0.6), bp = this._filter('bandpass', 1500, 1.2);
    bp.connect(g);
    for (const f of [820, 1240, 1610]) {
      const o = this._osc('sawtooth', f), vib = this._osc('sine', 7 + Math.random() * 3), vg = this.ctx.createGain();
      vg.gain.value = f * 0.03; vib.connect(vg).connect(o.frequency);
      o.frequency.setValueAtTime(f * 0.8, t); o.frequency.linearRampToValueAtTime(f * 1.15, t + 0.3); o.frequency.linearRampToValueAtTime(f * 0.9, t + 1.4);
      const og = this.ctx.createGain(); og.gain.value = 0.12; o.connect(og).connect(bp);
      o.start(t); vib.start(t); o.stop(t + 1.6); vib.stop(t + 1.6);
    }
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.6, t + 0.06);
    g.gain.setValueAtTime(0.55, t + 1.2); g.gain.exponentialRampToValueAtTime(0.0001, t + 1.6);
  }
  doorCreak(pos, open = true) {
    if (!this.ready) return;
    this._cue('door', pos);
    const t = this.t, o = this._osc('sawtooth', open ? 110 : 160), f = this._filter('bandpass', 900, 6), g = this._out(pos, 0.45);
    const lfo = this._osc('square', 18 + Math.random() * 10), lg = this.ctx.createGain(); lg.gain.value = 40;
    lfo.connect(lg).connect(o.frequency);
    o.frequency.linearRampToValueAtTime(open ? 190 : 90, t + 0.6);
    o.connect(f).connect(g);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.09, t + 0.08); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.7);
    o.start(t); lfo.start(t); o.stop(t + 0.75); lfo.stop(t + 0.75);
    if (!open) this._thud(pos, t + 0.55, 0.35);
  }
  _thud(pos, t, vol) {
    const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('lowpass', 350), g = this._out(pos, 0.6);
    src.connect(f).connect(g); this._env(g, t, 0.003, vol, 0.25); src.start(t, Math.random()); src.stop(t + 0.35);
  }
  // a low suspicious growl
  growl(pos) {
    if (!this.ready) return;
    this._cue('growl', pos);
    const t = this.t, o = this._osc('sawtooth', 62 + Math.random() * 14), lp = this._filter('lowpass', 420), g = this._out(pos, 0.5);
    const lfo = this.ctx.createOscillator(), lg = this.ctx.createGain(); lfo.frequency.value = 9 + Math.random() * 5; lg.gain.value = 8; lfo.connect(lg).connect(o.frequency); lfo.start(t); lfo.stop(t + 1.2);
    o.connect(lp).connect(g); this._env(g, t, 0.18, 0.22, 1.0); o.start(t); o.stop(t + 1.2);
  }
  // a resident sniffing the air
  sniff(pos) {
    if (!this.ready) return;
    this._cue('sniff', pos);
    for (let i = 0; i < 3; i++) {
      const t = this.t + i * 0.24, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
      const f = this._filter('bandpass', 1600 + i * 200, 2), g = this._out(pos, 0.3);
      src.connect(f).connect(g); this._env(g, t, 0.04, 0.16, 0.14); src.start(t, Math.random()); src.stop(t + 0.22);
    }
  }
  // knuckles on a wall: three dull knocks
  knock(pos) {
    if (!this.ready) return;
    for (let i = 0; i < 3; i++) { const t = this.t + i * 0.19; this._thud(pos, t, 0.55); const o = this._osc('sine', 140 + Math.random() * 20), g = this._out(pos, 0.4); o.connect(g); this._env(g, t, 0.002, 0.12, 0.08); o.start(t); o.stop(t + 0.12); }
  }
  doorLocked(pos) {
    if (!this.ready) return;
    const t = this.t;
    for (let i = 0; i < 3; i++) {
      const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
      const f = this._filter('bandpass', 2400, 3), g = this._out(pos, 0.2);
      src.connect(f).connect(g); this._env(g, t + i * 0.09, 0.002, 0.25, 0.05); src.start(t + i * 0.09, Math.random()); src.stop(t + i * 0.09 + 0.07);
    }
  }
  lockerClang(pos, vol = 1) {
    if (!this.ready) return;
    this._cue('locker', pos);
    const t = this.t, g = this._out(pos, 0.5);
    for (const [f, a] of [[210, 1], [523, 0.6], [811, 0.45], [1307, 0.3], [1820, 0.2]]) {
      const o = this._osc('sine', f * (0.97 + Math.random() * 0.06)), og = this.ctx.createGain();
      o.connect(og).connect(g); this._env(og, t, 0.002, 0.12 * a * vol, 0.6 + Math.random() * 0.4); o.start(t); o.stop(t + 1.1);
    }
    g.gain.value = 1;
    this._thud(pos, t, 0.3 * vol);
  }
  schoolBell(pos) {
    if (!this.ready) return;
    this._cue('bell', pos);
    const t = this.t, g = this._out(pos, 0.9), lp = this._filter('lowpass', 2200);
    lp.connect(g);
    const o = this._osc('square', 880), mod = this._osc('square', 24), mg = this.ctx.createGain();
    mg.gain.value = 0.5; const am = this.ctx.createGain(); am.gain.value = 0.5;
    mod.connect(mg).connect(am.gain);
    o.connect(am).connect(lp);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.06, t + 0.05);
    g.gain.setValueAtTime(0.06, t + 2.2); g.gain.exponentialRampToValueAtTime(0.0001, t + 2.6);
    o.start(t); mod.start(t); o.stop(t + 2.7); mod.stop(t + 2.7);
  }
  // boots on broken glass: a few bright crackles
  glassCrunch(pos, vol = 0.7) {
    if (!this.ready) return;
    this._cue('glass', pos);
    for (let i = 0; i < 4; i++) {
      const t = this.t + i * 0.035 + Math.random() * 0.02, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
      const f = this._filter('bandpass', 3200 + Math.random() * 3500, 5), g = this._out(pos, 0.3);
      src.connect(f).connect(g); this._env(g, t, 0.001, 0.45 * vol * (1 - i * 0.15), 0.05 + Math.random() * 0.05); src.start(t, Math.random()); src.stop(t + 0.14);
    }
  }
  // wind-up alarm clock: a hard, fast double bell
  alarmRing(pos, dur = 0.75) {
    if (!this.ready) return;
    this._cue('alarm', pos);
    const t = this.t, g = this._out(pos, 0.5), hp = this._filter('highpass', 1500);
    hp.connect(g);
    const mod = this._osc('square', 27), mg = this.ctx.createGain(); mg.gain.value = 0.5;
    const am = this.ctx.createGain(); am.gain.value = 0.5; mod.connect(mg).connect(am.gain); am.connect(hp);
    const os = [2140, 3230, 4310].map((f, i) => { const o = this._osc(i ? 'sine' : 'square', f * (0.99 + Math.random() * 0.02)); const og = this.ctx.createGain(); og.gain.value = [0.5, 0.35, 0.2][i]; o.connect(og).connect(am); return o; });
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.11, t + 0.02);
    g.gain.setValueAtTime(0.11, t + dur - 0.08); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    for (const n of [mod, ...os]) { n.start(t); n.stop(t + dur + 0.02); }
  }
  doorSlam(pos) { if (this.ready) { this._cue('slam', pos); this._thud(pos, this.t, 0.5); this.lockerClang(pos, 0.15); } }
  distantSteps(pos) {
    if (!this.ready) return;
    for (let i = 0; i < 6; i++) setTimeout(() => this.heavyStep(pos, 0.25), i * 520);
  }
  chalkScreech(pos) {
    if (!this.ready) return;
    this._cue('chalk', pos);
    const t = this.t, o = this._osc('sawtooth', 2100), f = this._filter('bandpass', 2600, 8), g = this._out(pos, 0.6);
    const lfo = this._osc('sine', 13), lg = this.ctx.createGain(); lg.gain.value = 300; lfo.connect(lg).connect(o.frequency);
    o.connect(f).connect(g); g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.05, t + 0.1); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.9);
    o.start(t); lfo.start(t); o.stop(t + 1); lfo.stop(t + 1);
  }
  // school intercom: two-tone chime
  paChime(pos = null) {
    if (!this.ready) return;
    const t = this.t;
    [[659.3, 0], [523.3, 0.55]].forEach(([f, dt]) => {
      for (const [mult, v] of [[1, 1], [2.01, 0.3], [3.02, 0.12]]) {
        const o = this._osc('sine', f * mult), g = this._out(pos, 0.9);
        o.connect(g); this._env(g, t + dt, 0.01, 0.09 * v, 1.4); o.start(t + dt); o.stop(t + dt + 1.5);
      }
    });
  }
  // garbled speech through a cheap speaker: formant-filtered buzz with syllable rhythm
  paVoice(dur = 3, pos = null) {
    if (!this.ready) return;
    if (pos) this._cue('announce', pos);
    const t = this.t, ctx = this.ctx;
    const src = this._osc('sawtooth', 120);
    const out = this._out(pos, 0.9);
    const hp = this._filter('highpass', 350), lp = this._filter('lowpass', 2600);
    const shaper = ctx.createWaveShaper(), curve = new Float32Array(256);
    for (let i = 0; i < 256; i++) { const x = i / 128 - 1; curve[i] = Math.tanh(x * 3); }
    shaper.curve = curve;
    const f1 = this._filter('bandpass', 600, 6), f2 = this._filter('bandpass', 1400, 8);
    const mix = ctx.createGain(); mix.gain.value = 0.0001;
    src.connect(f1).connect(mix); src.connect(f2).connect(mix);
    mix.connect(shaper).connect(hp).connect(lp).connect(out);
    out.gain.value = 0.5;
    let k = t;
    while (k < t + dur) {
      const syl = 0.11 + Math.random() * 0.16;
      src.frequency.setValueAtTime(95 + Math.random() * 45, k);
      f1.frequency.setValueAtTime(300 + Math.random() * 600, k);
      f2.frequency.setValueAtTime(900 + Math.random() * 1500, k);
      mix.gain.setValueAtTime(0.0001, k);
      mix.gain.exponentialRampToValueAtTime(0.5, k + 0.03);
      mix.gain.exponentialRampToValueAtTime(0.0001, k + syl);
      k += syl + (Math.random() < 0.15 ? 0.25 : 0.03);
    }
    src.start(t); src.stop(t + dur + 0.3);
    const hiss = this.ctx.createBufferSource(); hiss.buffer = this.noiseBuf;
    const hf = this._filter('bandpass', 3000, 0.7), hg = this._out(pos, 0.4);
    hiss.connect(hf).connect(hg); hg.gain.value = 0.015; hiss.start(t); hiss.stop(t + dur + 0.3);
  }
  // ---------- residents ----------
  hiss(pos) {
    if (!this.ready) return;
    this._cue('hiss', pos);
    const t = this.t, src = this._noiseSrc(), f = this._filter('bandpass', 3200, 1.5), g = this._out(pos, 0.5);
    f.frequency.setValueAtTime(2200, t); f.frequency.linearRampToValueAtTime(4200, t + 0.9);
    src.connect(f).connect(g); this._env(g, t, 0.08, 0.5, 1.0); src.start(t, Math.random()); src.stop(t + 1.2);
    const o = this._osc('sawtooth', 70), og = this._out(pos, 0.3), lp = this._filter('lowpass', 300);
    o.frequency.linearRampToValueAtTime(45, t + 1); o.connect(lp).connect(og); this._env(og, t, 0.05, 0.25, 0.9); o.start(t); o.stop(t + 1.1);
  }
  rulerTap(pos, vol = 1) {
    if (!this.ready) return;
    this._cue('ruler', pos);
    const t = this.t;
    const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('bandpass', 2600, 3), g = this._out(pos, 0.5);
    src.connect(f).connect(g); this._env(g, t, 0.001, 0.5 * vol, 0.05); src.start(t, Math.random()); src.stop(t + 0.08);
    for (const fr of [1870, 3120]) { // metallic ring of the steel ruler
      const o = this._osc('sine', fr * (0.97 + Math.random() * 0.06)), og = this._out(pos, 0.5);
      o.connect(og); this._env(og, t, 0.002, 0.06 * vol, 0.35); o.start(t); o.stop(t + 0.4);
    }
  }
  // grandfather clock: dry wooden tick-tock
  tick(pos, vol = 0.6) {
    if (!this.ready) return;
    this._cue('tick', pos);
    const t = this.t;
    for (const [dt, fr] of [[0, 2300], [0.5, 1700]]) {
      const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
      const f = this._filter('bandpass', fr, 6), g = this._out(pos, 0.5);
      src.connect(f).connect(g); this._env(g, t + dt * (vol > 0.8 ? 0.5 : 1), 0.001, 0.45 * vol, 0.04); src.start(t + dt * (vol > 0.8 ? 0.5 : 1), Math.random()); src.stop(t + dt + 0.08);
    }
  }
  // its bell: a low, out-of-tune chime
  chime(pos) {
    if (!this.ready) return;
    this._cue('chime', pos);
    const t = this.t;
    for (const [fr, a] of [[196, 0.22], [394, 0.12], [587, 0.07], [1013, 0.04]]) {
      const o = this._osc('sine', fr * (0.985 + Math.random() * 0.03)), g = this._out(pos, 0.9);
      o.connect(g); this._env(g, t, 0.004, a, 2.6); o.start(t); o.stop(t + 2.8);
    }
  }
  chorus(pos) {
    if (!this.ready) return;
    this._cue('chorus', pos);
    const t = this.t, g = this._out(pos, 0.7), bp = this._filter('bandpass', 900, 0.8);
    bp.connect(g);
    for (let i = 0; i < 6; i++) {
      const f = 260 + i * 95 + Math.random() * 40;
      const o = this._osc('sawtooth', f), og = this.ctx.createGain(); og.gain.value = 0.09;
      o.frequency.setValueAtTime(f * 0.7, t + i * 0.05); o.frequency.linearRampToValueAtTime(f * 1.1, t + 0.5); o.frequency.linearRampToValueAtTime(f * 0.6, t + 1.8);
      o.connect(og).connect(bp); o.start(t + i * 0.05); o.stop(t + 2);
    }
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.55, t + 0.15);
    g.gain.setValueAtTime(0.5, t + 1.4); g.gain.exponentialRampToValueAtTime(0.0001, t + 2);
  }
  bones(pos) {
    if (!this.ready) return;
    this._cue('bones', pos);
    const t = this.t;
    for (let i = 0; i < 4; i++) {
      const dt = i * (0.04 + Math.random() * 0.06);
      const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
      const f = this._filter('bandpass', 900 + Math.random() * 1500, 5), g = this._out(pos, 0.4);
      src.connect(f).connect(g); this._env(g, t + dt, 0.001, 0.35, 0.03); src.start(t + dt, Math.random()); src.stop(t + dt + 0.06);
    }
  }
  whisper(pos, vol = 0.5) {
    if (!this.ready) return;
    this._cue('whisper', pos);
    const t = this.t, dur = 1.2 + Math.random();
    const src = this._noiseSrc(), out = this._out(pos, 0.8);
    const f1 = this._filter('bandpass', 1800, 9), f2 = this._filter('bandpass', 3400, 7);
    const mix = this.ctx.createGain(); mix.gain.value = 0.0001;
    src.connect(f1).connect(mix); src.connect(f2).connect(mix); mix.connect(out);
    out.gain.value = 0.9 * vol;
    let k = t;
    while (k < t + dur) {
      const syl = 0.08 + Math.random() * 0.14;
      f1.frequency.setValueAtTime(1200 + Math.random() * 1200, k);
      f2.frequency.setValueAtTime(2800 + Math.random() * 1500, k);
      mix.gain.setValueAtTime(0.0001, k); mix.gain.exponentialRampToValueAtTime(0.6, k + 0.03); mix.gain.exponentialRampToValueAtTime(0.0001, k + syl);
      k += syl + Math.random() * 0.08;
    }
    src.start(t, Math.random()); src.stop(t + dur + 0.2);
  }
  squelch(pos, vol = 0.5) {
    if (!this.ready) return;
    this._cue('squelch', pos);
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.brownBuf;
    const f = this._filter('lowpass', 500, 6), g = this._out(pos, 0.4);
    f.frequency.setValueAtTime(900, t); f.frequency.exponentialRampToValueAtTime(180, t + 0.35);
    src.connect(f).connect(g); this._env(g, t, 0.02, 0.7 * vol, 0.35); src.start(t, Math.random() * 2); src.stop(t + 0.45);
  }
  clack(pos) {
    if (!this.ready) return;
    const t = this.t;
    for (const [dt, v] of [[0, 1], [0.13, 0.45], [0.22, 0.2]]) {
      const src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
      const f = this._filter('bandpass', 1700 + Math.random() * 500, 2.5), g = this._out(pos, 0.5);
      src.connect(f).connect(g); this._env(g, t + dt, 0.002, 0.45 * v, 0.07);
      src.start(t + dt, Math.random()); src.stop(t + dt + 0.1);
    }
    this._thud(pos, t, 0.2);
  }
  pickup() {
    if (!this.ready) return;
    const t = this.t;
    [660, 990].forEach((f, i) => {
      const o = this._osc('triangle', f), g = this._out(null, 0.3);
      o.connect(g); this._env(g, t + i * 0.07, 0.005, 0.12, 0.35); o.start(t + i * 0.07); o.stop(t + 0.6);
    });
  }
  fuseInsert(pos) {
    if (!this.ready) return;
    this._thud(pos, this.t, 0.4);
    const t = this.t, o = this._osc('sawtooth', 60), f = this._filter('lowpass', 300), g = this._out(pos, 0.3);
    o.frequency.linearRampToValueAtTime(120, t + 0.8);
    o.connect(f).connect(g); this._env(g, t + 0.05, 0.2, 0.15, 0.9); o.start(t); o.stop(t + 1.3);
  }
  // lift: two-tone chime, sliding doors, a motor hum for `dur` seconds
  liftDing() {
    if (!this.ready) return;
    const t = this.t;
    [[880, 0], [698.5, 0.28]].forEach(([fr, d]) => {
      const o = this._osc('sine', fr), g = this._out(null, 0.6);
      o.connect(g); this._env(g, t + d, 0.01, 0.12, 1.1); o.start(t + d); o.stop(t + d + 1.3);
    });
  }
  liftDoors() {
    if (!this.ready) return;
    const t = this.t, src = this._noiseSrc(this.brownBuf), f = this._filter('bandpass', 380, 1.2), g = this._out(null, 0.5);
    src.connect(f).connect(g); this._env(g, t, 0.1, 0.12, 0.6); src.start(t); src.stop(t + 0.9);
  }
  liftHum(dur = 2.5) {
    if (!this.ready) return;
    const t = this.t, o = this._osc('sawtooth', 52), f = this._filter('lowpass', 180), g = this._out(null, 0.7);
    o.frequency.setValueAtTime(48, t); o.frequency.linearRampToValueAtTime(58, t + dur * 0.5); o.frequency.linearRampToValueAtTime(46, t + dur);
    o.connect(f).connect(g); this._env(g, t, 0.4, 0.09, dur - 0.4); o.start(t); o.stop(t + dur + 0.2);
    const src = this._noiseSrc(this.brownBuf), nf = this._filter('lowpass', 120), ng = this._out(null, 0.6);
    src.connect(nf).connect(ng); this._env(ng, t, 0.3, 0.15, dur - 0.3); src.start(t); src.stop(t + dur + 0.2);
  }
  whoosh(dur = 3) {
    if (!this.ready) return;
    const t = this.t, src = this._noiseSrc(), f = this._filter('bandpass', 600, 0.7), g = this._out(null, 0.6);
    f.frequency.setValueAtTime(400, t); f.frequency.linearRampToValueAtTime(1500, t + dur);
    src.connect(f).connect(g); this._env(g, t, 0.3, 0.18, dur - 0.3); src.start(t); src.stop(t + dur + 0.2);
  }
  powerUp() {
    if (!this.ready) return;
    const t = this.t;
    [261.6, 329.6, 392, 523.2].forEach((fr, i) => {
      const o = this._osc('sine', fr), g = this._out(null, 0.8);
      o.connect(g); this._env(g, t + i * 0.12, 0.05, 0.1, 2.4); o.start(t + i * 0.12); o.stop(t + 3);
    });
  }
  stinger() {
    if (!this.ready) return;
    const t = this.t, g = this._out(null, 0.7);
    for (const f of [233, 247, 349, 370]) {
      const o = this._osc('sawtooth', f), lp = this._filter('lowpass', 1800);
      o.connect(lp).connect(g); o.start(t); o.stop(t + 1.6);
    }
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.09, t + 0.08); g.gain.exponentialRampToValueAtTime(0.0001, t + 1.5);
  }
  jumpscare() {
    if (!this.ready) return;
    const t = this.t, ctx = this.ctx, g = this._out(null, 0);
    const ws = ctx.createWaveShaper(), curve = new Float32Array(1024);
    for (let i = 0; i < 1024; i++) { const x = i / 512 - 1; curve[i] = Math.tanh(x * 11); }
    ws.curve = curve; ws.connect(g);
    // 1. Instant 0ms low dissonant brass/roar cluster
    for (const f of [55, 58.3, 82.4, 110, 116.5, 164.8]) {
      const o = this._osc('sawtooth', f);
      o.frequency.setValueAtTime(f * 1.15, t);
      o.frequency.exponentialRampToValueAtTime(f * 0.85, t + 1.4);
      o.connect(ws); o.start(t); o.stop(t + 1.5);
    }
    // 2. Piercing high-frequency monster shriek (triggers instant startle reflex)
    for (const [f0, f1, f2] of [[1180, 2650, 740], [1680, 3200, 960], [640, 1920, 420]]) {
      const o = this._osc('sawtooth', f0);
      o.frequency.setValueAtTime(f0, t);
      o.frequency.exponentialRampToValueAtTime(f1, t + 0.06);
      o.frequency.exponentialRampToValueAtTime(f2, t + 1.15);
      const bp = this._filter('bandpass', 1800, 2.2);
      o.connect(bp).connect(ws); o.start(t); o.stop(t + 1.3);
    }
    // 3. Harsh torn-tape static roar
    const src = ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const hp = this._filter('highpass', 900);
    src.connect(hp).connect(ws); src.start(t); src.stop(t + 1.4);
    // Instant 0.002s attack slam!
    g.gain.setValueAtTime(0.001, t);
    g.gain.linearRampToValueAtTime(0.95, t + 0.002);
    g.gain.exponentialRampToValueAtTime(0.45, t + 0.35);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 1.5);
  }
  // listening: the building's hum and the rain sink, everything with a position comes forward
  setFocus(k, dt) {
    if (!this.ready) return;
    this.focusLv = (this.focusLv || 0) + (k - (this.focusLv || 0)) * Math.min(1, dt * 2.5);
    this.ambDuck.gain.setTargetAtTime(1 - 0.65 * this.focusLv, this.t, 0.1);
    this.sfx.gain.setTargetAtTime(1 + 0.4 * this.focusLv, this.t, 0.1);
  }
  // the pocket radio: static that thickens as something comes near, with crackles; k = 0..1
  setRadio(on, k, dt) {
    if (!this.ready) return;
    if (!this.radio) {
      const ctx = this.ctx, src = ctx.createBufferSource(); src.buffer = this.noiseBuf; src.loop = true;
      const bp = ctx.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = 2200; bp.Q.value = 0.7;
      this.radio = ctx.createGain(); this.radio.gain.value = 0; this.radioBP = bp;
      src.connect(bp).connect(this.radio).connect(this.master); src.start();
      this.radioLv = 0; this.crackT = 0;
    }
    this.radioLv += ((on ? k : 0) - this.radioLv) * Math.min(1, dt * 4);
    const base = on ? 0.004 : 0;   // a faint hiss even when nothing is near, so you know it is on
    this.radio.gain.setTargetAtTime(base + this.radioLv * this.radioLv * 0.11, this.t, 0.08);
    this.radioBP.frequency.setTargetAtTime(1500 + this.radioLv * 2500, this.t, 0.2);
    // crackles come faster as it gets closer
    this.crackT -= dt;
    if (on && this.radioLv > 0.15 && this.crackT <= 0) { this.crackT = 0.08 + (1 - this.radioLv) * 0.5 * Math.random(); this._thud(null, this.t, 0.04 + this.radioLv * 0.08); }
  }
  // the building settling: a slow groan of timber or metal
  creak(pos, vol = 0.12) {
    if (!this.ready) return;
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const bp = this._filter('bandpass', 180 + Math.random() * 120, 9), g = this._out(pos, 0.5), d = 0.8 + Math.random() * 1.2;
    bp.frequency.setValueAtTime(140 + Math.random() * 80, t); bp.frequency.linearRampToValueAtTime(260 + Math.random() * 200, t + d);
    src.connect(bp).connect(g); this._env(g, t, 0.15, vol, d); src.start(t, Math.random()); src.stop(t + d + 0.3);
  }
  // water dripping somewhere
  dripAt(pos, vol = 0.08) {
    if (!this.ready) return;
    const n = 1 + Math.floor(Math.random() * 3);
    for (let i = 0; i < n; i++) {
      const t = this.t + i * (0.35 + Math.random() * 0.5), o = this._osc('sine', 1400 + Math.random() * 900), g = this._out(pos, 0.7);
      o.frequency.setValueAtTime(o.frequency.value, t); o.frequency.exponentialRampToValueAtTime(o.frequency.value * 0.45, t + 0.08);
      o.connect(g); this._env(g, t, 0.002, vol, 0.12); o.start(t); o.stop(t + 0.2);
    }
  }
  // a rising tone that climbs as a hunter closes in (silent outside a chase)
  setChaseDist(d, dt) {
    if (!this.ready) return;
    if (!this.riser) {
      const ctx = this.ctx; this.riser = ctx.createGain(); this.riser.gain.value = 0; this.riser.connect(this.master);
      this.riserOsc = [];
      for (const [type, mul] of [['sawtooth', 1], ['sawtooth', 1.01], ['sine', 2]]) { const o = ctx.createOscillator(); o.type = type; o.frequency.value = 110 * mul; const g = ctx.createGain(); g.gain.value = type === 'sine' ? 0.3 : 0.15; const lp = this._filter('lowpass', 1400); o.connect(lp).connect(g).connect(this.riser); o.start(); this.riserOsc.push([o, mul]); }
    }
    const k = isFinite(d) ? Math.max(0, Math.min(1, 1 - d / 12)) : 0;
    this.riser.gain.setTargetAtTime(k * k * 0.06, this.t, 0.15);
    for (const [o, mul] of this.riserOsc) o.frequency.setTargetAtTime((110 + k * 220) * mul, this.t, 0.3);
  }
  // a long shaky breath out: you got away
  exhale() {
    if (!this.ready) return;
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const bp = this._filter('bandpass', 700, 1.2), g = this.ctx.createGain();
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.09, t + 0.25); g.gain.exponentialRampToValueAtTime(0.0001, t + 1.6);
    bp.frequency.setValueAtTime(900, t); bp.frequency.linearRampToValueAtTime(450, t + 1.5);
    src.connect(bp).connect(g).connect(this.master); src.start(t, Math.random()); src.stop(t + 1.7);
  }
  // the body blow under the scream: a sub drop and a burst of torn tape
  impact() {
    if (!this.ready) return;
    const t = this.t, ctx = this.ctx;
    const o = ctx.createOscillator(); o.type = 'sine'; o.frequency.setValueAtTime(95, t); o.frequency.exponentialRampToValueAtTime(28, t + 0.9);
    const g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.9, t + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, t + 1.1);
    o.connect(g).connect(this.master); o.start(t); o.stop(t + 1.15);
    const src = ctx.createBufferSource(); src.buffer = this.noiseBuf; const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = 2500;
    const g2 = ctx.createGain(); g2.gain.setValueAtTime(0.5, t); g2.gain.exponentialRampToValueAtTime(0.0001, t + 0.35);
    src.connect(hp).connect(g2).connect(this.master); src.start(t, Math.random()); src.stop(t + 0.4);
  }
  // a second hit a moment later, when its face flashes again
  flashHit() {
    if (!this.ready) return;
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const bp = this._filter('bandpass', 900, 0.8), g = this.ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.6, t + 0.005); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.25);
    src.connect(bp).connect(g).connect(this.master); src.start(t, Math.random()); src.stop(t + 0.3);
  }
  // resident-specific layer on top of the jumpscare hit
  sting(kind, pos) {
    if (!this.ready) return;
    const p = pos ? { x: pos.x, y: 1.5, z: pos.z } : null;
    const map = { pale: () => this.hiss(p), spider: () => { this.scream(p); this.bones(p); }, clock: () => { this.chime(p); this.tick(p, 1.2); }, gaper: () => { this.bones(p); this.scream(p); },
      shade: () => this.whisper(p, 1.6), eyes: () => { this.squelch(p, 1.5); this.squelch(p, 1.2); }, centipede: () => this.chorus(p),
      weaver: () => { this.chorus(p); this.squelch(p, 1.4); }, echo: () => this.chorus(p), squid: () => { this.hiss(p); this.squelch(p, 1.3); } };
    (map[kind] || (() => this.scream(p)))();
    // deep sub drop
    const t = this.t, o = this._osc('sine', 90), g = this._out(null, 0);
    o.frequency.setValueAtTime(90, t); o.frequency.exponentialRampToValueAtTime(28, t + 1.2);
    o.connect(g); this._env(g, t, 0.01, 0.9, 1.3); o.start(t); o.stop(t + 1.4);
  }
  gasp() {
    if (!this.ready) return;
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('bandpass', 1300, 2), g = this._out(null, 0.2);
    src.connect(f).connect(g); this._env(g, t, 0.05, 0.3, 0.5); src.start(t); src.stop(t + 0.6);
  }
  pant() { if (this.ready) for (let i = 0; i < 3; i++) setTimeout(() => this.gasp(), i * 550); }
  click() {
    if (!this.ready) return;
    const t = this.t, o = this._osc('square', 1800), g = this._out(null, 0);
    o.connect(g); this._env(g, t, 0.001, 0.05, 0.03); o.start(t); o.stop(t + 0.05);
  }
  nvToggle(on) {
    if (!this.ready) return;
    const t = this.t, o = this._osc('sine', on ? 4000 : 2500), g = this._out(null, 0);
    o.frequency.exponentialRampToValueAtTime(on ? 9000 : 800, t + 0.3);
    o.connect(g); this._env(g, t, 0.01, 0.03, 0.3); o.start(t); o.stop(t + 0.35);
  }
  breathIn() {
    if (!this.ready) return;
    const t = this.t, src = this.ctx.createBufferSource(); src.buffer = this.noiseBuf;
    const f = this._filter('bandpass', 900, 1.5), g = this._out(null, 0);
    src.connect(f).connect(g); this._env(g, t, 0.15, 0.05, 0.3); src.start(t); src.stop(t + 0.5);
  }
}
