import {spawnSync} from 'node:child_process';
import {createHash,randomUUID} from 'node:crypto';
import {existsSync,mkdirSync,readFileSync,writeFileSync,realpathSync,renameSync} from 'node:fs';
import {join,resolve,relative,isAbsolute,dirname,basename} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {prepareProductImage} from './prepare-image.mjs';
import {renderPoster,validatePoster} from './render-poster.mjs';

const read=path=>JSON.parse(readFileSync(path,'utf8'));
const hash=path=>createHash('sha256').update(readFileSync(path)).digest('hex');
const save=(path,value)=>{writeFileSync(path+'.tmp',JSON.stringify(value,null,2)+'\n',{mode:0o600});renameSync(path+'.tmp',path);};
function privateFile(state,path) {
 const child=relative(realpathSync(state),realpathSync(path));
 if(child.startsWith('..') || isAbsolute(child))throw new Error('Use private working-folder files.');
 return realpathSync(path);
}
function freshQuote(state,id) {
 const result=spawnSync('python3',[fileURLToPath(new URL('./daily_products.py',import.meta.url)),'quote','--state',state,'--product',id],{encoding:'utf8',timeout:180000,maxBuffer:1024*1024});
 if(result.status!==0 || result.error)throw new Error(`Fresh quote failed: ${result.error?.message ?? result.stderr.slice(-900)}`);
 return JSON.parse(result.stdout);
}

export function buildArtwork(state,id,briefPath,output,services={quote:freshQuote,prepare:prepareProductImage,render:renderPoster}) {
 state=realpathSync(state);output=resolve(output);
 const parent=realpathSync(dirname(output));output=join(parent,basename(output));
 if(!relative(state,output) || relative(state,output).startsWith('..') || existsSync(output))throw new Error('Use a new private artwork directory.');
 privateFile(state,dirname(output));
 const workflow=read(join(state,'workflow.json')),brief=read(privateFile(state,briefPath));
 if(!Array.isArray(brief.specifications) || brief.specifications.some(s=>!s || typeof s!=='object' || typeof s.label!=='string' || typeof s.value!=='string'))throw new Error('brief.specifications must be objects: [{label:"EXACT_SOURCE_LABEL",value:"EXACT_SOURCE_VALUE"}]. For translated labels, also set source_label to the exact source label.');
 const ledger=read(join(state,'daily-ledger.json'));
 const networks=['facebook','instagram'].filter(n=>!ledger.intents.some(r=>r.product_id===id && r.network===n && (r.format??'feed')==='feed' && r.status!=='held'));
 if(!networks.length)throw new Error('Product already has publication intents; never prepare a repost.');
 const quote=services.quote(state,id),observation=read(join(state,'products.json')).products[id].source_observation;
 const supplier=workflow.suppliers?.[observation.supplier_id ?? 'jibalzone'];
 const backgroundPath=brief.background_path ?? supplier?.artwork?.background_path ?? workflow.daily.approved_backgrounds.at(-1);
 if(!workflow.daily.approved_backgrounds.includes(backgroundPath))throw new Error('Use an approved Luna background.');
 const background=privateFile(state,backgroundPath),logo=privateFile(state,workflow.approved_logo);
 const source=privateFile(state,observation.local_image);
 const plan=validatePoster({headline:brief.headline,subline:brief.subline,specifications:brief.specifications,cta:'پەیوەندیمان پێوە بکەن.',presentation:supplier?.artwork?.presentation ?? 'catalogue',format:'feed',price:quote.sale_price});
 for(const spec of plan.specifications)if(/[,\n/]/.test(spec.value) || (spec.value.match(/\b\d+(?:\.\d+)?\s*(?:GB|TB|MB|[-‑ ]?cores?)\b/gi)??[]).length>1 || !observation.specifications.some(s=>s.label===(spec.source_label??spec.label) && s.value===spec.value))throw new Error('Specifications must exactly match verified source rows; do not select from variant lists.');
 const copy=[plan.headline,plan.subline,...networks.map(n=>brief.captions?.[n])];
 if(copy.some(x=>typeof x!=='string' || !x.trim() || x.length>2200 || /(?:IQD|USD|دینار|دۆلار|\$)/i.test(x) || observation.sku && x.toLowerCase().includes(observation.sku.toLowerCase())))throw new Error('Supply captions without private SKU codes or prices; the helper adds the fresh approved price.');
 mkdirSync(output,{mode:0o700});
 const planPath=join(output,'plan.json');save(planPath,plan);save(join(output,'quote.json'),quote);
 const isolationMode=brief.isolation ?? supplier?.artwork?.isolation ?? 'auto';
 const isolation=services.prepare(source,logo,join(output,'scene.png'),background,isolationMode);save(join(output,'isolation.json'),isolation);
 if(!Number.isFinite(isolation.cutout_width) || !Number.isFinite(isolation.cutout_height) || isolation.cutout_width<=0 || isolation.cutout_height<=0)throw new Error('Product isolation must report its actual cutout dimensions.');
 const enlargement=Math.min(940/isolation.cutout_width,460/isolation.cutout_height);
 if(enlargement>1.5) {
  const error=new Error(`Source product is too small for the poster (${isolation.cutout_width}x${isolation.cutout_height}; ${enlargement.toFixed(2)}x enlargement). Use a sharper supplier photo.`);
  error.code='insufficient_source_resolution';error.evidence_path=join(output,'isolation.json');throw error;
 }
 const poster=join(output,'poster.png'),render=services.render(background,isolation.cutout,logo,planPath,poster);save(join(output,'render.json'),render);
 const paths={source,cutout:isolation.cutout,poster,plan:planPath,background,logo};
 const hashes=Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,hash(p)]));
 const bundlePath=join(output,'bundle.json');
 const priceLine=quote.sale_price.mode==='manual_quote' ? 'تەنها بە کۆمەڵ دەفرۆشرێت؛ نرخ و بڕ بە گفتوگۆ دیاری دەکرێن. نرخی گەیاندن بە جیا دیاری دەکرێت.' : `${quote.sale_price.amount.replace(/\B(?=(\d{3})+(?!\d))/g, ',')} دینار — ${quote.sale_price.delivery_included ? 'گەیاندن لەخۆدەگرێت.' : 'نرخی گەیاندن بە جیا دیاری دەکرێت.'}`;
 const packages=networks.map(network=>({product_id:id,network,format:'feed',caption:`${brief.captions[network]}\n${priceLine}`,media_path:poster,media_review:{passed:false,sha256:hashes.poster,render_receipt:render},source_fingerprint:quote.source_fingerprint,sale_price:quote.sale_price,review_evidence:null,media_url:null,scheduled_at:null}));
 const bundle={brief_path:privateFile(state,briefPath),isolation:isolationMode,observed_at:new Date().toISOString(),product_id:id,paths,hashes,packages,poster,bundle_path:bundlePath,requires_visual_review:true};
 save(bundlePath,bundle);
 const preparedPath=join(state,'source-checks/prepared-feed-packages.json');mkdirSync(dirname(preparedPath),{recursive:true,mode:0o700});
 const prior=existsSync(preparedPath)?read(preparedPath):{packages:[],holds:[]};
 save(preparedPath,{...prior,pending_reviews:[...(prior.pending_reviews??[]).filter(p=>p.product_id!==id),{product_id:id,bundle_path:bundlePath}]});
 return bundle;
}

