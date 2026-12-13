import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { inspectReel } from './render-reel.mjs';

export function prepareVideoReview(video, directory) {
  video = resolve(video);
  directory = resolve(directory);
  if (existsSync(directory)) throw new Error('Review directory already exists; use a new path.');
  inspectReel(video, 15, true);
  mkdirSync(directory, { mode: 0o700 });
  const ffmpeg = args => {
    const result = spawnSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', ...args], { encoding: 'utf8', timeout: 30000 });
    if (result.error || result.status !== 0) throw new Error(`Video review extraction failed: ${result.error?.message ?? result.stderr.slice(-1000)}`);
  };
  try {
    const frames = [3, 8, 13, 0.8, 5.5, 10.5].map((second, index) => {
      const path = `${directory}/frame-${String(index).padStart(2, '0')}.jpg`;
      ffmpeg(['-ss', String(second), '-i', video, '-map', '0:v:0', '-vf', 'scale=720:1280', '-frames:v', '1', '-q:v', '5', '-threads', '1', path]);
      return { second, path, sha256: createHash('sha256').update(readFileSync(path)).digest('hex') };
    });
    const contactSheet = `${directory}/contact-sheet.jpg`;
    ffmpeg(['-framerate', '1', '-i', `${directory}/frame-%02d.jpg`, '-vf', 'scale=360:640,tile=3x2', '-frames:v', '1', '-q:v', '5', '-threads', '1', contactSheet]);
    if (readFileSync(contactSheet).length > 512 * 1024) throw new Error('Review sheet exceeds the bounded image budget.');
    const result = { video, video_sha256: createHash('sha256').update(readFileSync(video)).digest('hex'), contact_sheet: contactSheet, dimensions: { width: 1080, height: 1280 }, layout: 'Top row: settled frames at 3, 8, 13 seconds. Bottom row: arrival/transition frames at 0.8, 5.5, 10.5 seconds. Read left to right.', frames, distinct_settled_frames: new Set(frames.slice(0, 3).map(frame => frame.sha256)).size === 3, visual_status: 'pending_model_review', published: false };
    writeFileSync(`${directory}/review.json`, JSON.stringify(result, null, 2) + '\n', { mode: 0o600 });
    return result;
  } catch (error) {
    rmSync(directory, { recursive: true, force: true });
    throw error;
  }
}

export function finalizeVisualReview(directory) {
  directory = resolve(directory);
  const path = `${directory}/visual-review.json`;
  const original = readFileSync(path, 'utf8');
  if (Buffer.byteLength(original) > 32768) throw new Error('Visual review exceeds 32 KiB.');
  let text = original.trim();
  let report;
  for (let attempt = 0; attempt < 5; attempt++) {
    try { report = JSON.parse(text); break; }
    catch (error) {
      if (text.endsWith('\\n')) text = text.slice(0, -2).trimEnd();
      else if (text.endsWith('}')) text = text.slice(0, -1).trimEnd();
      else throw error;
    }
  }
  if (!report || typeof report !== 'object' || !Array.isArray(report.observations) || !report.observations.length || report.observations.some(value => typeof value !== 'string' || !value.trim()) || !report.checks || typeof report.checks !== 'object' || Array.isArray(report.checks) || !Object.keys(report.checks).length || Object.values(report.checks).some(value => typeof value !== 'string' || !value.trim()) || !['completed_visual_inspection', 'unavailable'].includes(report.model_review_status)) throw new Error('Visual review is missing observations, checks or review status.');
  if (report.owner_approved !== false || report.published !== false) throw new Error('Private review cannot grant owner approval or publishing.');
  const manifest = JSON.parse(readFileSync(`${directory}/review.json`, 'utf8'));
  const actualHash = createHash('sha256').update(readFileSync(manifest.video)).digest('hex');
  if (report.video_sha256 !== actualHash || manifest.video_sha256 !== actualHash) throw new Error('Visual review hash does not match the actual video.');
  writeFileSync(path, JSON.stringify(report, null, 2) + '\n', { mode: 0o600 });
  return { report_valid: true, serialization_repaired: text !== original.trim(), video_sha256: actualHash, model_review_status: report.model_review_status, owner_approved: false, published: false };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  if (process.argv.length !== 4) throw new Error('Usage: node review-video.mjs VIDEO.mp4 NEW_REVIEW_DIRECTORY | --check REVIEW_DIRECTORY');
  console.log(JSON.stringify(process.argv[2] === '--check' ? finalizeVisualReview(process.argv[3]) : prepareVideoReview(process.argv[2], process.argv[3])));
}
