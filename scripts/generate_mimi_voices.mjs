#!/usr/bin/env node
/**
 * Studio-grade Horror Voiceover & Real Human Vocal Foley Generator for The Hellroom
 * - Spoken lines (62): ElevenLabs v3 (`eleven_v3`, language_code: 'id') + Voice "Jessica"
 *   (cgSgspJ2msm6clMCkdW9 — 18-year-old young female) with [whispers]/[scared]/[sighs] acting tags.
 * - Vocal SFX (18): ElevenLabs Sound Effects API (`/v1/sound-generation`) — 100% real acoustic
 *   human breathing, panting, gasping, and horror screams (ZERO TTS letter reading!).
 *
 * Usage:
 *   node scripts/generate_mimi_voices.mjs --force --skip=pant_1,scare_1,relief_1
 *   node scripts/generate_mimi_voices.mjs --only=scare_2,fear_1 --force
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  VOICE_CLIPS,
  VOICE_PRESETS,
  MIMI_VOICE_ID,
  VOICE_ENGINE,
  VOICE_LANG,
  MIMI_AUDIO_DIR,
} from '../src/voice-script.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const OUT_DIR = path.join(ROOT, MIMI_AUDIO_DIR);
const VOICELAB_DIR = '/Users/apple/Documents/CODING/Voice Lab';

const args = process.argv.slice(2);
const FORCE = args.includes('--force');
const DRY_RUN = args.includes('--dry-run');
const onlyArg = args.find((a) => a.startsWith('--only='));
const ONLY = onlyArg ? new Set(onlyArg.slice(7).split(',').map((s) => s.trim()).filter(Boolean)) : null;
const skipArg = args.find((a) => a.startsWith('--skip='));
const SKIP = skipArg ? new Set(skipArg.slice(7).split(',').map((s) => s.trim()).filter(Boolean)) : new Set();

function readEnvFileKey(filePath, keyName) {
  try {
    if (!fs.existsSync(filePath)) return '';
    const lines = fs.readFileSync(filePath, 'utf8').split(/\r?\n/);
    for (const line of lines) {
      const m = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
      if (m && m[1] === keyName) return m[2].replace(/^['"]|['"]$/g, '').trim();
    }
  } catch {}
  return '';
}

function resolveElevenLabsKey() {
  if (process.env.ELEVENLABS_API_KEY?.trim()) return process.env.ELEVENLABS_API_KEY.trim();
  const fromEnvLocal = readEnvFileKey(path.join(VOICELAB_DIR, '.env.local'), 'ELEVENLABS_API_KEY');
  if (fromEnvLocal) return fromEnvLocal;
  const fromEnv = readEnvFileKey(path.join(VOICELAB_DIR, '.env'), 'ELEVENLABS_API_KEY');
  if (fromEnv) return fromEnv;
  try {
    const dbPath = path.join(VOICELAB_DIR, 'data', 'db.json');
    if (fs.existsSync(dbPath)) {
      const db = JSON.parse(fs.readFileSync(dbPath, 'utf8'));
      const k = db?.settings?.elevenLabsApiKey?.trim();
      if (k) return k;
    }
  } catch {}
  return '';
}

// backup account (Voice Lab .env.local ELEVENLABS_API_KEY_2): used when the first key runs out of quota
function resolveBackupKey() {
  if (process.env.ELEVENLABS_API_KEY_2?.trim()) return process.env.ELEVENLABS_API_KEY_2.trim();
  return readEnvFileKey(path.join(VOICELAB_DIR, '.env.local'), 'ELEVENLABS_API_KEY_2') || readEnvFileKey(path.join(VOICELAB_DIR, '.env'), 'ELEVENLABS_API_KEY_2');
}

async function checkQuota(apiKey) {
  const res = await fetch('https://api.elevenlabs.io/v1/user/subscription', {
    headers: { 'xi-api-key': apiKey },
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`ElevenLabs auth/quota check failed (HTTP ${res.status}): ${body.slice(0, 180)}`);
  }
  const data = await res.json();
  const used = data.character_count ?? 0;
  const limit = data.character_limit ?? 0;
  return { used, limit, remaining: Math.max(0, limit - used), tier: data.tier || 'unknown' };
}

async function synthesizeV3Dialogue(apiKey, clip) {
  const preset = VOICE_PRESETS[clip.preset] || VOICE_PRESETS.whisper;
  const res = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${clip.voiceId || MIMI_VOICE_ID}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'audio/mpeg',
      'xi-api-key': apiKey,
    },
    body: JSON.stringify({
      text: clip.tts,
      model_id: VOICE_ENGINE,
      language_code: VOICE_LANG,
      voice_settings: {
        stability: preset.stability,
      },
    }),
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => '');
    throw new Error(`TTS HTTP ${res.status}: ${errText.slice(0, 200)}`);
  }
  const buf = Buffer.from(await res.arrayBuffer());
  if (buf.length < 256) throw new Error('ElevenLabs v3 returned empty audio buffer');
  return buf;
}

async function synthesizeRealVocalFoley(apiKey, clip) {
  const res = await fetch('https://api.elevenlabs.io/v1/sound-generation', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'audio/mpeg',
      'xi-api-key': apiKey,
    },
    body: JSON.stringify({
      text: clip.sfxPrompt,
      duration_seconds: clip.sfxDuration || 2.0,
      prompt_influence: 0.78,
    }),
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => '');
    throw new Error(`SFX HTTP ${res.status}: ${errText.slice(0, 200)}`);
  }
  const buf = Buffer.from(await res.arrayBuffer());
  if (buf.length < 256) throw new Error('ElevenLabs SFX returned empty audio buffer');
  return buf;
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = VOICE_CLIPS.filter((c) => (!ONLY || ONLY.has(c.id)) && !SKIP.has(c.id));
  const pending = targets.filter((c) => FORCE || !fs.existsSync(path.join(OUT_DIR, `${c.id}.mp3`)));

  // Generate real vocal SFX FIRST (highest perceptual impact), then spoken dialogue
  pending.sort((a, b) => (b.isSfx ? 1 : 0) - (a.isSfx ? 1 : 0));

  const dlgChars = pending.filter((c) => !c.isSfx).reduce((sum, c) => sum + c.tts.length, 0);
  const sfxCount = pending.filter((c) => c.isSfx).length;

  console.log(`The Hellroom — ElevenLabs v3 18yo Horror + Real Vocal Foley Generator`);
  console.log(`Dialogue: Jessica 18yo (${MIMI_VOICE_ID}) · Model: ${VOICE_ENGINE} (lang=${VOICE_LANG})`);
  console.log(`Vocal SFX: ElevenLabs /v1/sound-generation (${sfxCount} real human foley clips)`);
  console.log(`Pending: ${pending.length} clips (${dlgChars} dialogue chars + ${sfxCount} foley SFX)`);

  if (DRY_RUN) {
    for (const c of pending) console.log(`  - [${c.isSfx ? 'SFX' : 'V3'}] ${c.id}: ${c.isSfx ? c.sfxPrompt : c.tts}`);
    return;
  }

  const keys = [resolveElevenLabsKey(), resolveBackupKey()].filter((k, i, a) => k && a.indexOf(k) === i);
  // start on the first key that still has room for at least the first clip
  let ki = 0;
  for (; ki < keys.length; ki++) { const q = await checkQuota(keys[ki]).catch(() => null); if (q && q.remaining > 200) break; }
  if (ki >= keys.length) ki = 0;
  let apiKey = keys[ki];
  if (!apiKey) {
    console.error('ERROR: ELEVENLABS_API_KEY not found!');
    process.exit(1);
  }

  const quota = await checkQuota(apiKey);
  console.log(`Key ${ki + 1}/${keys.length}${ki > 0 ? ' (akun cadangan)' : ''}`);
  console.log(`ElevenLabs Quota (${quota.tier}): ${quota.used}/${quota.limit} used (${quota.remaining} remaining)`);

  let ok = 0;
  let failed = 0;
  for (let i = 0; i < pending.length; i++) {
    const clip = pending[i];
    const outPath = path.join(OUT_DIR, `${clip.id}.mp3`);
    process.stdout.write(`[${i + 1}/${pending.length}] ${clip.isSfx ? 'SFX' : 'V3 '} ${clip.id}... `);
    try {
      const buf = clip.isSfx
        ? await synthesizeRealVocalFoley(apiKey, clip)
        : await synthesizeV3Dialogue(apiKey, clip);
      fs.writeFileSync(outPath, buf);
      ok++;
      console.log(`OK (${(buf.length / 1024).toFixed(1)} KB)`);
    } catch (err) {
      const quotaErr = String(err.message).includes('401') || String(err.message).includes('402') || String(err.message).includes('quota_exceeded');
      if (quotaErr && ki + 1 < keys.length) {
        ki++; apiKey = keys[ki];
        console.log(`quota habis -> pindah ke akun cadangan (key ${ki + 1}), ulangi ${clip.id}`);
        i--; continue;
      }
      failed++;
      console.log(`FAIL: ${err.message}`);
      if (quotaErr) {
        console.error('Stopping early due to auth/quota error.');
        break;
      }
    }
    await new Promise((r) => setTimeout(r, 250));
  }

  const afterQuota = await checkQuota(apiKey).catch(() => null);
  if (afterQuota) console.log(`Quota remaining after run: ${afterQuota.remaining}/${afterQuota.limit}`);
  console.log(`Done! Generated: ${ok}, Failed: ${failed}, Total existing: ${VOICE_CLIPS.filter((c) => fs.existsSync(path.join(OUT_DIR, `${c.id}.mp3`))).length}/${VOICE_CLIPS.length}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
