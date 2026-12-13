import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, rmSync, readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { prepareVideoReview, finalizeVisualReview } from './review-video.mjs';

test('video review captures distinct scene timestamps and one bounded JPEG sheet', { timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-review-'));
  try {
    const video = join(folder, 'colours.mp4');
    const encoded = spawnSync('ffmpeg', ['-v', 'error', '-nostdin', '-f', 'lavfi', '-i', 'color=c=red:s=1080x1920:r=1:d=5', '-f', 'lavfi', '-i', 'color=c=green:s=1080x1920:r=1:d=5', '-f', 'lavfi', '-i', 'color=c=blue:s=1080x1920:r=1:d=5', '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-filter_complex_threads', '1', '-filter_complex', '[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]', '-map', '[v]', '-map', '3:a', '-t', '15', '-c:v', 'libx264', '-preset', 'ultrafast', '-threads', '2', '-pix_fmt', 'yuv420p', '-c:a', 'aac', video], { encoding: 'utf8', timeout: 30000 });
    assert.equal(encoded.status, 0, encoded.stderr);
    const output = join(folder, 'review');
    const review = prepareVideoReview(video, output);
    assert.deepEqual(review.frames.slice(0, 3).map(frame => frame.second), [3, 8, 13]);
    for (const [index, frame] of review.frames.slice(0, 3).entries()) {
      const pixel = spawnSync('ffmpeg', ['-v', 'error', '-i', frame.path, '-vf', 'scale=1:1', '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], { timeout: 10000 }).stdout;
      assert.equal(pixel.indexOf(Math.max(...pixel)), index, `timestamp ${frame.second} must be ${['red', 'green', 'blue'][index]}`);
    }
    const bytes = readFileSync(review.contact_sheet);
    assert.equal(bytes.readUInt16BE(0), 0xffd8);
    assert.ok(bytes.length < 512 * 1024);
    assert.deepEqual(review.dimensions, { width: 1080, height: 1280 });
    const dimensions = JSON.parse(spawnSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=width,height', '-of', 'json', review.contact_sheet], { encoding: 'utf8' }).stdout).streams[0];
    assert.equal(dimensions.width, 1080);
    assert.equal(dimensions.height, 1280);
    assert.equal(review.distinct_settled_frames, true);
    assert.equal(review.published, false);
    const reportPath = join(output, 'visual-review.json');
    const report = { video_sha256: review.video_sha256, observations: ['Three differently coloured scenes observed'], checks: { distinct_scenes: 'pass' }, model_review_status: 'completed_visual_inspection', owner_approved: false, published: false };
    writeFileSync(reportPath, JSON.stringify(report) + '}\\n');
    assert.equal(finalizeVisualReview(output).serialization_repaired, true);
    assert.deepEqual(JSON.parse(readFileSync(reportPath, 'utf8')), report);
    for (const changed of [{ owner_approved: true }, { published: true }, { video_sha256: 'invalid' }, { observations: [] }]) {
      const invalid = JSON.stringify({ ...report, ...changed });
      writeFileSync(reportPath, invalid);
      assert.throws(() => finalizeVisualReview(output), /review|hash|approval/i);
      assert.equal(readFileSync(reportPath, 'utf8'), invalid);
    }
    assert.throws(() => prepareVideoReview(video, output), /exists/i);
    assert.equal(existsSync(review.contact_sheet), true);
    assert.throws(() => prepareVideoReview(join(folder, 'missing.mp4'), join(folder, 'failed')), /verify|ENOENT/i);
    assert.ok(!readdirSync(folder).includes('failed'));
  } finally { rmSync(folder, { recursive: true, force: true }); }
});
