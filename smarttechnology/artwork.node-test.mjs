import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtempSync,writeFileSync,readFileSync,rmSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {buildArtwork,approveArtwork,nextArtwork,prepareArtworkBatch,correctArtwork,productHeadline} from './prepare-artwork.mjs';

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
  const services={quote:()=>quote,prepare:(a,b,out)=>{writeFileSync(out,'scene');const cutout=out.replace('.png','-cutout.png');writeFileSync(cutout,'cutout');return {cutout,cutout_width:800,cutout_height:600};},render:(a,b,c,d,out)=>{writeFileSync(out,'poster');return {background_removed:true,cutout_path:b};}};
  const original=JSON.parse(readFileSync(brief));
  writeFileSync(brief,JSON.stringify({...original,specifications:['8 GB','256 GB']}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'bad-schema'),services),/must be objects/);
  writeFileSync(brief,JSON.stringify({...original,background_path:'/other.png'}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'forbidden'),services),/approved Luna/);
  writeFileSync(brief,JSON.stringify({...original,specifications:[{label:'RAM',value:'8 GB 16 GB'},original.specifications[1]]}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'ambiguous'),services),/verified source rows/);
  writeFileSync(brief,JSON.stringify(original));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'tiny-source'),{...services,prepare:(...args)=>({...services.prepare(...args),cutout_width:120,cutout_height:150})}),/source product is too small/i);
  assert.throws(()=>nextArtwork(state,(...args)=>buildArtwork(...args,{...services,prepare:(...args)=>({...services.prepare(...args),cutout_width:120,cutout_height:150})})),/No candidate completed/);
  const lowResolution=join(state,'source-checks/prepared-feed-packages.json');
  assert.equal(JSON.parse(readFileSync(lowResolution)).holds[0].code,'insufficient_source_resolution');
  let repeated=false;assert.throws(()=>nextArtwork(state,()=>{repeated=true;}),/No candidate/);assert.equal(repeated,false);
  rmSync(lowResolution);
  const result=buildArtwork(state,'p',brief,join(state,'artwork'),services);
  const pendingPath=join(state,'source-checks/prepared-feed-packages.json');
  assert.equal(JSON.parse(readFileSync(pendingPath)).pending_reviews[0].bundle_path,result.bundle_path);
  const productFile=join(state,'products.json');const productData=JSON.parse(readFileSync(productFile));productData.products.p.source_observation.specifications.unshift({label:'Processor',value:'8-core 10-core'},{label:'RAM',value:'8 GB'});writeFileSync(productFile,JSON.stringify(productData));
  const automatic=nextArtwork(state,(...args)=>buildArtwork(...args,services));
  const autoPlan=JSON.parse(readFileSync(automatic.paths.plan));assert.equal(autoPlan.subline,'Fixture Store');assert.ok(autoPlan.specifications.every(s=>s.value!=='8-core 10-core'));
  assert.deepEqual(autoPlan.specifications,[{label:'ڕام',source_label:'RAM',value:'8 GB'},{label:'بۆشایی هەڵگرتن',source_label:'Storage',value:'256 GB'}]);
  assert.equal(automatic.packages.length,2);assert.equal(automatic.product_id,'p');
  productData.products.p.source_observation.specifications=[{label:'رام',value:'8 GB'},{label:'ڕۆم',value:'256 GB'}];writeFileSync(productFile,JSON.stringify(productData));
  const sorani=nextArtwork(state,(...args)=>buildArtwork(...args,services));
  assert.deepEqual(JSON.parse(readFileSync(sorani.paths.plan)).specifications,[{label:'ڕام',source_label:'رام',value:'8 GB'},{label:'بۆشایی هەڵگرتن',source_label:'ڕۆم',value:'256 GB'}]);
  productData.products.p.source_observation.specifications=original.specifications;writeFileSync(productFile,JSON.stringify(productData));
  const corrected=correctArtwork(state,result.bundle_path,(...args)=>buildArtwork(...args,services));
  assert.equal(corrected.isolation,'vision_refined');assert.equal(corrected.packages[0].media_review.passed,false);
  assert.throws(()=>correctArtwork(state,corrected.bundle_path),/already attempted/);
  assert.equal(result.packages.length,2);assert.ok(result.packages.every(p=>p.media_review.passed===false));
  assert.throws(()=>approveArtwork(state,result.bundle_path,{}),/visual review/);
  const review={source_matches:true,background_removed:true,edges_clean:true,copy_and_price_correct:true,observations:'Compared source, cutout and final artwork; no white panel or halo.',hashes:result.hashes};
  assert.throws(()=>approveArtwork(state,result.bundle_path,{...review,edges_clean:false}),/visual review/);
  assert.equal(JSON.parse(readFileSync(pendingPath)).pending_reviews.length,0);
  assert.throws(()=>nextArtwork(state,(...args)=>buildArtwork(...args,services)),/No candidate/);
  const savedPath=join(state,'source-checks/prepared-feed-packages.json');const saved=JSON.parse(readFileSync(savedPath));saved.holds.push({product_id:'other',reason:'keep unrelated review hold'});saved.packages.push({...result.packages[0],product_id:'other-ready',media_review:{...result.packages[0].media_review,passed:true}});writeFileSync(savedPath,JSON.stringify(saved));
  saved.pending_reviews=[{product_id:'other-pending',bundle_path:'/private/other-bundle.json'}];
  saved.packages.push({...saved.packages[0],product_id:'other-uncertain'});writeFileSync(savedPath,JSON.stringify(saved));writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[{product_id:'other-uncertain',network:'facebook',status:'uncertain'}]}));
  const accepted=approveArtwork(state,result.bundle_path,review);
  assert.ok(accepted.packages.some(p=>p.product_id==='other-ready'),'approving another product must preserve the existing reviewed queue');
  assert.ok(!accepted.packages.some(p=>p.product_id==='other-uncertain'),'an uncertain intent must never re-enter the ready queue');
  assert.deepEqual(accepted.holds,[{product_id:'other',reason:'keep unrelated review hold'}]);
  assert.deepEqual(accepted.pending_reviews,saved.pending_reviews);
  assert.ok(accepted.packages.every(p=>p.media_review.passed));
   quote.sale_price={mode:'manual_quote',batch_only:true,currency:'IQD',delivery_included:false};
  const batch=buildArtwork(state,'p',brief,join(state,'manual-batch'),services);
  assert.ok(batch.packages.every(p=>p.sale_price.mode==='manual_quote' && p.media_review.passed===false));
  assert.ok(batch.packages.every(p=>!p.caption.includes('undefined') && !/\d[\d,]*\s*(IQD|دینار)/.test(p.caption)));
  writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[{product_id:'p',network:'facebook',status:'published'},{product_id:'p',network:'instagram',status:'uncertain'}]}));
  assert.throws(()=>buildArtwork(state,'p',brief,join(state,'repost'),services),/never prepare a repost/);
  writeFileSync(result.poster,'changed');assert.throws(()=>approveArtwork(state,result.bundle_path,review),/changed/);
} finally {rmSync(state,{recursive:true,force:true});}
});

