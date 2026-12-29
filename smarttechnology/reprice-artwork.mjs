import {readFileSync,writeFileSync,mkdirSync,realpathSync} from 'node:fs';
import {join,resolve,dirname,relative,isAbsolute} from 'node:path';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {renderPoster} from './render-poster.mjs';

const read=path=>JSON.parse(readFileSync(path,'utf8'));
const hash=path=>createHash('sha256').update(readFileSync(path)).digest('hex');
function privateFile(state,path){
 const actual=realpathSync(path),child=relative(state,actual);
 if(child.startsWith('..')||isAbsolute(child))throw new Error('Use private working-folder files.');
 return actual;
}
function planRevision(state){
 const result=spawnSync('python3',[fileURLToPath(new URL('./price_revisions.py',import.meta.url)),'plan','--state',state],{encoding:'utf8',timeout:30000,maxBuffer:2*1024*1024});
 if(result.status!==0)throw new Error(result.stderr.slice(-1000));
 return JSON.parse(result.stdout);
}

export function repriceArtwork(state,intentId,output,services={plan:planRevision,render:renderPoster}){
 state=realpathSync(state);output=join(privateFile(state,dirname(resolve(output))),resolve(output).split('/').at(-1));
 const job=services.plan(state).jobs.find(r=>r.intent_id===intentId);
 if(!job)throw new Error('Choose an eligible existing publication correction.');
 const intent=read(join(state,'daily-ledger.json')).intents.find(r=>r.id===intentId);
 const prior=privateFile(state,join(dirname(intent.review_evidence),'bundle.json'));
 const bundle=read(prior);
 for(const [key,path] of Object.entries(bundle.paths))if(hash(privateFile(state,path))!==bundle.hashes[key])throw new Error('Original reviewed source/artwork changed.');
 const observation=read(join(state,'products.json')).products[intent.product_id].source_observation;
 if(hash(privateFile(state,observation.local_image))!==bundle.hashes.source)throw new Error('Source changed; a full new identity/media review is required.');
 const price=job.mode==='priced'?job.sale_price:{mode:'manual_quote',batch_only:job.batch_only,currency:'IQD',delivery_included:false};
 const plan={...read(bundle.paths.plan),price};
 mkdirSync(output,{mode:0o700});
 const planPath=join(output,'plan.json');writeFileSync(planPath,JSON.stringify(plan,null,2),{mode:0o600});
 const poster=join(output,'poster.png'),receipt=services.render(bundle.paths.background,bundle.paths.cutout,bundle.paths.logo,planPath,poster);
 const result={intent_id:intentId,product_id:intent.product_id,mode:job.mode,native_url:job.native_url,
  paths:{source:bundle.paths.source,old_poster:bundle.paths.poster,poster,cutout:bundle.paths.cutout},
  media_path:poster,media_review:{passed:false,sha256:hash(poster),render_receipt:receipt},
  requires_visual_review:true,creates_posts:false};
 writeFileSync(join(output,'revision-artwork.json'),JSON.stringify(result,null,2),{mode:0o600});
 return result;
}

if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
 const [state,id,output]=process.argv.slice(2);
 if(!state||!id||!output)throw new Error('Usage: node reprice-artwork.mjs STATE EXISTING_INTENT_ID NEW_PRIVATE_DIRECTORY');
 console.log(JSON.stringify(repriceArtwork(state,id,output)));
}
