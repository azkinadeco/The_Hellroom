// In-game Protagonist Voiceover & Horror Vocal System (Gemini 2.5 Flash TTS — Leda)
// STRICTLY SINGLE-CHANNEL (one human vocal tract): dialogue, breathing, panting, and screams
// NEVER overlap or double-play. Higher priority cleanly interrupts lower priority.
// Routes through the game's unlocked WebAudio AudioContext (audio.ctx -> audio.master).
import { VOICE_BY_ID, MIMI_AUDIO_DIR, MIMI_AUDIO_EXT } from './voice-script.js';

export class VoiceManager {
  constructor(audioEngine = null) {
    this.audioEngine = audioEngine;
    this.enabled = true;
    this.subtitles = true;
    this.masterVol = 0.8;
    this.voiceVol = 1.0;
    // Single vocal tract — a person can never speak and pant at the exact same time
    this.active = { src: null, gain: null, htmlAudio: null, clip: null, priority: 0, token: 0 };
    this.bufferCache = new Map();   // id -> Promise<AudioBuffer | null>
    this.cooldowns = new Map();     // key -> timestamp (ms)
    this.playedOnce = new Set();    // per-level one-shot memory
    this.pendingTimers = new Set(); // active setTimeout handles
    this.lastEndedAt = 0;
    this.subEl = null;
    this.subTimer = null;
    this.paused = false;
    this._tokenSeq = 1;
  }

  init() {
    this.subEl = document.getElementById('hud-voice-subtitle');
  }

  _ctx() {
    const a = this.audioEngine;
    if (!a) return null;
    if (!a.ctx) {
      try { a.init(); } catch {}
    }
    if (a.ctx && a.ctx.state === 'suspended' && !this.paused) {
      a.ctx.resume().catch(() => {});
    }
    return a.ctx || null;
  }

  _dest(ctx) {
    const a = this.audioEngine;
    return (a && a.master) ? a.master : ctx.destination;
  }

  setVolume(master, voice = this.voiceVol) {
    this.masterVol = Math.max(0, Math.min(1, master));
    this.voiceVol = Math.max(0, Math.min(1, voice));
    if (this.active.gain && this.audioEngine?.ctx && this.active.clip) {
      this.active.gain.gain.setTargetAtTime(this._webGain(this.active.clip.channel), this.audioEngine.ctx.currentTime, 0.05);
    }
    if (this.active.htmlAudio && this.active.clip) {
      this.active.htmlAudio.volume = this._htmlVol(this.active.clip.channel);
    }
  }

  setEnabled(on) {
    this.enabled = !!on;
    if (!this.enabled) this.stopAll();
  }

  setSubtitles(on) {
    this.subtitles = !!on;
    if (!this.subtitles) this.hideSubtitle();
  }

  clearTimers() {
    for (const t of this.pendingTimers) clearTimeout(t);
    this.pendingTimers.clear();
  }

  resetLevel() {
    this.paused = false;
    this.playedOnce.clear();
    this.cooldowns.clear();
    this.lastEndedAt = 0;
    this.clearTimers();
    this.stopAll();
  }

  _webGain(channel = 'dialogue') {
    const base = channel === 'breath' ? 1.05 : 1.35;
    return Math.max(0, Math.min(2.0, this.voiceVol * base));
  }

  _htmlVol(channel = 'dialogue') {
    const base = channel === 'breath' ? 0.88 : 1.0;
    return Math.max(0, Math.min(1, this.masterVol * this.voiceVol * base));
  }

  showSubtitle(text, durMs = 4200, isBreath = false) {
    if (!this.subtitles || !text) return;
    if (!this.subEl) this.subEl = document.getElementById('hud-voice-subtitle');
    if (!this.subEl) return;
    clearTimeout(this.subTimer);
    this.subEl.textContent = text;
    this.subEl.classList.toggle('breath', !!isBreath);
    this.subEl.classList.add('show');
    this.subTimer = setTimeout(() => this.hideSubtitle(), Math.max(1600, durMs));
  }

