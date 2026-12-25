import assert from 'node:assert/strict';
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';
import {nativeDailyPrompt} from './specialists.mjs';

export async function refreshSupplierInstructions(url, folder) {
  const api=async(path,body,method=body?'POST':'GET')=>{
    const response=await fetch(`${url}/api/${path}`,{method,headers:{'content-type':'application/json'},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(15000)});
    const result=await response.json();if(!response.ok)throw new Error(JSON.stringify(result));return result;
  };
  const workflow=JSON.parse(readFileSync(join(folder,'workflow.json'),'utf8'));
  const before=(await api('bots?messages=0')).bots;
  const ids=[workflow.specialists.manager,workflow.specialists.workers.publisher,workflow.specialists.workers.customer_care];
  if(ids.some(id=>{const b=before.find(b=>b.id===id);return !b || b.busy || b.tasks?.some(t=>t.busy);}))throw new Error('Wait for the existing SmartTechnology workers to become idle.');
  const routines=(await api('routines')).routines;
  const routine=routines.find(r=>r.botId===workflow.specialists.manager && r.name==='Saman — daily SmartTechnology products');
  if(!routine)throw new Error('Existing daily product routine is required.');
  const backups=[];
  mkdirSync(join(folder,'source-checks'),{recursive:true,mode:0o700});
  const backupPath=join(folder,'source-checks',`ecity-instruction-before-${Date.now()}.json`);
  const files=[['manager','team-lead'],['manager','product-merchandising'],['publisher','product-publisher'],['customer_care','customer-care']];
  for(const [role,file] of files) {
    const id=role==='manager'?workflow.specialists.manager:workflow.specialists.workers[role];
    const text=readFileSync(new URL(`./${file}/SKILL.md`,import.meta.url),'utf8');
    const name=text.match(/^name:\s*(.+)$/m)[1].trim();
    const old=(await api(`bots/${id}/skills`)).skills.find(s=>s.name===name);
    if(!old)continue;
    const prior=await api(`bots/${id}/skills/${name}`);
    backups.push({id,name,old,text:prior.text});
    writeFileSync(backupPath,JSON.stringify({skills:backups,routine},null,2),{mode:0o600});
    if(prior.text===text)continue;
    await api(`bots/${id}/skills/${name}`,undefined,'DELETE');
    try {
      await api(`bots/${id}/skill-template`,{name,description:old.description??'SmartTechnology supplier workflow',warnings:[],source:`smarttechnology/${file}/SKILL.md`,text,enabled:old.enabled});
      assert.equal((await api(`bots/${id}/skills/${name}`)).text,text);
    } catch(error) {
      await api(`bots/${id}/skill-template`,{name,description:old.description??'SmartTechnology supplier workflow',warnings:[],source:old.source??'restore',text:prior.text,enabled:old.enabled});
      throw error;
    }
  }
  await api(`routines/${routine.id}`,{prompt:nativeDailyPrompt(folder,workflow.specialists.workers)},'PATCH');
  const after=(await api('bots?messages=0')).bots;
  const fields=['modelSelection','browser','browserProfile','toolScope','mcpServers','soul','approvalMode'];
  for(const old of before)for(const field of fields)assert.deepEqual(after.find(b=>b.id===old.id)?.[field],old[field]);
  const updated=(await api('routines')).routines;
  for(const old of routines) {
    const current=updated.find(r=>r.id===old.id);
    for(const field of ['schedule','enabled','runOnStartup','overlap','modelSelection'])assert.deepEqual(current[field],old[field]);
  }
  return {refreshed_skills:backups.map(b=>b.name),routine_id:routine.id,schedules_and_profiles_preserved:true,publishes:false};
}

if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const [url,folder]=process.argv.slice(2);
  if(!url || !folder)throw new Error('Usage: node install-ecity.mjs EXISTING_SERVER_URL PRIVATE_STATE');
  const bots=await fetch(`${url}/api/bots?messages=0`).then(r=>r.json());
  const ids=JSON.parse(readFileSync(join(folder,'workflow.json'),'utf8')).specialists;
  if([ids.manager,...Object.values(ids.workers)].some(id=>{const b=bots.bots.find(b=>b.id===id);return !b||b.busy||b.tasks?.some(t=>t.busy);}))throw new Error('Wait for SmartTechnology workers to become idle.');
  const configured=spawnSync('python3',[fileURLToPath(new URL('./configure-ecity.py',import.meta.url)),'--state',folder],{encoding:'utf8',timeout:30000});
  if(configured.status!==0)throw new Error(configured.stderr);
  console.log(JSON.stringify({configuration:JSON.parse(configured.stdout),instructions:await refreshSupplierInstructions(url,folder)}));
}
