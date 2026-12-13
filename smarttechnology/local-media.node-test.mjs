import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { prepareProductImage } from './prepare-image.mjs';

test('local media preparation rejects missing or non-image input before compiling', () => {
  assert.throws(() => prepareProductImage('/missing/product.jpg', '/missing/logo.png', '/tmp/example.png'), /ENOENT/);
  assert.throws(() => prepareProductImage(import.meta.filename, import.meta.filename, '/tmp/example.png'), /PNG, JPEG or WebP/);
});

test('a supplied scene must be a supported image before native processing', () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-background-'));
  try {
    const photo = join(folder, 'photo.jpg');
    writeFileSync(photo, 'not-an-image');
    assert.throws(() => prepareProductImage(photo, photo, join(folder, 'new.png'), import.meta.filename), /PNG, JPEG or WebP/);
    assert.throws(() => prepareProductImage(photo, photo, join(folder, 'new.png')), /background is required/);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});
