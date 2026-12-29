import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { resolve, extname } from 'node:path';
import { pathToFileURL } from 'node:url';
import { nativeMediaTool } from './prepare-image.mjs';

export function validatePoster(plan) {
  if (!['studio', 'catalogue', 'electronics'].includes(plan.presentation ?? 'studio')) throw new Error('Poster presentation must be studio, catalogue or electronics.');
  if (!['feed', 'story'].includes(plan.format ?? 'feed')) throw new Error('Poster format must be feed or story.');
  const short = (value, max) => typeof value === 'string' && value.trim().length > 0 && value.length <= max && !/[\n\r\x00-\x1f]/.test(value);
  if (!short(plan.headline, 60) || !short(plan.subline, 70) || !short(plan.cta, 60)
      || !Array.isArray(plan.specifications) || !(plan.presentation === 'electronics' ? [0,1,2,3] : [2,3]).includes(plan.specifications.length)
      || plan.specifications.some(row => !short(row.label, 30) || !short(row.value, 30))) throw new Error('Use a short headline, descriptive subline, CTA and two or three verified specifications.');
  if (plan.price?.mode === 'manual_quote') {
    if (plan.price.amount !== undefined || typeof plan.price.batch_only !== 'boolean' || plan.price.currency !== 'IQD' || plan.price.delivery_included !== false) throw new Error('Manual quote artwork cannot advertise a unit amount or included delivery.');
  } else if (!/^[1-9][0-9]{0,11}$/.test(plan.price?.amount ?? '') || plan.price.currency !== 'IQD' || typeof plan.price.delivery_included !== 'boolean') throw new Error('Use the approved whole-IQD sale price with an explicit delivery policy.');
  return plan;
}

export function renderPoster(background, cutout, logo, planPath, output) {
  for (const path of [background, cutout, logo]) {
    if (!['.png', '.jpg', '.jpeg', '.webp'].includes(extname(path).toLowerCase()) || statSync(path).size > 20 * 1024 * 1024) throw new Error('Use bounded image files.');
  }
  if (extname(output).toLowerCase() !== '.png' || existsSync(output)) throw new Error('Use a new PNG output path.');
  if (statSync(planPath).size > 16384) throw new Error('Poster plan exceeds 16 KiB.');
  const plan = validatePoster(JSON.parse(readFileSync(planPath, 'utf8')));
  const result = spawnSync(nativeMediaTool('render-poster.swift'), [background, cutout, logo, planPath, output].map(path => resolve(path)), { encoding: 'utf8', timeout: 90000 });
  if (result.error || result.status !== 0) throw new Error(`Poster held: ${result.error?.message ?? result.stderr.slice(-1200)}`);
  const sha256 = path => createHash('sha256').update(readFileSync(path)).digest('hex');
  return { ...JSON.parse(result.stdout), cutout_path: resolve(cutout), cutout_sha256: sha256(cutout), media_sha256: sha256(output), price: plan.price, native_text_rendering: true, product_redrawn: false, published: false };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  if (process.argv.length !== 7) throw new Error('Usage: node render-poster.mjs BACKGROUND CUTOUT LOGO PLAN.json NEW_OUTPUT.png');
  console.log(JSON.stringify(renderPoster(...process.argv.slice(2))));
}