export function correctArtwork(state,bundlePath,build=buildArtwork) {
 state=realpathSync(state);bundlePath=privateFile(state,bundlePath);const bundle=read(bundlePath);
 if(['vision_refined','vision_center_refined'].includes(bundle.isolation))throw new Error('One mask correction was already attempted; keep the item held.');
 const original=bundle.brief_path ?? join(dirname(dirname(bundlePath)),basename(dirname(bundlePath))+'-brief.json');
 const brief=read(privateFile(state,original));
 const key=randomUUID(),parent=dirname(dirname(bundlePath)),briefPath=join(parent,key+'-brief.json');
 save(briefPath,{...brief,isolation:bundle.isolation==='vision_center' ? 'vision_center_refined' : 'vision_refined'});
 return build(state,bundle.product_id,briefPath,join(parent,key));
}

export function productHeadline(title) {
 if(title.length<=60)return title;
 for(const match of title.matchAll(/\b(?:development board|relay module|cnc machine|controller board|board|module|controller|machine|switch|sensor|camera|kit)\b/gi)) {
  const end=match.index+match[0].length;
  if(end>=12 && end<=60)return title.slice(0,end);
 }
 return title.slice(0,58).replace(/\s+\S*$/,'').trim()+'…';
}

function preparationContext(state) {
 const context=spawnSync('python3',[fileURLToPath(new URL('./employee_context.py',import.meta.url)),'--state',state,'--role','manager','--all-candidates'],{encoding:'utf8',timeout:15000,maxBuffer:1024*1024});
 if(context.status!==0)throw new Error(`Could not load qualified preparation candidates: ${context.error?.message ?? context.stderr.slice(-600)}`);
 return JSON.parse(context.stdout);
}

