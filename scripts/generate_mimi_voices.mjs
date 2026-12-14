#!/usr/bin/env node
/**
 * Batch voice generator for The Hellroom protagonist (18yo SMA graduate).
 * Uses Voice Lab configuration + ElevenLabs Multilingual v2 ONLY with voice "Mimi"
 * (voice_id: zrHiDhphv9ZnVXBqCLjz). Strictly NO fallback to other voices/engines.
 *
 * Usage:
 *   ELEVENLABS_API_KEY=sk_... node scripts/generate_mimi_voices.mjs
 *   # or save ELEVENLABS_API_KEY in "/Users/apple/Documents/CODING/Voice Lab/.env.local"
 *   # or in Voice Lab Settings -> ElevenLabs API Key, then run:
 *   node scripts/generate_mimi_voices.mjs
 *
 * Options:
 *   --force       Regenerate clips even if MP3 already exists
 *   --only=id1,id2  Only generate specific clip IDs
 *   --dry-run     Print clip list and character count without calling API
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { VOICE_CLIPS, VOICE_PRESETS, MIMI_VOICE_ID, MIMI_AUDIO_DIR } from '../src/voice-script.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const OUT_DIR = path.join(ROOT, MIMI_AUDIO_DIR);
const VOICELAB_DIR = '/Users/apple/Documents/CODING/Voice Lab';

const args = process.argv.slice(2);
const FORCE = args.includes('--force');
const DRY_RUN = args.includes('--dry-run');
const onlyArg = args.find((a) => a.startsWith('--only='));
const ONLY = onlyArg ? new Set(onlyArg.slice(7).split(',').map((s) => s.trim()).filter(Boolean)) : null;

function readEnvFileKey(filePath, keyName) {
  try {
    if (!fs.existsSync(filePath)) return '';
    const lines = fs.readFileSync(filePath, 'utf8').split(/\r?\n/);
    for (const line of lines) {
      const m = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
      if (m && m[1] === keyName) {
        return m[2].replace(/^['"]|['"]$/g, '').trim();
      }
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

async function synthesizeMimi(apiKey, clip) {
  const preset = VOICE_PRESETS[clip.preset] || VOICE_PRESETS.monologue;
  const res = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${MIMI_VOICE_ID}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'audio/mpeg',
      'xi-api-key': apiKey,
    },
    body: JSON.stringify({
      text: clip.tts,
      model_id: 'eleven_multilingual_v2',
      voice_settings: {
        stability: preset.stability,
        similarity_boost: preset.similarity_boost,
        style: preset.style,
        use_speaker_boost: true,
      },
    }),
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => '');
    throw new Error(`HTTP ${res.status}: ${errText.slice(0, 200)}`);
  }
  const buf = Buffer.from(await res.arrayBuffer());
  if (buf.length < 256) throw new Error('ElevenLabs returned empty audio buffer');
  return buf;
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = VOICE_CLIPS.filter((c) => !ONLY || ONLY.has(c.id));
  const pending = targets.filter((c) => FORCE || !fs.existsSync(path.join(OUT_DIR, `${c.id}.mp3`)));
  const totalChars = pending.reduce((sum, c) => sum + c.tts.length, 0);

  console.log(`The Hellroom — ElevenLabs Protagonist Voice Generator`);
  console.log(`Voice: Jessica Premade (${MIMI_VOICE_ID}) · Model: eleven_multilingual_v2`);
  console.log(`Output: ${OUT_DIR}`);
  console.log(`Clips: ${pending.length} to generate / ${targets.length} total (${totalChars} chars)`);

  if (DRY_RUN) {
    for (const c of pending) console.log(`  - [${c.category}] ${c.id} (${c.tts.length} chars): ${c.tts}`);
    return;
  }

  if (pending.length === 0) {
    console.log('All clips already exist! Use --force to regenerate.');
    return;
  }

  const apiKey = resolveElevenLabsKey();
  if (!apiKey) {
    console.error('\nERROR: ELEVENLABS_API_KEY not found!');
    console.error('Checked:');
    console.error('  1. process.env.ELEVENLABS_API_KEY');
    console.error(`  2. ${path.join(VOICELAB_DIR, '.env.local')}`);
    console.error(`  3. ${path.join(VOICELAB_DIR, 'data', 'db.json')} (settings.elevenLabsApiKey)`);
    console.error('\nStrict mode: will NOT fallback to any other TTS engine or voice.');
    process.exit(1);
  }

  const quota = await checkQuota(apiKey);
  console.log(`ElevenLabs Quota (${quota.tier}): ${quota.used}/${quota.limit} used (${quota.remaining} remaining)`);
  if (quota.remaining < totalChars) {
    console.warn(`WARNING: Remaining quota (${quota.remaining}) is less than needed (${totalChars} chars). Will generate as many as quota allows.`);
  }

  let ok = 0;
  let failed = 0;
  for (let i = 0; i < pending.length; i++) {
    const clip = pending[i];
    const outPath = path.join(OUT_DIR, `${clip.id}.mp3`);
    process.stdout.write(`[${i + 1}/${pending.length}] ${clip.id} (${clip.tts.length}c)... `);
    try {
      const buf = await synthesizeMimi(apiKey, clip);
      fs.writeFileSync(outPath, buf);
      ok++;
      console.log(`OK (${(buf.length / 1024).toFixed(1)} KB)`);
    } catch (err) {
      failed++;
      console.log(`FAIL: ${err.message}`);
      if (String(err.message).includes('401') || String(err.message).includes('402') || String(err.message).includes('quota')) {
        console.error('Stopping early due to auth/quota error.');
        break;
      }
    }
    // Gentle pacing to avoid rate limiting
    await new Promise((r) => setTimeout(r, 250));
  }

  console.log(`\nDone! Generated: ${ok}, Failed: ${failed}, Total existing: ${VOICE_CLIPS.filter((c) => fs.existsSync(path.join(OUT_DIR, `${c.id}.mp3`))).length}/${VOICE_CLIPS.length}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
