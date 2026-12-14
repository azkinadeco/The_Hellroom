#!/usr/bin/env node
/**
 * Horror voiceover & vocal SFX generator for The Hellroom protagonist (18yo SMA graduate).
 * Uses Voice Lab's GEMINI_API_KEY + Gemini 2.5 Flash Preview TTS with voice "Leda"
 * (youthful, fragile, trembling, gloomy horror tone) + director acting prompts per clip.
 * Encodes 24kHz PCM -> crisp 96kbps AAC (.m4a) via macOS /usr/bin/afconvert.
 *
 * Usage:
 *   node scripts/generate_gemini_horror_voices.mjs
 *   node scripts/generate_gemini_horror_voices.mjs --force
 *   node scripts/generate_gemini_horror_voices.mjs --only=intro_start,scare_1,pant_1
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import {
  VOICE_CLIPS,
  VOICE_DIRECTIONS,
  VOICE_ENGINE,
  VOICE_ACTOR,
  MIMI_AUDIO_DIR,
  MIMI_AUDIO_EXT,
} from '../src/voice-script.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const OUT_DIR = path.join(ROOT, MIMI_AUDIO_DIR);
const VOICELAB_DIR = '/Users/apple/Documents/CODING/Voice Lab';

const args = process.argv.slice(2);
const FORCE = args.includes('--force');
const onlyArg = args.find((a) => a.startsWith('--only='));
const ONLY = onlyArg ? new Set(onlyArg.slice(7).split(',').map((s) => s.trim()).filter(Boolean)) : null;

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

function resolveGeminiKey() {
  if (process.env.GEMINI_API_KEY?.trim()) return process.env.GEMINI_API_KEY.trim();
  const fromEnvLocal = readEnvFileKey(path.join(VOICELAB_DIR, '.env.local'), 'GEMINI_API_KEY');
  if (fromEnvLocal) return fromEnvLocal;
  const fromEnv = readEnvFileKey(path.join(VOICELAB_DIR, '.env'), 'GEMINI_API_KEY');
  if (fromEnv) return fromEnv;
  return '';
}

function wrapPcmAsWav(pcmBuffer, sampleRate = 24000, numChannels = 1, bitsPerSample = 16) {
  const byteRate = (sampleRate * numChannels * bitsPerSample) / 8;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const header = Buffer.alloc(44);
  header.write('RIFF', 0);
  header.writeUInt32LE(36 + pcmBuffer.length, 4);
  header.write('WAVE', 8);
  header.write('fmt ', 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(numChannels, 22);
  header.writeUInt32LE(sampleRate, 24);
  header.writeUInt32LE(byteRate, 28);
  header.writeUInt16LE(blockAlign, 32);
  header.writeUInt16LE(bitsPerSample, 34);
  header.write('data', 36);
  header.writeUInt32LE(pcmBuffer.length, 40);
  return Buffer.concat([header, pcmBuffer]);
}

function encodeWavToM4a(wavBuf, outPath) {
  const tmpWav = path.join(os.tmpdir(), `hellroom-tts-${Date.now()}-${Math.random().toString(36).slice(2, 7)}.wav`);
  try {
    fs.writeFileSync(tmpWav, wavBuf);
    execFileSync('/usr/bin/afconvert', ['-f', 'm4af', '-d', 'aac', tmpWav, outPath], { timeout: 20000 });
  } finally {
    try { if (fs.existsSync(tmpWav)) fs.unlinkSync(tmpWav); } catch {}
  }
}

async function synthesizeGeminiClip(apiKey, clip, attempt = 1) {
  const direction = VOICE_DIRECTIONS[clip.preset] || VOICE_DIRECTIONS.monologue;
  const prompt = `${direction}\n\nPerform this exact line:\n"${clip.tts}"`;
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${VOICE_ENGINE}:generateContent?key=${encodeURIComponent(apiKey)}`;

  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      contents: [{ parts: [{ text: prompt }] }],
      generationConfig: {
        responseModalities: ['AUDIO'],
        speechConfig: {
          voiceConfig: {
            prebuiltVoiceConfig: { voiceName: VOICE_ACTOR },
          },
        },
      },
    }),
  });

  if (res.status === 429 || res.status >= 500) {
    const errText = await res.text().catch(() => '');
    if (attempt <= 4) {
      const waitMs = Math.min(30000, 3500 * attempt);
      process.stdout.write(`(HTTP ${res.status}, retry in ${(waitMs / 1000).toFixed(1)}s)... `);
      await new Promise((r) => setTimeout(r, waitMs));
      return synthesizeGeminiClip(apiKey, clip, attempt + 1);
    }
    throw new Error(`HTTP ${res.status}: ${errText.slice(0, 160)}`);
  }

  if (!res.ok) {
    const errText = await res.text().catch(() => '');
    throw new Error(`HTTP ${res.status}: ${errText.slice(0, 180)}`);
  }

  const data = await res.json();
  const part = data?.candidates?.[0]?.content?.parts?.find((p) => p?.inlineData?.data);
  const b64 = part?.inlineData?.data;
  const mime = part?.inlineData?.mimeType || '';
  if (!b64) {
    if (attempt <= 2) {
      process.stdout.write(`(empty audio, retry #${attempt})... `);
      await new Promise((r) => setTimeout(r, 2000));
      return synthesizeGeminiClip(apiKey, clip, attempt + 1);
    }
    throw new Error('Gemini TTS returned no audio inlineData');
  }

  const rawBuf = Buffer.from(b64, 'base64');
  if (rawBuf.length < 256) throw new Error('Gemini TTS returned tiny audio buffer');
  const rateMatch = mime.match(/rate=(\d+)/i);
  const sampleRate = rateMatch ? parseInt(rateMatch[1], 10) : 24000;
  const isWav = rawBuf.slice(0, 4).toString('ascii') === 'RIFF';
  return isWav ? rawBuf : wrapPcmAsWav(rawBuf, sampleRate, 1, 16);
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const targets = VOICE_CLIPS.filter((c) => !ONLY || ONLY.has(c.id));
  const pending = targets.filter((c) => FORCE || !fs.existsSync(path.join(OUT_DIR, `${c.id}.${MIMI_AUDIO_EXT}`)));

  console.log(`The Hellroom — Gemini 2.5 Flash Horror Voice Generator`);
  console.log(`Model: ${VOICE_ENGINE} · Voice: ${VOICE_ACTOR} (18yo fearful/gloomy horror)`);
  console.log(`Output: ${OUT_DIR} (*.${MIMI_AUDIO_EXT})`);
  console.log(`Clips: ${pending.length} to generate / ${targets.length} total`);

  if (pending.length === 0) {
    console.log('All clips already exist! Use --force to regenerate.');
    return;
  }

  const apiKey = resolveGeminiKey();
  if (!apiKey) {
    console.error('ERROR: GEMINI_API_KEY not found in env or Voice Lab/.env.local');
    process.exit(1);
  }

  let ok = 0;
  let failed = 0;
  // Concurrency 2 with gentle pacing to stay smooth under Gemini rate limits
  for (let i = 0; i < pending.length; i++) {
    const clip = pending[i];
    const outPath = path.join(OUT_DIR, `${clip.id}.${MIMI_AUDIO_EXT}`);
    process.stdout.write(`[${i + 1}/${pending.length}] ${clip.id} (${clip.preset})... `);
    try {
      const wavBuf = await synthesizeGeminiClip(apiKey, clip);
      encodeWavToM4a(wavBuf, outPath);
      const sizeKb = (fs.statSync(outPath).size / 1024).toFixed(1);
      ok++;
      console.log(`OK (${sizeKb} KB)`);
    } catch (err) {
      failed++;
      console.log(`FAIL: ${err.message}`);
    }
    // Gentle 650ms pacing between requests
    await new Promise((r) => setTimeout(r, 650));
  }

  const totalDone = VOICE_CLIPS.filter((c) => fs.existsSync(path.join(OUT_DIR, `${c.id}.${MIMI_AUDIO_EXT}`))).length;
  console.log(`\nDone! Generated: ${ok}, Failed: ${failed}, Total existing: ${totalDone}/${VOICE_CLIPS.length}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