export function prepareArtworkBatch(state,count=2,build=buildArtwork) {
 if(!Number.isInteger(count) || count<1 || count>2)throw new Error('Prepare one or two products per local batch.');
 state=realpathSync(state);
 const context=preparationContext(state);
 if(context.prepared_packages.length)return {bundles:[],ready_packages:context.prepared_packages,errors:[]};
 const bundles=context.pending_artwork.slice(0,count).map(row=>read(privateFile(state,row.bundle_path)));
 const excluded=new Set(context.pending_artwork.map(row=>row.product_id)),errors=[];
 for(let attempt=0;bundles.length<count && attempt<count;attempt++) {
  try {
   const bundle=nextArtwork(state,build,excluded);bundles.push(bundle);excluded.add(bundle.product_id);
  } catch(error) {errors.push(error.message);}
 }
 return {bundles,ready_packages:[],errors};
}

export function nextArtwork(state, build=buildArtwork, excluded=new Set()) {
 state=realpathSync(state);
 const groups=new Map();
 for(const row of preparationContext(state).preparation_candidates.filter(row=>!excluded.has(row.id))) {
  if(!groups.has(row.supplier_id))groups.set(row.supplier_id,[]);
  groups.get(row.supplier_id).push(row);
 }
 const candidates=[];
 for(let i=0;i<Math.max(0,...[...groups.values()].map(rows=>rows.length));i++)
  for(const rows of groups.values())if(rows[i])candidates.push(rows[i]);
 const workflow=read(join(state,'workflow.json')),products=read(join(state,'products.json')).products;
 const errors=[];
 const prepared=join(state,'source-checks/prepared-feed-packages.json');
 for(const candidate of candidates) {
  const source=products[candidate.id].source_observation;
  const specs=[];
  for(const row of source.specifications??[]) {
   const label={ram:'ڕام','رام':'ڕام',rom:'بۆشایی هەڵگرتن',storage:'بۆشایی هەڵگرتن','ڕۆم':'بۆشایی هەڵگرتن'}[row.label.toLowerCase()] ?? row.label;
   if(/^(?:core[-‑ ]?\d+|\d+[-‑ ]?core)$/i.test(row.value) || specs.some(s=>s.label===label) || /[,\n/+]/.test(row.value) || row.label.length>30 || row.value.length>30 || !/\d/.test(row.value) || (row.value.match(/\b\d+(?:\.\d+)?\s*(?:GB|TB|MB|[-‑ ]?cores?)\b/gi)??[]).length>1)continue;
   specs.push(label===row.label ? row : {...row,label,source_label:row.label});if(specs.length===2)break;
  }
  const electronics=workflow.suppliers?.[source.supplier_id]?.artwork?.presentation==='electronics';
  const fullTitle=(source.public_title ?? source.title).replaceAll(source.sku || '\0','').replace(/#[A-Z]+\d*\b/g,'').trim();
  const headline=electronics ? productHeadline(fullTitle) : fullTitle;
  if((!electronics && specs.length!==2) || !headline || headline.length>60)continue;
  const parent=join(state,'source-checks/product-artwork',candidate.id);mkdirSync(parent,{recursive:true,mode:0o700});
  const key=randomUUID(),briefPath=join(parent,key+'-brief.json');
  save(briefPath,{headline,subline:electronics ? 'SmartTechnology · Electronics' : workflow.metricool_brand?.identity || workflow.metricool_brand?.name || headline,specifications:specs,captions:{facebook:fullTitle+'\nپەیوەندیمان پێوە بکەن.',instagram:fullTitle+'\nپەیوەندیمان پێوە بکەن.'}});
  try{return build(state,candidate.id,briefPath,join(parent,key));}
  catch(error){
   errors.push({product_id:candidate.id,error:error.message});
   if(error.code==='insufficient_source_resolution' || /^(?:Product isolation held:|Poster held:)/.test(error.message)) {
    const prior=existsSync(prepared)?read(prepared):{packages:[],holds:[]};
    const current=read(join(state,'products.json')).products[candidate.id].source_observation;
    const image=current.local_image && existsSync(current.local_image) ? privateFile(state,current.local_image) : null;
    const evidence=join(parent,key+'-failure.json');
    const failure={product_id:candidate.id,code:error.code ?? 'artwork_preparation_failed',preparation_revision:hash(fileURLToPath(new URL('./prepare-product.swift',import.meta.url))),reason:error.message,evidence_path:error.evidence_path ?? evidence,brief_path:briefPath,source_image_sha256:image ? hash(image) : null};
    save(evidence,{...failure,observed_at:new Date().toISOString()});
    save(prepared,{...prior,observed_at:new Date().toISOString(),holds:[...(prior.holds??[]).filter(h=>h.product_id!==candidate.id),failure]});
   }
   if(errors.length===3)break;
  }
 }
 save(join(state,'source-checks/artwork-attempts.json'),{observed_at:new Date().toISOString(),errors,packages:[],passed:false});
 throw new Error('No candidate completed preparation: '+JSON.stringify(errors));
}

export function approveArtwork(state,bundlePath,review) {
 state=realpathSync(state);bundlePath=privateFile(state,bundlePath);const bundle=read(bundlePath);
 if(!['source_matches','background_removed','edges_clean','copy_and_price_correct'].every(k=>typeof review[k]==='boolean') || typeof review.observations!=='string' || review.observations.trim().length<20 || JSON.stringify(review.hashes)!==JSON.stringify(bundle.hashes))throw new Error('Actual source/cutout/poster visual review with matching hashes is required.');
 for(const [key,path] of Object.entries(bundle.paths))if(hash(privateFile(state,path))!==bundle.hashes[key])throw new Error('Reviewed artwork or source changed.');
 const evidence=join(dirname(bundlePath),'visual-review.json');save(evidence,{...review,observed_at:new Date().toISOString(),product_id:bundle.product_id,paths:bundle.paths});
 const preparedPath=join(state,'source-checks/prepared-feed-packages.json');
 const prior=existsSync(preparedPath)?read(preparedPath):{packages:[],holds:[]};
 const pending_reviews=(prior.pending_reviews??[]).filter(p=>p.product_id!==bundle.product_id);
 if(!['source_matches','background_removed','edges_clean','copy_and_price_correct'].every(k=>review[k]===true)) {
  const hold={product_id:bundle.product_id,reason:review.observations,visual_review:evidence,hashes:bundle.hashes};
  save(preparedPath,{...prior,pending_reviews,observed_at:new Date().toISOString(),packages:(prior.packages??[]).filter(p=>p.product_id!==bundle.product_id),holds:[...(prior.holds??[]).filter(h=>h.product_id!==bundle.product_id),hold]});
  throw new Error('Failed visual review saved as an item hold; select the next candidate.');
 }
 const packages=bundle.packages.map(p=>({...p,review_evidence:evidence,media_review:{...p.media_review,passed:true}}));
 const ledger=read(join(state,'daily-ledger.json'));
 const waiting=(prior.packages??[]).filter(p=>p.product_id!==bundle.product_id && !ledger.intents.some(r=>r.product_id===p.product_id && r.network===p.network && (r.format??'feed')==='feed' && r.status!=='held'));
 const holds=(prior.holds??[]).filter(h=>h.product_id!==bundle.product_id);
 const result={...prior,pending_reviews,observed_at:new Date().toISOString(),packages:[...waiting,...packages],holds};
 save(join(dirname(bundlePath),'accepted-packages.json'),result);
 mkdirSync(join(state,'source-checks'),{recursive:true,mode:0o700});save(join(state,'source-checks/prepared-feed-packages.json'),result);return result;
}

if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
 const [mode,state,...args]=process.argv.slice(2);
 if(mode==='--help'){console.log('correct STATE BUNDLE.json | next STATE | batch STATE [1|2] | build STATE PRODUCT_ID BRIEF.json NEW_DIRECTORY | approve STATE BUNDLE.json VISUAL_REVIEW.json\nBrief schema: '+JSON.stringify({headline:'SHORT_PRODUCT_NAME',subline:'SHORT_DESCRIPTION',specifications:[{label:'EXACT_SOURCE_LABEL',value:'EXACT_SOURCE_VALUE'},{label:'DISPLAY_LABEL',source_label:'EXACT_SOURCE_LABEL',value:'EXACT_SOURCE_VALUE'}],captions:{facebook:'PRICE_FREE_CAPTION',instagram:'PRICE_FREE_CAPTION'}}));process.exit(0);}
 if(mode==='correct' && args.length===1)console.log(JSON.stringify(correctArtwork(state,args[0])));
 else if(mode==='next' && args.length===0)console.log(JSON.stringify(nextArtwork(state)));
 else if(mode==='batch' && args.length<=1)console.log(JSON.stringify(prepareArtworkBatch(state,args.length?Number(args[0]):2)));
 else if(mode==='build' && args.length===3)console.log(JSON.stringify(buildArtwork(state,...args)));
 else if(mode==='approve' && args.length===2)console.log(JSON.stringify(approveArtwork(state,args[0],read(privateFile(state,args[1])))));
 else throw new Error('Usage: prepare-artwork.mjs build STATE PRODUCT_ID BRIEF.json NEW_DIRECTORY | approve STATE BUNDLE.json VISUAL_REVIEW.json');
}
