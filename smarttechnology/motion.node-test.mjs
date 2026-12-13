import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, writeFileSync, rmSync, existsSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { renderMotionReel } from './render-motion.mjs';

test('motion renderer rejects invalid assets, plans and existing outputs before rendering', () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-motion-'));
  try {
    const photo = join(folder, 'product.png');
    writeFileSync(photo, 'invalid image');
    const output = join(folder, 'preview.mp4');
    writeFileSync(output, 'preserve existing');
    assert.throws(() => renderMotionReel(photo, photo, photo, output, photo), /new MP4/i);
    assert.throws(() => renderMotionReel(photo, photo, photo, join(folder, 'other.mp4'), photo), /JSON|Unexpected/i);
    assert.equal(existsSync(join(folder, 'other.mp4')), false);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});

test('failed motion encoding leaves no final video or temporary layers', { skip: process.platform !== 'darwin', timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-motion-failure-'));
  try {
    const photo = join(folder, 'invalid.png');
    writeFileSync(photo, 'not a real image');
    const plan = join(folder, 'plan.json');
    writeFileSync(plan, JSON.stringify({ format: '9:16', duration_seconds: 15, audio: 'silent', publishing_status: 'draft_only', scenes: Array.from({ length: 3 }, () => ({ duration_seconds: 5, camera: 'gentle_push_in', headline: 'Verified model', subline: 'Verified specification' })) }));
    const output = join(folder, 'preview.mp4');
    assert.throws(() => renderMotionReel(photo, photo, photo, output, plan), /Motion render failed/);
    assert.equal(existsSync(output), false);
    assert.ok(!readdirSync(folder).some(name => name.startsWith('.motion-')));
  } finally { rmSync(folder, { recursive: true, force: true }); }
});
