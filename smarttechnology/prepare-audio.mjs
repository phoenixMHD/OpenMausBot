import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync, statSync } from 'node:fs';
import { resolve, extname } from 'node:path';
import { pathToFileURL } from 'node:url';

const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Baghdad' }).format(new Date());
const https = value => { try { return new URL(value).protocol === 'https:'; } catch { return false; } };
const sha256 = path => createHash('sha256').update(readFileSync(path)).digest('hex');

export function selectTrack(catalog, platform, date = today(), usage = 'production') {
  if (!['production', 'preview'].includes(usage)) throw new Error('Unknown audio usage; choose production or preview.');
  const targetRegion = catalog.target_region ?? null;
  const regions = catalog.trend_region_order ?? [];
  const territoryVerified = track => track.commercial_regions?.includes(targetRegion) || track.commercial_regions?.includes('GLOBAL') || false;
  const licensed = (catalog.tracks ?? []).filter(track => track.commercial_use === true && track.platforms?.includes(platform) && https(track.license_url) && https(track.source_url) && /^\d{4}-\d{2}-\d{2}$/.test(track.license_checked_on));
  const eligible = usage === 'production' ? licensed.filter(territoryVerified) : licensed;
  if (licensed.length && !eligible.length) throw new Error('Production audio held: commercial territory clearance is required for the target region.');
  const currentTrend = track => {
    const age = (Date.parse(date) - Date.parse(track.trend?.observed_on)) / 86400000;
    return track.trend?.platform === platform && (!regions.length || regions.includes(track.trend.region)) && age >= 0 && age <= (usage === 'production' ? 0 : 7) && https(track.trend.evidence_url) && Number.isInteger(track.trend.rank) && track.trend.rank > 0;
  };
  eligible.sort((a, b) => Number(currentTrend(b)) - Number(currentTrend(a)) || (currentTrend(a) && currentTrend(b) ? regions.indexOf(a.trend.region) - regions.indexOf(b.trend.region) || a.trend.rank - b.trend.rank : 0));
  if (!eligible.length) throw new Error('No eligible commercially usable audio for this platform.');
  if (usage === 'production' && !currentTrend(eligible[0])) throw new Error('Production audio held: same-day verified commercial trend evidence is required.');
  return { track: eligible[0], usage, target_region: targetRegion, trend_region_order: regions, territory_verified: territoryVerified(eligible[0]), trend_verified: currentTrend(eligible[0]), selection_reason: currentTrend(eligible[0]) ? 'Current evidenced platform trend' : 'Preview-only licensed stock fallback; current platform trend not verified' };
}

export function estimateBeatGrid(samples, rate = 8000) {
  const hop = Math.round(rate / 100);
  const energy = [];
  for (let i = 0; i + hop <= samples.length; i += hop) {
    let total = 0;
    for (let j = i; j < i + hop; j++) total += samples[j] ** 2;
    energy.push(Math.sqrt(total / hop));
  }
  const onset = energy.map((value, i) => Math.max(0, value - (energy[i - 1] ?? 0)));
  const mean = onset.reduce((sum, value) => sum + value, 0) / onset.length;
  const norm = onset.reduce((sum, value) => sum + (value - mean) ** 2, 0);
  if (onset.length < 1500 || norm < 0.00001) throw new Error('Audio is silent or too short to estimate a reliable beat.');
  const at = i => { const a = Math.floor(i); return (onset[a] ?? 0) * (1 - (i - a)) + (onset[a + 1] ?? 0) * (i - a); };
  let best = { score: -1, bpm: 0 };
  for (let bpm = 80; bpm <= 160; bpm += 0.25) {
    const lag = 6000 / bpm;
    let score = 0;
    for (let i = Math.ceil(lag); i < onset.length; i++) score += (onset[i] - mean) * (at(i - lag) - mean);
    if (score > best.score) best = { score, bpm };
  }
  const period = 60 / best.bpm;
  let phase = { score: -1, seconds: 0 };
  for (let offset = 0; offset < period; offset += 0.01) {
    let total = 0, count = 0;
    for (let t = offset; t * 100 < onset.length - 1; t += period) { total += at(t * 100); count++; }
    if (total / count > phase.score) phase = { score: total / count, seconds: offset };
  }
  const confidence = best.score / norm;
  if (confidence < 0.1) throw new Error('No reliable periodic beat detected; hold for another track.');
  return { bpm: best.bpm, period_seconds: period, first_beat_seconds: Number(phase.seconds.toFixed(3)), confidence: Number(confidence.toFixed(3)), method: 'local low-frequency onset autocorrelation; estimated grid' };
}

