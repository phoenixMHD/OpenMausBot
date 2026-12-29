import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { validatePoster, renderPoster } from './render-poster.mjs';

const plan = { headline: 'MacBook Pro 16 / M5', subline: 'MGE44AB/A', cta: 'پەیوەندیمان پێوە بکەن',
  specifications: [{ label: 'ڕام', value: '24 GB' }, { label: 'بۆشایی هەڵگرتن', value: '1 TB' }, { label: 'ڕەنگ', value: 'زیوی' }],
  price: { amount: '6353999', currency: 'IQD', delivery_included: true } };

test('electronics poster uses only available verified facts',()=>{assert.equal(validatePoster({...plan,presentation:'electronics',specifications:[]}).specifications.length,0);assert.throws(()=>validatePoster({...plan,presentation:'catalogue',specifications:[]}));});

test('delivery-exclusive prices remain explicit',()=>{assert.equal(validatePoster({...plan,price:{...plan.price,delivery_included:false}}).price.delivery_included,false);});

test('manual batch artwork cannot advertise a unit price or free delivery',()=>{
 const price={mode:'manual_quote',batch_only:true,currency:'IQD',delivery_included:false};
 assert.equal(validatePoster({...plan,price}).price.mode,'manual_quote');
 assert.throws(()=>validatePoster({...plan,price:{...price,amount:'5000'}}));
 assert.throws(()=>validatePoster({...plan,price:{...price,delivery_included:true}}));
});

test('a poster accepts verified Sorani copy and the exact approved IQD price', () => {
  assert.equal(validatePoster(plan), plan);
  assert.equal(validatePoster({ ...plan, specifications: plan.specifications.slice(0, 2) }).specifications.length, 2);
});

test('ambiguous currency, unquoted delivery, overflow and multiline text are held', () => {
  assert.throws(() => validatePoster({ ...plan, format: 'reel' }), /feed or story/);
  assert.throws(() => validatePoster({ ...plan, presentation: 'invented-angle' }), /studio, catalogue or electronics/);
  for (const price of [{ ...plan.price, currency: 'USD' }, { ...plan.price, delivery_included: null }, { ...plan.price, amount: '6,353,999' }, { ...plan.price, amount: '9999999999999' }]) {
    assert.throws(() => validatePoster({ ...plan, price }), /approved whole-IQD/);
  }
  assert.throws(() => validatePoster({ ...plan, headline: 'One\nTwo' }), /short headline/);
  assert.throws(() => validatePoster({ ...plan, specifications: [] }), /three verified/);
});

test('opaque product photographs are held before any poster is saved', { skip: process.platform !== 'darwin', timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-opaque-'));
  try {
    const source = join(folder, 'source.png'), file = join(folder, 'plan.json'), output = join(folder, 'poster.png');
    writeFileSync(source, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7d0AAAAASUVORK5CYII=', 'base64'));
    writeFileSync(file, JSON.stringify({ ...plan, presentation: 'catalogue' }));
    assert.throws(() => renderPoster(source, source, source, file, output), /background removal/);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});

test('native poster renders Sorani and preserves an existing output', { skip: process.platform !== 'darwin', timeout: 120000 }, () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-poster-'));
  try {
    const source = join(folder, 'source.png'), file = join(folder, 'plan.json'), output = join(folder, 'poster.png');
    writeFileSync(source, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAA8CAYAAADxJz2MAAAAaklEQVR4nO3QQQ3AMBDAsEIciMIp541EP7k5Ugh4LUmSJEnS5J593r8MECDA9AABAkwPECDA9AABAkwPECDA9AABAkwPECDA9AABAkwPECDA9AABAkwPECDA9AABAkwPEOBAQEmSJEm60gf3HjFwiC28yAAAAABJRU5ErkJggg==', 'base64'));
    writeFileSync(file, JSON.stringify(plan));
    const report = renderPoster(source, source, source, file, output);
    assert.equal(report.width, 1080); assert.equal(report.height, 1350);
    assert.equal(report.background_removed, true); assert.ok(report.transparent_fraction >= 0.02);
    assert.equal(report.product_redrawn, false); assert.equal(report.published, false);
    assert.throws(() => renderPoster(source, source, source, file, output), /new PNG/);
    writeFileSync(file, JSON.stringify({ ...plan, format: 'story' }));
    const story = renderPoster(source, source, source, file, join(folder, 'story.png'));
    assert.equal(story.width, 1080); assert.equal(story.height, 1920);
    assert.equal(story.safe_area_top, 285); assert.equal(story.safe_area_bottom, 285);
    writeFileSync(file, JSON.stringify({ ...plan, presentation: 'catalogue' }));
    const catalogue = renderPoster(source, source, source, file, join(folder, 'catalogue.png'));
    assert.equal(catalogue.presentation, 'catalogue');
    assert.equal(catalogue.product_redrawn, false);
    writeFileSync(file, JSON.stringify({...plan,price:{mode:'manual_quote',batch_only:true,currency:'IQD',delivery_included:false}}));
    const batch=renderPoster(source,source,source,file,join(folder,'batch.png'));
    assert.equal(batch.price.mode,'manual_quote');assert.equal(batch.price.amount,undefined);
  } finally { rmSync(folder, { recursive: true, force: true }); }
});
