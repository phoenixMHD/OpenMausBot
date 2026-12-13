import { spawnSync } from 'node:child_process';
import { extname, resolve, join, dirname } from 'node:path';
import { statSync, readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { nativeMediaTool } from './prepare-image.mjs';

export function validateVideoPlan(plan) {
  if (plan?.format !== '9:16' || plan.duration_seconds !== 15 || plan.audio !== 'silent' || plan.publishing_status !== 'draft_only' || !Array.isArray(plan.scenes) || plan.scenes.length !== 3 || plan.scenes.some(scene => !scene || typeof scene !== 'object' || scene.duration_seconds !== 5 || scene.camera !== 'gentle_push_in')) throw new Error('Use a draft-only 15-second, three-scene silent storyboard.');
  for (const scene of plan.scenes) for (const field of ['headline', 'subline']) {
    const text = scene[field];
    if (typeof text !== 'string' || !text.trim() || text.length > 120 || /[\p{Cc}\u202a-\u202e\u2066-\u2069]/u.test(text)) throw new Error('Storyboard text must fit one short plain line.');
  }
  return plan;
}

export function renderReel(image, output, planPath) {
  image = resolve(image);
  output = resolve(output);
  if (!['.png', '.jpg', '.jpeg', '.webp'].includes(extname(image).toLowerCase()) || statSync(image).size > 20 * 1024 * 1024) throw new Error('Use a local product image of at most 20 MiB.');
  if (extname(output).toLowerCase() !== '.mp4' || image === output) throw new Error('Use a new MP4 output path.');
  let duration = 10;
  let temporary;
  let args;
  try {
    if (planPath) {
      if (statSync(planPath).size > 32768) throw new Error('Storyboard exceeds 32 KiB.');
      const plan = validateVideoPlan(JSON.parse(readFileSync(planPath, 'utf8')));
      duration = plan.duration_seconds;
      temporary = mkdtempSync(join(dirname(output), '.reel-'));
      const savedPlan = join(temporary, 'plan.json');
      writeFileSync(savedPlan, JSON.stringify(plan));
      const cards = spawnSync(nativeMediaTool('render-cards.swift'), [savedPlan, temporary], { encoding: 'utf8', timeout: 30000 });
      if (cards.error || cards.status !== 0) throw new Error(`Title-card rendering failed: ${cards.error?.message ?? cards.stderr.slice(-1000)}`);
      args = ['-i', image];
      for (let i = 0; i < 3; i++) args.push('-loop', '1', '-framerate', '30', '-i', join(temporary, `${i}.png`));
      args.push('-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo');
      const filters = ["[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,zoompan=z='min(zoom+0.00008,1.036)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=450:s=1080x1920:fps=30,format=yuv420p[base]"];
      for (let i = 0; i < 3; i++) {
        filters.push(`[${i + 1}:v]format=rgba,fade=t=in:st=${i * 5 + 0.2}:d=0.3:alpha=1,fade=t=out:st=${i * 5 + 4.6}:d=0.3:alpha=1[text${i}]`);
        filters.push(`[${i === 0 ? 'base' : `stage${i - 1}`}][text${i}]overlay=0:0:shortest=1[stage${i}]`);
      }
      args.push('-filter_complex_threads', '1', '-filter_complex', filters.join(';'), '-map', '[stage2]', '-map', '4:a:0', '-c:a', 'aac', '-b:a', '128k');
    } else {
      args = ['-i', image, '-vf', "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,zoompan=z='min(zoom+0.00012,1.036)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=300:s=1080x1920:fps=30", '-an'];
    }
    const rendered = spawnSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', ...args, '-t', String(duration), '-c:v', 'libx264', '-preset', 'fast', '-crf', '22', '-pix_fmt', 'yuv420p', '-threads', '2', '-filter_threads', '1', '-movflags', '+faststart', output], { encoding: 'utf8', timeout: 120000 });
    if (rendered.error || rendered.status !== 0) throw new Error(`Reel render failed: ${rendered.error?.message ?? rendered.stderr.slice(-1000)}`);
  } finally { if (temporary) rmSync(temporary, { recursive: true, force: true }); }
  return inspectReel(output, duration, Boolean(planPath));
}

export function inspectReel(output, duration, storyboard) {
  const checked = spawnSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', output], { encoding: 'utf8', timeout: 10000 });
  if (checked.error || checked.status !== 0) throw new Error('Could not verify the rendered reel.');
  const metadata = JSON.parse(checked.stdout);
  const video = metadata.streams.find(stream => stream.codec_type === 'video');
  if (video?.codec_name !== 'h264' || video.width !== 1080 || video.height !== 1920 || Number(metadata.format.duration) !== duration) throw new Error('Rendered reel does not match the expected video format.');
  const audio = metadata.streams.find(stream => stream.codec_type === 'audio');
  if (storyboard && audio?.codec_name !== 'aac') throw new Error('Storyboard reel is missing its silent AAC track.');
  return { path: output, duration_seconds: duration, width: 1080, height: 1920, codec: 'h264', audio: Boolean(audio), audio_mode: storyboard ? 'silent_aac' : 'none', scenes: storyboard ? 3 : 1, published: false };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  if (![4, 5].includes(process.argv.length)) throw new Error('Usage: node render-reel.mjs IMAGE NEW_OUTPUT.mp4 [STORYBOARD.json]');
  console.log(JSON.stringify(renderReel(process.argv[2], process.argv[3], process.argv[4])));
}
