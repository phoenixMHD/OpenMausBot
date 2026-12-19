import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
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
    assert.throws(() => prepareProductImage(photo, photo, join(folder, 'new.png'), photo, 'invented'), /auto or vision_refined/);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});


test('white catalogue backgrounds preserve separate accessories and trim empty borders', { skip: process.platform !== 'darwin', timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-accessory-'));
  try {
    const source = join(folder, 'source.png');
    writeFileSync(source, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAAyCAIAAABET8urAAAAc0lEQVR4nO3PwRGAIBAEQSIxMEM0CFPT9z3gg8UB9tQGsF2en1WyD4wOePeAY8d5f7gxpHbAMWBgYGDg1IBjwMDAwMCpAceAgYGBgVMDjgEDAwMDpwYcmxN8NesCzxkwcD3gFQIGrrckuCfg3QPePeDdewHyScs/ru81EAAAAABJRU5ErkJggg==', 'base64'));
    const result = prepareProductImage(source, source, join(folder, 'scene.png'), source);
    assert.equal(result.isolation_method, 'border_connected_white_background');
    assert.equal(result.cutout_width, 66);
    assert.equal(result.cutout_height, 44);
    assert.equal(result.requires_visual_review, true);
    assert.equal(result.published, false);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});


test('white-matte JPEG edges gain coverage alpha without erasing interiors or accessories', { skip: process.platform !== 'darwin', timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-matte-'));
  try {
    const source = join(folder, 'source.png');
    writeFileSync(source, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAA8CAIAAAB+RarbAAAAjklEQVR4nO3ZoQ3DMBRFUU8SXNxJPE5mLijoAgmtCiIlsmL3+Vw9aukf7LJNVul9wN0BpwecHnB6wOkBpwecHvCZHnXtsj7g1/sDDAwM3ABcl+fBgIGBgS+Bf54DAwMDjw1uOGBgYGBgYGBgYGBg4IHB2zCfafeBBwkY+CvgP2w68KmA0wNODzg94PSmA+9fl9YLyXsEDQAAAABJRU5ErkJggg==', 'base64'));
    const result = prepareProductImage(source, source, join(folder, 'scene.png'), source);
    const probe = join(folder, 'probe.swift');
    writeFileSync(probe, `import AppKit
import ImageIO
let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL, nil)!
let image = CGImageSourceCreateImageAtIndex(source, 0, nil)!
let width = image.width, height = image.height
var pixels = [UInt8](repeating: 0, count: width * height * 4)
var partial = 0, white = 0, blue = 0, accessory = 0
pixels.withUnsafeMutableBytes { bytes in
 let context = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)!
 context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
 let data = bytes.bindMemory(to: UInt8.self)
 for p in stride(from: 0, to: data.count, by: 4) {
  let a = data[p+3]
  if a > 0 && a < 255 { partial += 1 }
  if a == 255 && data[p] == 255 && data[p+1] == 255 && data[p+2] == 255 { white += 1 }
  if a == 255 && data[p] == 40 && data[p+1] == 80 && data[p+2] == 120 { blue += 1 }
  if a == 255 && data[p] == 80 && data[p+1] == 30 && data[p+2] == 50 { accessory += 1 }
 }
}
print("\\(partial) \\(white) \\(blue) \\(accessory)")
`);
    const checked = spawnSync('swift', [probe, result.cutout], { encoding: 'utf8', timeout: 60000 });
    assert.equal(checked.status, 0, checked.stderr);
    const [partial, white, blue, accessory] = checked.stdout.trim().split(/\s+/).map(Number);
    assert.ok(partial >= 20, 'anti-aliased edge pixels must retain fractional coverage');
    assert.equal(white, 25, 'enclosed white product detail is preserved');
    assert.equal(blue, 1175, 'opaque product interior is unchanged');
    assert.equal(accessory, 300, 'separate accessory is unchanged');
  } finally { rmSync(folder, { recursive: true, force: true }); }
});


test('pale silver product bodies are not flood-filled as white background', { skip: process.platform !== 'darwin', timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-silver-'));
  try {
    const source = join(folder, 'source.png');
    writeFileSync(source, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAA8CAIAAAB+RarbAAAAb0lEQVR4nO3PsQ3AIAADQfZfNV1KKkagQEpkcz/B35iXNf4e+Drg9oDbA24PuL0N+A3sFPxEBQwMDBwVMDAwcFTAwMDAUQEDAwNHBQwMDBwVMDAwcFTAwMDAUQEDb8FxHYH7Am4PuD3g9oDbuw68ALCNW9A0UUvuAAAAAElFTkSuQmCC', 'base64'));
    const result = prepareProductImage(source, source, join(folder, 'scene.png'), source);
    assert.equal(result.isolation_method, 'border_connected_white_background');
    assert.equal(result.cutout_width, 66);
    assert.equal(result.cutout_height, 46);
    const probe = join(folder, 'silver-probe.swift');
    writeFileSync(probe, `import AppKit
import ImageIO
let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL, nil)!
let image = CGImageSourceCreateImageAtIndex(source, 0, nil)!
var pixels = [UInt8](repeating: 0, count: image.width * image.height * 4)
var partial = 0, silver = 0
pixels.withUnsafeMutableBytes { bytes in
 let context = CGContext(data: bytes.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)!
 context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
 let data = bytes.bindMemory(to: UInt8.self)
 for p in stride(from: 0, to: data.count, by: 4) {
  if data[p+3] > 0 && data[p+3] < 255 { partial += 1 }
  if data[p+3] == 255 && data[p] == 235 && data[p+1] == 235 && data[p+2] == 235 { silver += 1 }
 }
}
print("\\(partial) \\(silver)")
`);
    const checked = spawnSync('swift', [probe, result.cutout], { encoding: 'utf8', timeout: 60000 });
    assert.equal(checked.status, 0, checked.stderr);
    const [partial, silver] = checked.stdout.trim().split(/\s+/).map(Number);
    assert.ok(partial >= 180, 'pale anti-aliased borders lose their white matte');
    assert.equal(silver, 2204, 'silver body pixels remain fully opaque and unchanged');
  } finally { rmSync(folder, { recursive: true, force: true }); }
});
