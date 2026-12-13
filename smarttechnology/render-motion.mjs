import { spawnSync } from 'node:child_process';
import { existsSync, statSync, readFileSync, writeFileSync, mkdtempSync, rmSync, copyFileSync, constants } from 'node:fs';
import { extname, resolve, dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { nativeMediaTool } from './prepare-image.mjs';
import { validateVideoPlan, inspectReel } from './render-reel.mjs';
import { loadAudioPlan, analyzeAudioSegment } from './prepare-audio.mjs';

export function renderMotionReel(background, product, logo, output, storyboard, audioPlanPath) {
  output = resolve(output);
  if (extname(output).toLowerCase() !== '.mp4' || existsSync(output)) throw new Error('Use a new MP4 output path.');
  const assets = [background, product, logo].map(path => resolve(path));
  for (const asset of assets) {
    if (!['.png', '.jpg', '.jpeg', '.webp'].includes(extname(asset).toLowerCase()) || statSync(asset).size > 20 * 1024 * 1024) throw new Error('Use local image assets of at most 20 MiB.');
  }
  if (extname(product).toLowerCase() !== '.png') throw new Error('Use the verified transparent PNG product cut-out.');
  if (statSync(storyboard).size > 32768) throw new Error('Storyboard exceeds 32 KiB.');
  const plan = validateVideoPlan(JSON.parse(readFileSync(storyboard, 'utf8')));
  const music = audioPlanPath ? loadAudioPlan(audioPlanPath) : null;
  const temporary = mkdtempSync(join(dirname(output), '.motion-'));
  try {
    const renderedPath = join(temporary, 'render.mp4');
    const savedPlan = join(temporary, 'plan.json');
    writeFileSync(savedPlan, JSON.stringify({ ...plan, style: 'motion_graphics' }));
    const cards = spawnSync(nativeMediaTool('render-cards.swift'), [savedPlan, temporary], { encoding: 'utf8', timeout: 30000 });
    if (cards.error || cards.status !== 0) throw new Error(`Motion title cards failed: ${cards.error?.message ?? cards.stderr.slice(-1000)}`);
    const args = [];
    for (const asset of [...assets, ...[0, 1, 2].map(i => join(temporary, `${i}.png`))]) args.push('-loop', '1', '-framerate', '30', '-i', asset);
    if (music) args.push('-ss', String(music.segment_start_seconds), '-i', music.track.file);
    else args.push('-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo');
    const period = music?.grid.period_seconds;
    const filters = [
      '[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,eq=brightness=-0.14:saturation=0.65[room]',
      `[1:v]scale=940:-1,format=rgba,fade=t=in:st=0:d=${music ? period / 2 : 0.7}:alpha=1[product]`,
      `[room][product]overlay=x='(W-w)/2+10*sin(t*0.5)':y='860+${music ? `4*(1-cos(2*PI*t/${period}))` : '18*sin(t*0.85)'}+90*pow(max(0,1-t/${music ? period * 2 : 1.4}),3)':eval=frame[hero]`,
      '[2:v]scale=110:110:force_original_aspect_ratio=decrease,format=rgba,fade=t=in:st=0.3:d=0.7:alpha=1[logo]',
      '[hero][logo]overlay=x=(W-w)/2:y=1600[brand]',
    ];
    for (let i = 0; i < 3; i++) {
      const start = music ? music.scene_starts[i] : i * 5;
      const end = music ? music.scene_starts[i + 1] ?? 15 : start + 5;
      filters.push(`[${i + 3}:v]format=rgba,fade=t=in:st=${start + (music ? 0 : 0.25)}:d=${music ? period / 2 : 0.4}:alpha=1,fade=t=out:st=${end - (music ? period / 4 : 0.35)}:d=${music ? period / 4 : 0.3}:alpha=1[card${i}]`);
      filters.push(`[${i === 0 ? 'brand' : `scene${i - 1}`}][card${i}]overlay=x=0:y='40*pow(max(0,1-(t-${start})/0.9),3)':eval=frame[scene${i}]`);
    }
    filters.push("[scene2]drawbox=x=90:y=1770:w=900:h=3:color=white@0.12:t=fill,crop=1080:1920,format=yuv420p[video]");
    if (music) filters.push('[6:a]atrim=duration=15,asetpts=PTS-STARTPTS,loudnorm=I=-16:TP=-1.5:LRA=9,afade=t=in:st=0:d=0.08,afade=t=out:st=14.65:d=0.35[audio]');
    const result = spawnSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', ...args,
      '-filter_complex_threads', '1', '-filter_complex', filters.join(';'), '-map', '[video]', '-map', music ? '[audio]' : '6:a:0', '-t', '15', '-c:v', 'libx264', '-preset', 'fast', '-crf', '22', '-pix_fmt', 'yuv420p', '-threads', '2', '-c:a', 'aac', '-ar', '48000', '-b:a', '128k', '-movflags', '+faststart', renderedPath], { encoding: 'utf8', timeout: 120000 });
    if (result.error || result.status !== 0) throw new Error(`Motion render failed: ${result.error?.message ?? result.stderr.slice(-1500)}`);
    const verified = inspectReel(renderedPath, 15, true);
    let audioLevels;
    if (music) {
      const measured = spawnSync('ffmpeg', ['-hide_banner', '-nostdin', '-i', renderedPath, '-vn', '-af', 'volumedetect', '-f', 'null', '-'], { encoding: 'utf8', timeout: 30000 });
      const peak = Number(measured.stderr?.match(/max_volume: ([-\d.]+) dB/)?.[1]);
      const mean = Number(measured.stderr?.match(/mean_volume: ([-\d.]+) dB/)?.[1]);
      if (measured.error || measured.status !== 0 || !Number.isFinite(peak) || !Number.isFinite(mean) || peak > -0.1 || mean < -45) throw new Error('Rendered music is missing, silent or clipping.');
      const finalGrid = analyzeAudioSegment(renderedPath);
      const phaseError = Math.min(finalGrid.first_beat_seconds, finalGrid.period_seconds - finalGrid.first_beat_seconds);
      if (Math.abs(finalGrid.bpm - music.grid.bpm) > 1 || phaseError > 0.07) throw new Error('Encoded soundtrack does not match the selected beat grid.');
      audioLevels = { peak_dbfs: peak, mean_dbfs: mean, encoded_estimated_bpm: finalGrid.bpm, beat_phase_error_ms: Math.round(phaseError * 1000) };
    }
    copyFileSync(renderedPath, output, constants.COPYFILE_EXCL);
    return { ...verified, path: output, method: 'layered_local_motion_graphics', native_motion_generation: false, video_api_calls: 0, ...(music ? { audio_mode: 'licensed_music', audio_usage: music.usage, audio_target_region: music.target_region, audio_territory_verified: music.territory_verified, audio_levels: audioLevels, audio_track: music.track, scene_starts: music.scene_starts, estimated_bpm: music.grid.bpm, trend_verified: music.trend_verified } : {}) };
  } finally { rmSync(temporary, { recursive: true, force: true }); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  if (![7, 8].includes(process.argv.length)) throw new Error('Usage: node render-motion.mjs BACKGROUND PRODUCT_CUTOUT LOGO NEW_OUTPUT.mp4 STORYBOARD.json [AUDIO_PLAN.json]');
  console.log(JSON.stringify(renderMotionReel(...process.argv.slice(2))));
}
