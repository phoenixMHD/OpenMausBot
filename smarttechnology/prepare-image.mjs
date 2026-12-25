import { spawnSync } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';
import { readFileSync, statSync, mkdirSync, existsSync, renameSync, rmSync } from 'node:fs';
import { extname, resolve, join } from 'node:path';
import { homedir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

export function nativeMediaTool(filename, cache = join(homedir(), 'Library/Caches/SmartTechnology')) {
  if (process.platform !== 'darwin') throw new Error('Native media rendering requires macOS.');
  const source = fileURLToPath(new URL(filename, import.meta.url));
  const key = createHash('sha256').update(readFileSync(source)).digest('hex').slice(0, 16);
  mkdirSync(cache, { recursive: true, mode: 0o700 });
  const executable = join(cache, `product-image-${key}`);
  if (!existsSync(executable)) {
    const temporary = executable+'.'+randomUUID();
    try {
      const compiled = spawnSync('swiftc', ['-O', source, '-o', temporary], { encoding: 'utf8', timeout: 120000 });
      if (compiled.error || compiled.status !== 0) throw new Error(`Local media compilation failed: ${compiled.error?.message ?? compiled.stderr.slice(-1800)}`);
      renameSync(temporary,executable);
    } finally {rmSync(temporary,{force:true});}
  }
  return executable;
}

export function prepareProductImage(image, logo, output, background, isolation = 'auto') {
  if (!['auto','vision_refined','vision_center','vision_center_refined'].includes(isolation)) throw new Error('Use auto or vision_refined isolation; approved supplier flyers may use vision_center or vision_center_refined.');
  for (const path of [image, logo, ...(background ? [background] : [])]) {
    if (!['.png', '.jpg', '.jpeg', '.webp'].includes(extname(path).toLowerCase())) throw new Error('Use a PNG, JPEG or WebP image.');
    if (statSync(path).size > 20 * 1024 * 1024) throw new Error('Image exceeds 20 MiB.');
  }
  if (!background) throw new Error('A Luna-generated background is required; the old template is disabled.');
  if (extname(output).toLowerCase() !== '.png' || existsSync(output) || existsSync(output.replace(/\.png$/i, '-cutout.png'))) throw new Error('Use a new PNG output path.');
  if (process.platform !== 'darwin') throw new Error('Local product isolation requires macOS 14 or later.');
  const executable = nativeMediaTool('prepare-product.swift');
  const rendered = spawnSync(executable, [resolve(image), resolve(logo), resolve(output), resolve(background), isolation], { encoding: 'utf8', timeout: 90000 });
  if (rendered.error || rendered.status !== 0) throw new Error(`Product isolation held: ${rendered.error?.message ?? rendered.stderr.slice(-1000)}`);
  return JSON.parse(rendered.stdout);
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  if (![6,7].includes(process.argv.length)) throw new Error('Usage: node prepare-image.mjs SOURCE LOGO NEW_OUTPUT.png BACKGROUND [auto|vision_refined]');
  console.log(JSON.stringify(prepareProductImage(process.argv[2], process.argv[3], process.argv[4], process.argv[5], process.argv[6])));
}