export function loadAudioPlan(path) {
  if (statSync(path).size > 32768) throw new Error('Audio plan exceeds 32 KiB.');
  const plan = JSON.parse(readFileSync(path, 'utf8'));
  const selected = selectTrack({ tracks: [plan.track], target_region: plan.target_region, trend_region_order: plan.trend_region_order }, plan.platform, today(), plan.usage ?? 'production');
  const file = resolve(plan.track.file);
  if (!['.mp3', '.wav', '.m4a', '.flac', '.ogg'].includes(extname(file).toLowerCase()) || statSync(file).size > 40 * 1024 * 1024 || sha256(file) !== plan.track.sha256) throw new Error('Audio file or hash does not match its licensed record.');
  if (plan.excerpt_grid_verified !== true || plan.duration_seconds !== 15 || plan.published !== false || plan.owner_approved !== false || !Number.isFinite(plan.segment_start_seconds) || plan.segment_start_seconds < 0 || plan.segment_start_seconds > 3600 || !(plan.grid?.bpm >= 80 && plan.grid.bpm <= 160) || !Number.isFinite(plan.grid.period_seconds) || !(plan.grid.confidence >= 0.1) || Math.abs(plan.grid.period_seconds - 60 / plan.grid.bpm) > 0.00001 || !Array.isArray(plan.scene_starts) || plan.scene_starts.length !== 3 || plan.scene_starts.some(value => !Number.isFinite(value)) || plan.scene_starts[0] !== 0 || Math.abs(plan.scene_starts[1] - 5) > 0.4 || Math.abs(plan.scene_starts[2] - 10) > 0.4) throw new Error('Invalid bounded audio beat plan or approval hold.');
  return { ...plan, ...selected, track: { ...plan.track, file } };
}

export function analyzeAudioSegment(file, start = 0) {
  const decoded = spawnSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-nostdin', '-protocol_whitelist', 'file,pipe', '-ss', String(start), '-i', file, '-t', '15', '-af', 'lowpass=f=180', '-ac', '1', '-ar', '8000', '-f', 'f32le', '-'], { timeout: 30000, maxBuffer: 2 * 1024 * 1024 });
  if (decoded.error || decoded.status !== 0) throw new Error('Could not decode the selected music for local beat analysis.');
  return estimateBeatGrid(new Float32Array(decoded.stdout.buffer.slice(decoded.stdout.byteOffset, decoded.stdout.byteOffset + decoded.stdout.byteLength)));
}

export function prepareAudio(catalogPath, platform, output, usage = 'production') {
  if (statSync(catalogPath).size > 262144) throw new Error('Audio catalog exceeds 256 KiB.');
  const selected = selectTrack(JSON.parse(readFileSync(catalogPath, 'utf8')), platform, today(), usage);
  const file = resolve(selected.track.file);
  if (statSync(file).size > 40 * 1024 * 1024 || sha256(file) !== selected.track.sha256) throw new Error('Audio file hash differs from the licensed catalog.');
  const initialGrid = analyzeAudioSegment(file, 4);
  const start = 4 + initialGrid.first_beat_seconds;
  const grid = analyzeAudioSegment(file, start);
  if (Math.abs(grid.bpm - initialGrid.bpm) > 1 || Math.min(grid.first_beat_seconds, grid.period_seconds - grid.first_beat_seconds) > 0.06) throw new Error('Selected excerpt has an unstable beat grid; choose another track.');
  const plan = { ...selected, platform, prepared_on: today(), grid, excerpt_grid_verified: true, segment_start_seconds: start, duration_seconds: 15, scene_starts: [0, 5, 10].map(t => Math.round(t / grid.period_seconds) * grid.period_seconds), owner_approved: false, published: false };
  writeFileSync(output, JSON.stringify(plan, null, 2) + '\n', { flag: 'wx', mode: 0o600 });
  return plan;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  if (![5, 6].includes(process.argv.length) || (process.argv.length === 6 && process.argv[5] !== '--preview')) throw new Error('Usage: node prepare-audio.mjs CATALOG.json PLATFORM NEW_AUDIO_PLAN.json [--preview]');
  console.log(JSON.stringify(prepareAudio(...process.argv.slice(2, 5), process.argv[5] === '--preview' ? 'preview' : 'production')));
}
