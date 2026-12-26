import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, writeFileSync, readFileSync, rmSync, readdirSync } from 'node:fs';
import { spawnSync, spawn } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { prepareProductImage } from './prepare-image.mjs';

test('central masks tolerate a product hole and preserve transparent margins without accepting opaque photos', {skip:process.platform!=='darwin',timeout:60000},()=>{
 const folder=mkdtempSync(join(tmpdir(),'saman-mask-'));
 try {
  const functions=readFileSync(new URL('./prepare-product.swift',import.meta.url),'utf8').split('\ndo {')[0];
  const fixture=join(folder,'main.swift');
  writeFileSync(fixture,functions+`
var labels=[UInt8](repeating:0,count:10000)
for y in 25..<75 {for x in 25..<75 {labels[y*100+x]=1}}
labels[50*100+50]=0
precondition(centralInstance(labels,width:100,height:100,rowBytes:100)==1)
for y in 30..<70 {for x in 30..<50 {labels[y*100+x]=2}}
precondition(centralInstance(labels,width:100,height:100,rowBytes:100)==nil)
let width=120,height=100
var pixels=[UInt8](repeating:0,count:width*height*4)
for y in 5..<85 {for x in 40..<80 {let i=(y*width+x)*4;pixels[i]=40;pixels[i+1]=80;pixels[i+2]=120;pixels[i+3]=255}}
func make(_ bytes:[UInt8])->CGImage {
 let provider=CGDataProvider(data:Data(bytes) as CFData)!
 return CGImage(width:width,height:height,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:width*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.premultipliedLast.rawValue),provider:provider,decode:nil,shouldInterpolate:false,intent:.defaultIntent)!
}
let trimmed=try trimmedForeground(make(pixels))
precondition(trimmed.width==46 && trimmed.height==86)
var result=[UInt8](repeating:0,count:trimmed.width*trimmed.height*4),unchanged=0
result.withUnsafeMutableBytes { bytes in
 let context=CGContext(data:bytes.baseAddress,width:trimmed.width,height:trimmed.height,bitsPerComponent:8,bytesPerRow:trimmed.width*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)!
 context.draw(trimmed,in:CGRect(x:0,y:0,width:trimmed.width,height:trimmed.height));let data=bytes.bindMemory(to:UInt8.self)
 for i in stride(from:0,to:data.count,by:4) {if data[i]==40 && data[i+1]==80 && data[i+2]==120 && data[i+3]==255 {unchanged+=1}}
}
precondition(unchanged==3200)
do { _ = try trimmedForeground(make([UInt8](repeating:255,count:pixels.count)));fatalError("Opaque source was accepted") } catch {}
print("mask and opacity checks passed")
`);
  const result=spawnSync('swift',[fixture],{encoding:'utf8',timeout:60000});
  assert.equal(result.status,0,result.stderr);assert.match(result.stdout,/checks passed/);
 } finally {rmSync(folder,{recursive:true,force:true});}
});

