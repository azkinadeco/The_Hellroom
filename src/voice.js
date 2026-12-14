// In-game Protagonist Voiceover & Vocal System (Mimi — ElevenLabs)
// Two non-overlapping channels: 'dialogue' (monologues, notes, tapes, reactions)
// and 'breath' (breathing, panting, gasping). Paired with WCAG subtitle bar (#hud-voice-subtitle).
import { VOICE_BY_ID, MIMI_AUDIO_DIR } from './voice-script.js';

export class VoiceManager {
  constructor() {
    this.enabled = true;
    this.subtitles = true;
    this.masterVol = 0.8;
    this.voiceVol = 1.0;
    this.channels = {
      dialogue: { audio: null, clip: null, priority: 0, endAt: 0 },
      breath:   { audio: null, clip: null, priority: 0, endAt: 0 },
    };
    this.cooldowns = new Map();     // key -> timestamp (ms)
    this.playedOnce = new Set();    // per-level one-shot memory
    this.missing = new Set();       // clips whose MP3 is not generated yet
    this.subEl = null;
    this.subTimer = null;
    this.paused = false;
  }

  init() {
    this.subEl = document.getElementById('hud-voice-subtitle');
  }

  setVolume(master, voice = this.voiceVol) {
    this.masterVol = Math.max(0, Math.min(1, master));
    this.voiceVol = Math.max(0, Math.min(1, voice));
    const v = this._effectiveVol();
    for (const ch of Object.values(this.channels)) {
      if (ch.audio) ch.audio.volume = v;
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

  resetLevel() {
    this.playedOnce.clear();
    this.stopAll();
  }

  _effectiveVol(channel = 'dialogue') {
    const base = channel === 'breath' ? 0.78 : 0.96;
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

  stopChannel(channelName) {
    const ch = this.channels[channelName];
    if (!ch) return;
    if (ch.audio) {
      try { ch.audio.pause(); ch.audio.currentTime = 0; } catch {}
    }
    ch.audio = null;
    ch.clip = null;
    ch.priority = 0;
    ch.endAt = 0;
    if (channelName === 'dialogue') this.hideSubtitle();
  }

  stopAll() {
    this.stopChannel('dialogue');
    this.stopChannel('breath');
    this.hideSubtitle();
  }

  pause() {
    this.paused = true;
    for (const ch of Object.values(this.channels)) {
      if (ch.audio && !ch.audio.paused) {
        try { ch.audio.pause(); } catch {}
      }
    }
  }

  resume() {
    this.paused = false;
    for (const ch of Object.values(this.channels)) {
      if (ch.audio && ch.audio.paused && ch.clip) {
        ch.audio.play().catch(() => {});
      }
    }
  }

  /**
   * Play a voice clip by ID.
   * @param {string} id - Clip ID from VOICE_CLIPS
   * @param {object} opts - { once?: boolean, cooldown?: number (sec), categoryCooldown?: number (sec), delay?: number (sec) }
   */
  play(id, opts = {}) {
    if (!this.enabled) return false;
    const clip = VOICE_BY_ID[id];
    if (!clip) return false;
    if (opts.once && this.playedOnce.has(id)) return false;

    const now = performance.now();
    if (opts.cooldown && (this.cooldowns.get(id) || 0) > now) return false;
    const catKey = 'cat:' + clip.category;
    if (opts.categoryCooldown && (this.cooldowns.get(catKey) || 0) > now) return false;

    const ch = this.channels[clip.channel] || this.channels.dialogue;
    const isPlaying = ch.audio && !ch.audio.paused && !ch.audio.ended;
    if (isPlaying && clip.priority < ch.priority) return false;

    if (opts.once) this.playedOnce.add(id);
    if (opts.cooldown) this.cooldowns.set(id, now + opts.cooldown * 1000);
    if (opts.categoryCooldown) this.cooldowns.set(catKey, now + opts.categoryCooldown * 1000);

    const run = () => {
      if (!this.enabled || this.paused) return;
      this.stopChannel(clip.channel);

      // Estimate subtitle duration from text length
      const estMs = Math.max(2200, Math.min(9500, clip.tts.length * 68));
      const isBreath = clip.channel === 'breath';
      // Don't overwrite active dialogue subtitle with a breath subtitle
      const dlgActive = this.channels.dialogue.audio && !this.channels.dialogue.audio.paused && !this.channels.dialogue.audio.ended;
      if (!isBreath || !dlgActive) {
        this.showSubtitle(clip.sub, estMs, isBreath);
      }

      if (this.missing.has(id)) return;

      const url = `${MIMI_AUDIO_DIR}/${id}.mp3`;
      const audio = new window.Audio(url);
      audio.volume = this._effectiveVol(clip.channel);
      ch.audio = audio;
      ch.clip = clip;
      ch.priority = clip.priority;

      audio.addEventListener('loadedmetadata', () => {
        if (ch.audio === audio && isFinite(audio.duration) && audio.duration > 0) {
          const ms = Math.round(audio.duration * 1000) + 450;
          if (!isBreath || !dlgActive) this.showSubtitle(clip.sub, ms, isBreath);
        }
      });

      audio.addEventListener('ended', () => {
        if (ch.audio === audio) {
          ch.audio = null;
          ch.clip = null;
          ch.priority = 0;
        }
      });

      audio.addEventListener('error', () => {
        this.missing.add(id);
        if (ch.audio === audio) {
          ch.audio = null;
          ch.clip = null;
          ch.priority = 0;
        }
      });

      audio.play().catch(() => {});
    };

    if (opts.delay && opts.delay > 0) {
      setTimeout(run, opts.delay * 1000);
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
