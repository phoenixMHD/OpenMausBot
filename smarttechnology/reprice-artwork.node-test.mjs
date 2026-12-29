import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createHash} from 'node:crypto';
import {repriceArtwork} from './reprice-artwork.mjs';

test('in-place artwork preparation preserves the publication ledger and original reviewed source',()=>{
 const state=mkdtempSync(join(tmpdir(),'saman-reprice-'));
 try{
  const old=join(state,'old');mkdirSync(old);
  const paths=Object.fromEntries(['source','cutout','background','logo','poster'].map(k=>{const p=join(old,k+'.png');writeFileSync(p,k);return [k,p];}));
  paths.plan=join(old,'plan.json');writeFileSync(paths.plan,JSON.stringify({headline:'Part',price:{amount:'7200'}}));
  const hashes=Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,createHash('sha256').update(readFileSync(p)).digest('hex')]));
  writeFileSync(join(old,'bundle.json'),JSON.stringify({paths,hashes}));
  const ledger={intents:[{id:'original',product_id:'p',review_evidence:join(old,'visual-review.json'),native_url:'https://www.instagram.com/p/original/'}]};
  writeFileSync(join(state,'daily-ledger.json'),JSON.stringify(ledger));
  writeFileSync(join(state,'products.json'),JSON.stringify({products:{p:{source_observation:{local_image:paths.source}}}}));
  const services={plan:()=>({jobs:[{intent_id:'original',mode:'manual_quote',batch_only:true}]}),render:(a,b,c,p,out)=>{writeFileSync(out,'new poster');return {background_removed:true,price:JSON.parse(readFileSync(p)).price};}};
  const result=repriceArtwork(state,'original',join(state,'new'),services);
  assert.equal(result.creates_posts,false);assert.equal(result.requires_visual_review,true);assert.equal(result.media_review.passed,false);
  assert.equal(result.media_review.render_receipt.price.mode,'manual_quote');assert.equal(result.media_review.render_receipt.price.amount,undefined);
  assert.deepEqual(JSON.parse(readFileSync(join(state,'daily-ledger.json'))),ledger);
  assert.equal(existsSync(join(state,'source-checks/prepared-feed-packages.json')),false);
  writeFileSync(paths.source,'changed');assert.throws(()=>repriceArtwork(state,'original',join(state,'wrong-source'),services),/changed/);
 }finally{rmSync(state,{recursive:true,force:true});}
});