test('failed media advances across bounded batches without losing the reviewed queue',()=>{
 const state=mkdtempSync(join(tmpdir(),'saman-media-progress-'));
 try {
  const source=join(state,'source.jpg');writeFileSync(source,'original-source');
  writeFileSync(join(state,'workflow.json'),JSON.stringify({daily:{script:'/repo/daily_products.py'},pricing:{automation_rules:[{owner_approved:true,currency:'IQD',min_source_price:100000,markup_percent:20,delivery_included:true}]}}));
  const products=Object.fromEntries([0,1,2,3].map(i=>['p'+i,{id:'p'+i,source_observation:{sku:'SKU'+i,url:'https://www.jibalzone.com/ku/product/p'+i,title:'Product '+i,availability:'in_stock',condition:'new',holds:[],local_image:source,selected_source_price:{amount:'100000',currency:'IQD'},specifications:[{label:'RAM',value:'8 GB'},{label:'Storage',value:'256 GB'}]}}]));
  writeFileSync(join(state,'products.json'),JSON.stringify({products}));writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[]}));
  const queued=join(state,'source-checks');mkdirSync(queued);const saved=join(queued,'prepared-feed-packages.json');
  writeFileSync(saved,JSON.stringify({packages:[{product_id:'ready',network:'facebook'}],holds:[],pending_reviews:[{product_id:'pending',bundle_path:'keep'}]}));
  const attempted=[];
  const build=(_state,id)=>{attempted.push(id);if(id!=='p3')throw new Error('Poster held: Product background removal is required');return {product_id:id};};
  assert.throws(()=>nextArtwork(state,build),/No candidate completed/);
  assert.deepEqual(attempted,['p0','p1','p2']);
  assert.equal(nextArtwork(state,build).product_id,'p3');assert.deepEqual(attempted,['p0','p1','p2','p3']);
  const result=JSON.parse(readFileSync(saved));assert.equal(result.holds.length,3);assert.deepEqual(result.packages,[{product_id:'ready',network:'facebook'}]);assert.equal(result.pending_reviews[0].product_id,'pending');
  assert.equal(JSON.parse(readFileSync(join(state,'daily-ledger.json'))).intents.length,0);
  writeFileSync(source,'new-source-photo');attempted.length=0;
  assert.throws(()=>nextArtwork(state,build),/No candidate completed/);assert.equal(attempted[0],'p0');
  const workflow=JSON.parse(readFileSync(join(state,'workflow.json')));
  workflow.suppliers={ecity:{enabled:true,asset_reuse_permission:{status:'owner_confirmed'}}};
  workflow.pricing.automation_rules.push({...workflow.pricing.automation_rules[0],supplier_id:'ecity',delivery_included:false});
  workflow.supplier_daily_targets={ecity:10,jibalzone:10};
  for(const id of ['p0','p1','p2']){products[id].source_observation.supplier_id='ecity';products[id].source_observation.url='https://ecity-iq.com/p/'+id;}
  writeFileSync(join(state,'workflow.json'),JSON.stringify(workflow));writeFileSync(join(state,'products.json'),JSON.stringify({products}));
  writeFileSync(saved,JSON.stringify({packages:[],holds:[]}));attempted.length=0;
  assert.equal(nextArtwork(state,build).product_id,'p3');assert.deepEqual(attempted,['p0','p3'],'a failed supplier must not starve a healthy supplier in a bounded attempt batch');
 } finally {rmSync(state,{recursive:true,force:true});}
});

