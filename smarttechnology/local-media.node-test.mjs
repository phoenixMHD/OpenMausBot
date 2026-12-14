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


test('white catalogue backgrounds preserve separate accessories and trim empty borders', { skip: process.platform !== 'darwin', timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-accessory-'));
  try {
    const source = join(folder, 'source.png');
    writeFileSync(source, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAAyCAIAAABET8urAAAAc0lEQVR4nO3PwRGAIBAEQSIxMEM0CFPT9z3gg8UB9tQGsF2en1WyD4wOePeAY8d5f7gxpHbAMWBgYGDg1IBjwMDAwMCpAceAgYGBgVMDjgEDAwMDpwYcmxN8NesCzxkwcD3gFQIGrrckuCfg3QPePeDdewHyScs/ru81EAAAAABJRU5ErkJggg==', 'base64'));
    const result = prepareProductImage(source, source, join(folder, 'scene.png'), source);
    assert.equal(result.isolation_method, 'border_connected_white_background');
    assert.equal(result.cutout_width, 60);
    assert.equal(result.cutout_height, 38);
    assert.equal(result.requires_visual_review, true);
    assert.equal(result.published, false);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});
