import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { selectTrack, estimateBeatGrid, loadAudioPlan, prepareAudio } from './prepare-audio.mjs';

const track = (id, extra = {}) => ({ id, commercial_use: true, commercial_regions: ['GLOBAL'], platforms: ['instagram'], license_url: 'https://example.com/license', source_url: 'https://example.com/music', license_checked_on: '2026-12-03', ...extra });
test('selection prefers evidenced current trends while enforcing platform and commercial rights', () => {
  const stock = track('stock');
  const trending = track('trend', { trend: { observed_on: '2026-12-03', platform: 'instagram', evidence_url: 'https://example.com/chart', rank: 3 } });
  assert.equal(selectTrack({ tracks: [stock, trending] }, 'instagram', '2026-12-03').track.id, 'trend');
  assert.equal(selectTrack({ tracks: [stock, track('restricted', { commercial_use: false, trend: trending.trend })] }, 'instagram', '2026-12-03', 'preview').track.id, 'stock');
  assert.equal(selectTrack({ tracks: [track('stale', { trend: { ...trending.trend, observed_on: '2026-10-01' } }), stock] }, 'instagram', '2026-12-03', 'preview').trend_verified, false);
  assert.throws(() => selectTrack({ tracks: [trending] }, 'youtube', '2026-12-03'), /eligible/);
});

test('production requires same-day verified trends and selects the highest eligible rank', () => {
  const stock = track('stock');
  const trend = rank => track(`rank-${rank}`, { trend: { observed_on: '2026-12-03', platform: 'instagram', evidence_url: 'https://example.com/chart', rank } });
  assert.throws(() => selectTrack({ tracks: [stock] }, 'instagram', '2026-12-03'), /production.*held/i);
  assert.throws(() => selectTrack({ tracks: [trend(1)] }, 'instagram', '2026-12-04'), /production.*held/i);
  assert.equal(selectTrack({ tracks: [trend(3), trend(1)] }, 'instagram', '2026-12-03').track.id, 'rank-1');
  assert.equal(selectTrack({ tracks: [track('restricted', { commercial_use: false, trend: trend(1).trend }), trend(3)] }, 'instagram', '2026-12-03').track.id, 'rank-3');
});

test('regional fallback keeps chart ranks separate and territory clearance independent', () => {
  const regional = (region, rank, commercial_regions = ['GLOBAL']) => track(`${region}-${rank}`, { commercial_regions, trend: { region, observed_on: '2026-12-03', platform: 'instagram', evidence_url: 'https://example.com/chart', rank } });
  const catalog = { target_region: 'IQ', trend_region_order: ['IQ', 'GLOBAL', 'SA', 'AE', 'US'], tracks: [regional('US', 1), regional('SA', 8), regional('SA', 3)] };
  assert.equal(selectTrack(catalog, 'instagram', '2026-12-03').track.id, 'SA-3');
  assert.equal(selectTrack({ ...catalog, tracks: [...catalog.tracks, regional('IQ', 20)] }, 'instagram', '2026-12-03').track.id, 'IQ-20');
  assert.equal(selectTrack({ ...catalog, tracks: [regional('US', 4)] }, 'instagram', '2026-12-03').track.id, 'US-4');
  const restricted = { ...catalog, tracks: [regional('US', 4, ['US'])] };
  assert.throws(() => selectTrack(restricted, 'instagram', '2026-12-03'), /territory/i);
  const preview = selectTrack(restricted, 'instagram', '2026-12-03', 'preview');
  assert.equal(preview.territory_verified, false);
  assert.equal(preview.target_region, 'IQ');
  assert.deepEqual(preview.trend_region_order, catalog.trend_region_order);
  assert.equal(selectTrack({ ...catalog, tracks: [regional('FR', 1)] }, 'instagram', '2026-12-03', 'preview').trend_verified, false);
});