  hideSubtitle() {
    clearTimeout(this.subTimer);
    if (this.subEl) this.subEl.classList.remove('show');
  }

  stopChannel(_channelName) {
    const ch = this.active;
    ch.token = ++this._tokenSeq;
    if (ch.src) {
      try { ch.src.onended = null; ch.src.stop(); ch.src.disconnect(); } catch {}
    }
    if (ch.gain) {
      try { ch.gain.disconnect(); } catch {}
    }
    if (ch.htmlAudio) {
      try { ch.htmlAudio.pause(); ch.htmlAudio.currentTime = 0; } catch {}
    }
    ch.src = null;
    ch.gain = null;
    ch.htmlAudio = null;
    ch.clip = null;
    ch.priority = 0;
    this.hideSubtitle();
  }

  stopAll() {
    this.paused = false;
    this.clearTimers();
    this.stopChannel('all');
  }

  pause() {
    this.paused = true;
    if (this.active.htmlAudio && !this.active.htmlAudio.paused) {
      try { this.active.htmlAudio.pause(); } catch {}
    }
  }

  resume() {
    this.paused = false;
    const ctx = this.audioEngine?.ctx;
    if (ctx && ctx.state === 'suspended') ctx.resume().catch(() => {});
    if (this.active.htmlAudio && this.active.htmlAudio.paused && this.active.clip) {
      this.active.htmlAudio.play().catch(() => {});
    }
  }

