import assert from 'node:assert/strict';
import { test } from 'node:test';
import { validateVideoPlan } from './render-reel.mjs';

const plan = () => ({ format: '9:16', duration_seconds: 15, audio: 'silent', publishing_status: 'draft_only', scenes: [
  { duration_seconds: 5, headline: 'Macbook Pro 16 / M5', subline: 'MGE44AB/A', camera: 'gentle_push_in' },
  { duration_seconds: 5, headline: 'ڕام: 24GB', subline: 'بۆشایی هەڵگرتن: 1 TB', camera: 'gentle_push_in' },
  { duration_seconds: 5, headline: 'پرسیارت هەیە؟', subline: 'نامەمان بۆ بنێرە', camera: 'gentle_push_in' },
] });

test('storyboards keep the bounded Sorani product-reel format', () => {
  assert.equal(validateVideoPlan(plan()).scenes[1].headline, 'ڕام: 24GB');
  for (const field of [{ duration_seconds: 30 }, { audio: 'voice-over' }, { format: '16:9' }, { publishing_status: 'published' }]) assert.throws(() => validateVideoPlan({ ...plan(), ...field }), /storyboard/i);
  const changed = plan(); changed.scenes[0].duration_seconds = 10;
  assert.throws(() => validateVideoPlan(changed), /storyboard/i);
  assert.throws(() => validateVideoPlan({ ...plan(), scenes: [null, ...plan().scenes.slice(1)] }), /storyboard/i);
});

test('storyboard text cannot overflow or inject hidden/control lines', () => {
  for (const text of ['a'.repeat(121), 'first\nsecond', '\u202efake']) {
    const changed = plan(); changed.scenes[0].headline = text;
    assert.throws(() => validateVideoPlan(changed), /text/i);
  }
});
