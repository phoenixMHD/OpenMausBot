import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { launchVerificationServer, runControlOmb } from '../scripts/control-omb.ts';
import { configureSpecialists, specialistDailyPrompt } from './specialists.mjs';
import { browserSessionId } from '../server/browser-engine.ts';

test('specialist setup preserves the saved session, business rules, other staff and rerun identity', { timeout: 90000 }, async () => {
  const fixture = await launchVerificationServer(process.env);
  const folder = mkdtempSync(join(tmpdir(), 'smarttechnology-specialists-'));
  const api = async (path, body, method = body ? 'POST' : 'GET') => {
    const r = await fetch(fixture.info.url+'/api/'+path, {method, headers:{'content-type':'application/json'}, ...(body ? {body:JSON.stringify(body)} : {})});
    const x = await r.json(); assert.ok(r.ok, JSON.stringify(x)); return x;
  };
  try {
    const {bot:saman} = await runControlOmb(['new-bot','--name','Saman','--url',fixture.info.url]);
    await api('bots/'+saman.id,{section:'SmartTechnology',cwd:folder,browser:true},'PATCH');
    const {bot:other} = await runControlOmb(['new-bot','--name','Protected employee','--url',fixture.info.url]);
    const before = (await api('bots?messages=0')).bots.find(x=>x.id===other.id);
    await api('mcp/servers',{name:'metricool',url:'https://ai.metricool.com/mcp'});
    await api('mcp/servers/metricool',{enabled:true},'PATCH');
    const settings = {pricing:{approved:'owner rule'},daily:{enabled:true},inbox:{enabled:true,mode:'reply_verified'},repurpose:{enabled:true}};
    writeFileSync(join(folder,'workflow.json'),JSON.stringify(settings));
    writeFileSync(join(folder,'daily-ledger.json'),'["unchanged history"]');
    const one=await configureSpecialists(fixture.info.url,folder);
    const two=await configureSpecialists(fixture.info.url,folder);
    assert.deepEqual(one.workers,two.workers);
    assert.equal(one.browser_session,browserSessionId(saman.id,''));
    const bots=(await api('bots?messages=0')).bots;
    assert.equal(bots.filter(x=>x.section==='SmartTechnology').length,3);
    assert.deepEqual(bots.find(x=>x.id===other.id),before);
    const chief=bots.find(x=>x.id===saman.id);
    assert.equal(chief.chiefOfStaff,true);
    assert.equal(chief.browserProfile,one.browser_session);
    assert.ok(!chief.toolScope.allow.includes('mcp:metricool:createScheduledPost'));
    const publisher=bots.find(x=>x.id===one.workers.publisher);
    const care=bots.find(x=>x.id===one.workers.customer_care);
    assert.ok(publisher.toolScope.allow.includes('mcp:metricool:createScheduledPost'));
    assert.deepEqual(care.mcpServers,[]);
    assert.ok(!care.toolScope.allow.some(x=>x.startsWith('mcp:metricool:')));
    assert.equal(publisher.browserProfile,chief.browserProfile);
    assert.equal(care.browserProfile,chief.browserProfile);
    assert.deepEqual(publisher.modelSelection,chief.modelSelection);
    assert.deepEqual(care.modelSelection,chief.modelSelection);
    const after=JSON.parse(readFileSync(join(folder,'workflow.json')));
    for(const key of Object.keys(settings))assert.deepEqual(after[key],settings[key]);
    assert.equal(readFileSync(join(folder,'daily-ledger.json'),'utf8'),'["unchanged history"]');
    const routines=(await api('routines')).routines;
    assert.equal(routines.length,1);assert.equal(routines[0].enabled,false);
    assert.match(routines[0].prompt,/coordinate_bots/);
    assert.match(routines[0].prompt,/never delegate both browser workers at once/i);
    assert.equal(after.specialists.instant_inbox_trigger,'unavailable_in_current_metricool_connector');
    await assert.rejects(configureSpecialists(fixture.info.url,folder,{activate:true}),/acceptance/);
    assert.equal((await api('routines')).routines[0].enabled,false);
    await api('bots/'+one.workers.customer_care,{section:'Another team'},'PATCH');
    await assert.rejects(configureSpecialists(fixture.info.url,folder),/collision/);
  } finally {await fixture.close();rmSync(folder,{recursive:true,force:true});}
});

test('manager delegates narrow jobs and validates evidence instead of doing their work',()=>{
  const prompt=specialistDailyPrompt('/state',{publisher:'p',customer_care:'c'});
  assert.ok(prompt.length<4500);
  assert.match(prompt,/Narin/);assert.match(prompt,/Azad/);
  assert.match(prompt,/uncertain/);assert.match(prompt,/observed_at/);
  assert.doesNotMatch(prompt,/Sol/);
});