test('concurrent cold native compilation exposes only complete executables', {skip:process.platform!=='darwin',timeout:120000},async()=>{
 const folder=mkdtempSync(join(tmpdir(),'saman-compiler-')),source=join(folder,'fixture.swift'),cache=join(folder,'cache');
 try {
  writeFileSync(source,`print("${folder}")`);
  const run=()=>new Promise(resolve=>{
   const child=spawn(process.execPath,['--input-type=module','-e',`import {nativeMediaTool} from ${JSON.stringify(new URL('./prepare-image.mjs',import.meta.url).href)}; console.log(nativeMediaTool(process.argv[1],process.argv[2]));`,source,cache]);
   let output='',error='';child.stdout.on('data',x=>output+=x);child.stderr.on('data',x=>error+=x);child.on('close',code=>resolve({code,output:output.trim(),error}));
  });
  const results=await Promise.all([run(),run()]);
  for(const result of results){assert.equal(result.code,0,result.error);assert.ok(result.output.startsWith(cache+'/'));assert.equal(spawnSync(result.output,[],{encoding:'utf8'}).stdout.trim(),folder);}
  assert.equal(results[0].output,results[1].output);assert.equal(readdirSync(cache).length,1);
 } finally {rmSync(folder,{recursive:true,force:true});}
});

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
    writeFileSync(source, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAFAAAAA8CAIAAAB+RarbAAAA7ElEQVR4nO3bPU7DMBxA8ZenrAyoYWZm5iQ9DifgOD0Jc2dmWjFwgDKwMCEoUqP05bdYlmXF1l/+UuzhdDpRIjHjV3I4HIBpmlig4/H4PbvZbH4V4WmZvf0rU70lOIYlZliXpSsnMRIjMRIjMdI8PJznYfvEHPa75xki/Pb+wQJJjMRIzMjybe8ffyjdvb6kIywxEiMx41zbo7l2aRIjMRIjMePFvjTXLFWPsMRIjMRIjMRIjMRIjMRIjMRIjGfXvLu9oXY83P/jL95cJEZiJEZihvXq4ZWT8hOAwmVxiZEYiRnWZenKOXcDLu0T2Yck71kPQIsAAAAASUVORK5CYII=', 'base64'));
    const result = prepareProductImage(source, source, join(folder, 'scene.png'), source);
    const probe = join(folder, 'probe.swift');
    writeFileSync(probe, `import AppKit
import ImageIO
let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL, nil)!
let image = CGImageSourceCreateImageAtIndex(source, 0, nil)!
let width = image.width, height = image.height
var pixels = [UInt8](repeating: 0, count: width * height * 4)
var partial = 0, white = 0, blue = 0, accessory = 0, speckles = 0, paleAccessory = 0
pixels.withUnsafeMutableBytes { bytes in
 let context = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)!
 context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
 let data = bytes.bindMemory(to: UInt8.self)
 for p in stride(from: 0, to: data.count, by: 4) {
  let a = data[p+3]
  if a > 0 && a < 255 { partial += 1 }
  if a == 255 && data[p] == 236 && data[p+1] == 236 && data[p+2] == 236 { paleAccessory += 1 }
  if a == 255 && data[p] == 235 && data[p+1] == 235 && data[p+2] == 235 { speckles += 1 }
  if a == 255 && data[p] == 255 && data[p+1] == 255 && data[p+2] == 255 { white += 1 }
  if a == 255 && data[p] == 40 && data[p+1] == 80 && data[p+2] == 120 { blue += 1 }
  if a == 255 && data[p] == 80 && data[p+1] == 30 && data[p+2] == 50 { accessory += 1 }
 }
}
print("\\(partial) \\(white) \\(blue) \\(accessory) \\(speckles) \\(paleAccessory)")
`);
    const checked = spawnSync('swift', [probe, result.cutout], { encoding: 'utf8', timeout: 60000 });
    assert.equal(checked.status, 0, checked.stderr);
    const [partial, white, blue, accessory, speckles, paleAccessory] = checked.stdout.trim().split(/\s+/).map(Number);
    assert.ok(partial >= 20, 'anti-aliased edge pixels must retain fractional coverage');
    assert.equal(speckles, 0, 'detached near-white JPEG speckles must not survive');
    assert.equal(paleAccessory, 25, 'a small detached pale accessory is preserved');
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

for(const matte of [248,245]) test(`multi-pixel JPEG matte ${matte} loses white contamination without changing opaque interiors`, {skip:process.platform!=='darwin',timeout:120000},()=>{
 const folder=mkdtempSync(join(tmpdir(),'saman-wide-matte-'));
 try {
  const source=join(folder,'source.png'),fixture=join(folder,'fixture.swift');
  writeFileSync(fixture,`import AppKit
import ImageIO
import UniformTypeIdentifiers
var pixels=[UInt8](repeating:255,count:100*80*4)
for (inset,gray) in [(0,255),(10,${matte}),(18,225),(19,205),(20,80),(21,40)] {
 for y in inset..<(80-inset) { for x in inset..<(100-inset) {for channel in 0..<3 {pixels[(y*100+x)*4+channel]=UInt8(gray)}}}
}
let provider=CGDataProvider(data:Data(pixels) as CFData)!
let image=CGImage(width:100,height:80,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:400,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.premultipliedLast.rawValue),provider:provider,decode:nil,shouldInterpolate:false,intent:.defaultIntent)!
let d=CGImageDestinationCreateWithURL(URL(fileURLWithPath:CommandLine.arguments[1]) as CFURL,UTType.png.identifier as CFString,1,nil)!
CGImageDestinationAddImage(d,image,nil); CGImageDestinationFinalize(d)
`);
  const created=spawnSync('swift',[fixture,source],{encoding:'utf8',timeout:60000});assert.equal(created.status,0,created.stderr);
  const result=prepareProductImage(source,source,join(folder,'scene.png'),source);
  const probe=join(folder,'probe.swift');
  writeFileSync(probe,`import AppKit
import ImageIO
let image=CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(URL(fileURLWithPath:CommandLine.arguments[1]) as CFURL,nil)!,0,nil)!
var pixels=[UInt8](repeating:0,count:image.width*image.height*4), opaqueMatte=0, interior=0, partial=0
pixels.withUnsafeMutableBytes { bytes in
 let c=CGContext(data:bytes.baseAddress,width:image.width,height:image.height,bitsPerComponent:8,bytesPerRow:image.width*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)!
 c.draw(image,in:CGRect(x:0,y:0,width:image.width,height:image.height)); let d=bytes.bindMemory(to:UInt8.self)
 for p in stride(from:0,to:d.count,by:4) {
  if d[p+3]==255 && (d[p]==245 || d[p]==225 || d[p]==205) {opaqueMatte += 1}
  if d[p+3]==255 && d[p]==40 {interior += 1}
  if d[p+3]>0 && d[p+3]<255 {partial += 1}
 }
}
print("\\(opaqueMatte) \\(interior) \\(partial)")
`);
  const checked=spawnSync('swift',[probe,result.cutout],{encoding:'utf8',timeout:60000});assert.equal(checked.status,0,checked.stderr);
  const [opaqueMatte,interior,partial]=checked.stdout.trim().split(/\s+/).map(Number);
  assert.equal(opaqueMatte,0,'the wider neutral matte fringe must not remain opaque');
  assert.equal(interior,58*38,'opaque product pixels must remain unchanged');
  assert.ok(partial>300,'matte coverage must remain antialiased rather than hard-eroded');
 } finally {rmSync(folder,{recursive:true,force:true});}
});