test('long electronics headlines end at a complete product type',()=>{
 assert.equal(productHeadline('12V ESP8266 ESP-01 2 Channel WiFi Relay Module For IOT Smart Home Phone APP Controller'),'12V ESP8266 ESP-01 2 Channel WiFi Relay Module');
 assert.equal(productHeadline('ESP32-S3 WROOM1 Development Board 16MB Flash, 2MB PSRAM – AI Enhanced'),'ESP32-S3 WROOM1 Development Board');
 assert.equal(productHeadline('Raspberry Pi Zero'),'Raspberry Pi Zero');
 const fallback=productHeadline('A '.repeat(40));assert.ok(fallback.endsWith('…'));assert.ok(fallback.length<=60);
});

test('a small artwork batch prepares distinct products and resumes pending review without rebuilding',()=>{
 const state=mkdtempSync(join(tmpdir(),'saman-artwork-batch-'));
 try {
  writeFileSync(join(state,'workflow.json'),JSON.stringify({daily:{script:'/repo/daily_products.py'},pricing:{automation_rules:[{owner_approved:true,currency:'IQD',min_source_price:100000,markup_percent:20,delivery_included:true}]}}));
  const products=Object.fromEntries([0,1,2].map(i=>['p'+i,{id:'p'+i,source_observation:{title:'Product '+i,sku:'SKU'+i,availability:'in_stock',condition:'new',holds:[],selected_source_price:{amount:'200000',currency:'IQD'},specifications:[{label:'RAM',value:'8 GB'},{label:'Storage',value:'256 GB'}]}}]));
  writeFileSync(join(state,'products.json'),JSON.stringify({products}));writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[]}));
  const attempted=[];
  const build=(_state,id,_brief,output)=>{
   attempted.push(id);mkdirSync(output);const path=join(output,'bundle.json');writeFileSync(path,JSON.stringify({product_id:id,bundle_path:path}));
   const file=join(state,'source-checks/prepared-feed-packages.json'),saved=attempted.length===1?{}:JSON.parse(readFileSync(file));
   writeFileSync(file,JSON.stringify({...saved,pending_reviews:[...(saved.pending_reviews??[]),{product_id:id,bundle_path:path}]}));
   return {product_id:id,bundle_path:path};
  };
  const first=prepareArtworkBatch(state,2,build);assert.deepEqual(first.bundles.map(b=>b.product_id),['p0','p1']);assert.deepEqual(attempted,['p0','p1']);
  assert.deepEqual(prepareArtworkBatch(state,2,build).bundles,first.bundles);assert.deepEqual(attempted,['p0','p1']);
  writeFileSync(join(state,'daily-ledger.json'),JSON.stringify({intents:[{id:'uncertain',product_id:'p0',network:'facebook',status:'uncertain'}]}));
  const resumed=prepareArtworkBatch(state,2,build);assert.deepEqual(resumed.bundles.map(b=>b.product_id),['p1','p2']);assert.deepEqual(attempted,['p0','p1','p2']);
  assert.throws(()=>prepareArtworkBatch(state,0),/one or two/);
 } finally {rmSync(state,{recursive:true,force:true});}
});
