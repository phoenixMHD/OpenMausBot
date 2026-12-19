import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {buildArtwork,approveArtwork,nextArtwork,correctArtwork} from './prepare-artwork.mjs';

test('artwork preparation completes both unapproved drafts; review is explicit and hash bound',()=>{
 const state=mkdtempSync(join(tmpdir(),'saman-artwork-'));
 try {
  const source=join(state,'source.png');writeFileSync(source,'source');
  const logo=join(state,'logo.png');writeFileSync(logo,'logo');const background=join(state,'background.png');writeFileSync(background,'background');
  writeFileSync(join(state,'workflow.json'),JSON.stringify({approved_logo:logo,metricool_brand:{identity:'Fixture Store'},daily:{script:'/repo/daily_products.py',approved_backgrounds:[background]},pricing:{automation_rules:[{owner_approved:true,currency:'IQD',min_source_price:100000,markup_percent:20,delivery_included:true}]}}));
  writeFileSync(join(state,'products.json'),JSON.stringify({products:{p:{id:'p',source_observation:{title:'Product',availability:'in_stock',condition:'new',holds:[],selected_source_price:{amount:'200000',currency:'IQD'},local_image:source,sku:'PRIVATE-SKU',specifications:[{label:'RAM',value:'8 GB'},{label:'Storage',value:'256 GB'}]}}}}));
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
  const productFile=join(state,'products.json');const productData=JSON.parse(readFileSync(productFile));productData.products.p.source_observation.specifications.unshift({label:'Processor',value:'8-core 10-core'});writeFileSync(productFile,JSON.stringify(productData));
  const automatic=nextArtwork(state,(...args)=>buildArtwork(...args,services));
  const autoPlan=JSON.parse(readFileSync(automatic.paths.plan));assert.equal(autoPlan.subline,'Fixture Store');assert.ok(autoPlan.specifications.every(s=>s.value!=='8-core 10-core'));
  assert.equal(automatic.packages.length,2);assert.equal(automatic.product_id,'p');
  const corrected=correctArtwork(state,result.bundle_path,(...args)=>buildArtwork(...args,services));
  assert.equal(corrected.isolation,'vision_refined');assert.equal(corrected.packages[0].media_review.passed,false);
  assert.throws(()=>correctArtwork(state,corrected.bundle_path),/already attempted/);
  assert.equal(result.packages.length,2);assert.ok(result.packages.every(p=>p.media_review.passed===false));
  assert.throws(()=>approveArtwork(state,result.bundle_path,{}),/visual review/);
  const review={source_matches:true,background_removed:true,edges_clean:true,copy_and_price_correct:true,observations:'Compared source, cutout and final artwork; no white panel or halo.',hashes:result.hashes};
  assert.throws(()=>approveArtwork(state,result.bundle_path,{...review,edges_clean:false}),/visual review/);
  assert.throws(()=>nextArtwork(state,(...args)=>buildArtwork(...args,services)),/No candidate/);
  const savedPath=join(state,'source-checks/prepared-feed-packages.json');const saved=JSON.parse(readFileSync(savedPath));saved.holds.push({product_id:'other',reason:'keep unrelated review hold'});writeFileSync(savedPath,JSON.stringify(saved));
  const accepted=approveArtwork(state,result.bundle_path,review);
  assert.deepEqual(accepted.holds,[{product_id:'other',reason:'keep unrelated review hold'}]);
  assert.ok(accepted.packages.every(p=>p.media_review.passed));
  writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[{product_id:'p',network:'facebook',status:'published'},{product_id:'p',network:'instagram',status:'uncertain'}]}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'repost'),services),/never prepare a repost/);
  writeFileSync(result.poster,'changed');assert.throws(()=>approveArtwork(state,result.bundle_path,review),/changed/);
 } finally {rmSync(state,{recursive:true,force:true});}
});