test('tempo is measured from the actual excerpt instead of a louder later section', () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-excerpt-'));
  try {
    const rate = 8000, samples = new Float32Array(rate * 30);
    for (let i = 0; i < samples.length; i++) {
      const t = i / rate, period = t < 20 ? 0.5 : 2 / 3;
      const phase = t % period;
      samples[i] = phase < 0.08 ? Math.sin(2 * Math.PI * 80 * phase) * Math.exp(-phase * 50) * (t < 20 ? 0.08 : 0.9) : 0;
    }
    const file = join(folder, 'changing.wav');
    const result = spawnSync('ffmpeg', ['-v','error','-f','f32le','-ar',String(rate),'-ac','1','-i','pipe:0',file], { input: Buffer.from(samples.buffer), timeout: 10000 });
    assert.equal(result.status, 0);
    const catalog = join(folder, 'catalog.json');
    writeFileSync(catalog, JSON.stringify({ tracks: [track('changing', { file, sha256: createHash('sha256').update(readFileSync(file)).digest('hex') })] }));
    const plan = prepareAudio(catalog, 'instagram', join(folder, 'plan.json'), 'preview');
    assert.ok(Math.abs(plan.grid.bpm - 120) <= 1, JSON.stringify(plan.grid));
    assert.ok(plan.segment_start_seconds >= 4 && plan.segment_start_seconds < 5);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});

test('render plans preserve rights, asset hashes, numeric timing and owner holds', () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-audio-'));
  try {
    const file = join(folder, 'sample.mp3'); writeFileSync(file, 'fixture bytes');
    const planPath = join(folder, 'plan.json');
    const plan = { track: track('stock', { file, sha256: createHash('sha256').update('fixture bytes').digest('hex') }), usage: 'preview', platform: 'instagram', duration_seconds: 15, grid: { bpm: 120, period_seconds: 0.5, confidence: 0.8 }, excerpt_grid_verified: true, segment_start_seconds: 4, scene_starts: [0,5,10], owner_approved: false, published: false, trend_verified: true };
    writeFileSync(planPath, JSON.stringify(plan));
    assert.equal(loadAudioPlan(planPath).trend_verified, false, 'cannot invent a trend flag');
    const regionalPlan = { ...plan, target_region: 'IQ', trend_region_order: ['IQ', 'US'], territory_verified: true, track: { ...plan.track, commercial_regions: ['US'], trend: { region: 'US', observed_on: new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Baghdad' }).format(new Date()), platform: 'instagram', rank: 4, evidence_url: 'https://example.com/chart' } } };
    writeFileSync(planPath, JSON.stringify(regionalPlan));
    assert.equal(loadAudioPlan(planPath).territory_verified, false, 'cannot invent territory clearance');
    writeFileSync(planPath, JSON.stringify({ ...regionalPlan, usage: 'production' }));
    assert.throws(() => loadAudioPlan(planPath), /territory/);
    for (const changed of [{ usage: 'production' }, { usage: 'unknown' }, { published: true }, { owner_approved: true }, { excerpt_grid_verified: false }, { scene_starts: [0,'invalid',10] }, { grid: { bpm: 120 } }, { track: { ...plan.track, sha256: 'wrong' } }, { track: { ...plan.track, commercial_use: false } }]) {
      writeFileSync(planPath, JSON.stringify({ ...plan, ...changed }));
      assert.throws(() => loadAudioPlan(planPath), /audio|hash|eligible|hold|held|usage/i);
    }
  } finally { rmSync(folder, { recursive: true, force: true }); }
});

test('beat analysis finds a known 120 BPM pulse and refuses silence', () => {
  const rate = 8000;
  const samples = new Float32Array(rate * 20);
  for (let beat = 0.12; beat < 20; beat += 0.5) for (let n = 0; n < 640 && Math.round(beat * rate) + n < samples.length; n++) samples[Math.round(beat * rate) + n] = Math.sin(2 * Math.PI * 80 * n / rate) * Math.exp(-n / 160);
  const grid = estimateBeatGrid(samples, rate);
  assert.ok(Math.abs(grid.bpm - 120) <= 1, JSON.stringify(grid));
  assert.ok(Math.abs(grid.first_beat_seconds - 0.12) <= 0.04, JSON.stringify(grid));
  assert.throws(() => estimateBeatGrid(new Float32Array(rate * 20), rate), /beat|silent/i);
  let seed = 42;
  const noise = new Float32Array(rate * 20).map(() => { seed = (1664525 * seed + 1013904223) >>> 0; return (seed / 0xffffffff - 0.5) * 0.3; });
  assert.throws(() => estimateBeatGrid(noise, rate), /beat|silent/i);
});