  _loadBuffer(id, ctx) {
    if (this.bufferCache.has(id)) return this.bufferCache.get(id);
    const url = `${MIMI_AUDIO_DIR}/${id}.${MIMI_AUDIO_EXT}`;
    const p = fetch(url)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.arrayBuffer();
      })
      .then((arr) => ctx.decodeAudioData(arr.slice(0)))
      .catch((err) => {
        console.warn(`[Voice] Failed to load ${url}:`, err);
        this.bufferCache.delete(id);
        return null;
      });
    this.bufferCache.set(id, p);
    return p;
  }

  preload(ids = []) {
    const ctx = this._ctx();
    if (!ctx) return;
    for (const id of ids) {
      if (VOICE_BY_ID[id]) this._loadBuffer(id, ctx);
    }
  }

  _isBusy() {
    const ch = this.active;
    if (ch.clip && (ch.src || ch.token)) {
      if (ch.src) return true;
      if (ch.htmlAudio && !ch.htmlAudio.paused && !ch.htmlAudio.ended) return true;
      // Still decoding async buffer
      if (ch.clip) return true;
    }
    return false;
  }

  /**
   * Play a voice clip by ID on the single vocal channel.
   * @param {string} id - Clip ID from VOICE_CLIPS
   * @param {object} opts - { once?: boolean, cooldown?: number (sec), categoryCooldown?: number (sec), delay?: number (sec) }
   */
  play(id, opts = {}) {
    if (!this.enabled) return false;
    const clip = VOICE_BY_ID[id];
    if (!clip) return false;
    // script rewritten but the MP3 is still the old take: show the words, play nothing
    if (clip.pending) { const t = setTimeout(() => this.showSubtitle(clip.sub), (opts.delay || 0) * 1000); this.pendingTimers.add(t); return false; }
    if (opts.once && this.playedOnce.has(id)) return false;

    const now = performance.now();
    if (opts.cooldown && (this.cooldowns.get(id) || 0) > now) return false;
    const catKey = 'cat:' + clip.category;
    if (opts.categoryCooldown && (this.cooldowns.get(catKey) || 0) > now) return false;

    // Single-channel priority gate: never overlap; only strictly higher priority may interrupt
    if (this._isBusy() && clip.priority <= this.active.priority) return false;
    // Brief natural breathing gap after a clip finishes for non-urgent sounds
    if (!this._isBusy() && clip.priority < 8 && now - this.lastEndedAt < 400) return false;

    if (opts.once) this.playedOnce.add(id);
    if (opts.cooldown) this.cooldowns.set(id, now + opts.cooldown * 1000);
    if (opts.categoryCooldown) this.cooldowns.set(catKey, now + opts.categoryCooldown * 1000);

    const run = async () => {
      if (!this.enabled || this.paused) return;
      if (this._isBusy() && clip.priority <= this.active.priority) return;

      this.stopChannel('all');
      const ch = this.active;
      const myToken = ++this._tokenSeq;
      ch.token = myToken;
      ch.clip = clip;
      ch.priority = clip.priority;

      const isBreath = clip.channel === 'breath';
      const estMs = Math.max(2000, Math.min(11000, clip.tts.length * 72));
      this.showSubtitle(clip.sub, estMs, isBreath);

      const ctx = this._ctx();
      if (ctx) {
        if (ctx.state === 'suspended') {
          try { await ctx.resume(); } catch {}
        }
        const buf = await this._loadBuffer(id, ctx);
        if (!buf || ch.token !== myToken || !this.enabled || this.paused) {
          if (ch.token === myToken) { ch.clip = null; ch.priority = 0; }
          return;
        }
        const src = ctx.createBufferSource();
        src.buffer = buf;
        const gain = ctx.createGain();
        gain.gain.value = this._webGain(clip.channel);
        src.connect(gain).connect(this._dest(ctx));
        // Subtle dark hallway reverb so voice blends naturally into the haunted building
        if (this.audioEngine && this.audioEngine.verbIn) {
          const wet = ctx.createGain();
          wet.gain.value = clip.channel === 'breath' ? 0.08 : 0.16;
          gain.connect(wet).connect(this.audioEngine.verbIn);
        }

        ch.src = src;
        ch.gain = gain;
        const durMs = Math.round(buf.duration * 1000) + 350;
        this.showSubtitle(clip.sub, durMs, isBreath);

        src.onended = () => {
          if (ch.token === myToken) {
            ch.src = null;
            ch.gain = null;
            ch.clip = null;
            ch.priority = 0;
            this.lastEndedAt = performance.now();
          }
        };
        try {
          src.start(0);
        } catch (err) {
          console.warn('[Voice] WebAudio start error:', err);
          if (ch.token === myToken) { ch.src = null; ch.gain = null; ch.clip = null; ch.priority = 0; }
        }
        return;
      }

      // Fallback to HTMLAudioElement if WebAudio context isn't available yet
      const url = `${MIMI_AUDIO_DIR}/${id}.${MIMI_AUDIO_EXT}`;
      const el = new window.Audio(url);
      el.volume = this._htmlVol(clip.channel);
      ch.htmlAudio = el;
      el.addEventListener('loadedmetadata', () => {
        if (ch.token === myToken && isFinite(el.duration) && el.duration > 0) {
          this.showSubtitle(clip.sub, Math.round(el.duration * 1000) + 350, isBreath);
        }
      });
      el.addEventListener('ended', () => {
        if (ch.token === myToken) {
          ch.htmlAudio = null;
          ch.clip = null;
          ch.priority = 0;
          this.lastEndedAt = performance.now();
        }
      });
      el.play().catch((err) => {
        console.warn('[Voice] HTMLAudio play blocked/failed:', err);
        if (ch.token === myToken) {
          ch.htmlAudio = null;
          ch.clip = null;
          ch.priority = 0;
        }
      });
    };

    if (opts.delay && opts.delay > 0) {
      const handle = setTimeout(() => {
        this.pendingTimers.delete(handle);
        run();
      }, opts.delay * 1000);
      this.pendingTimers.add(handle);
    } else {
      run();
    }
    return true;
  }

  /** Play a random clip from an array of IDs */
  playRandom(ids, opts = {}) {
    if (!ids || !ids.length) return false;
    const pick = ids[Math.floor(Math.random() * ids.length)];
    return this.play(pick, opts);
  }
}
