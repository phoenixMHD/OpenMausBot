import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {buildArtwork,approveArtwork} from './prepare-artwork.mjs';

test('artwork preparation completes both unapproved drafts; review is explicit and hash bound',()=>{
 const state=mkdtempSync(join(tmpdir(),'saman-artwork-'));
 try {
  const source=join(state,'source.png');writeFileSync(source,'source');
  const logo=join(state,'logo.png');writeFileSync(logo,'logo');const background=join(state,'background.png');writeFileSync(background,'background');
  writeFileSync(join(state,'workflow.json'),JSON.stringify({approved_logo:logo,daily:{approved_backgrounds:[background]}}));
  writeFileSync(join(state,'products.json'),JSON.stringify({products:{p:{source_observation:{local_image:source,sku:'PRIVATE-SKU',specifications:[{label:'RAM',value:'8 GB'},{label:'Storage',value:'256 GB'}]}}}}));
  writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[]}));
  const brief=join(state,'brief.json');writeFileSync(brief,JSON.stringify({headline:'Product',subline:'Verified product',specifications:[{label:'RAM',value:'8 GB'},{label:'Storage',value:'256 GB'}],captions:{facebook:'Product. Contact us.',instagram:'Product. More details in DMs.'}}));
  const quote={product_id:'p',source_fingerprint:'fresh',sale_price:{amount:'120000',currency:'IQD',delivery_included:true}};
  const services={quote:()=>quote,prepare:(a,b,out)=>{writeFileSync(out,'scene');const cutout=out.replace('.png','-cutout.png');writeFileSync(cutout,'cutout');return {cutout};},render:(a,b,c,d,out)=>{writeFileSync(out,'poster');return {background_removed:true,cutout_path:b};}};
  const original=JSON.parse(readFileSync(brief));
  writeFileSync(brief,JSON.stringify({...original,specifications:['8 GB','256 GB']}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'bad-schema'),services),/must be objects/);
  writeFileSync(brief,JSON.stringify({...original,background_path:'/other.png'}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'forbidden'),services),/approved Luna/);
  writeFileSync(brief,JSON.stringify({...original,specifications:[{label:'RAM',value:'8 GB 16 GB'},original.specifications[1]]}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'ambiguous'),services),/verified source rows/);
  writeFileSync(brief,JSON.stringify(original));
  const result=buildArtwork(state,'p',brief,join(state,'artwork'),services);
  assert.equal(result.packages.length,2);assert.ok(result.packages.every(p=>p.media_review.passed===false));
  assert.throws(()=>approveArtwork(state,result.bundle_path,{}),/visual review/);
  const review={source_matches:true,background_removed:true,edges_clean:true,copy_and_price_correct:true,observations:'Compared source, cutout and final artwork; no white panel or halo.',hashes:result.hashes};
  const accepted=approveArtwork(state,result.bundle_path,review);
  assert.ok(accepted.packages.every(p=>p.media_review.passed));
  writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[{product_id:'p',network:'facebook',status:'published'},{product_id:'p',network:'instagram',status:'uncertain'}]}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'repost'),services),/never prepare a repost/);
  writeFileSync(result.poster,'changed');assert.throws(()=>approveArtwork(state,result.bundle_path,review),/changed/);
 } finally {rmSync(state,{recursive:true,force:true});}
});
