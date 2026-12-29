import assert from 'node:assert/strict';
import {test} from 'node:test';
import {captionEditScript} from './caption-edit.mjs';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {createServer} from 'node:http';
import {mkdtempSync,mkdirSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import {agentBrowserIntegration,closeBrowserSession} from '../server/browser-engine.ts';
import {openGate} from '../server/browser/egress/gate.ts';
import {refusalFor} from '../server/browser/egress/policy.ts';
const run=promisify(execFile),binary=process.env.OMB_NATIVE_BROWSER_BINARY,chrome=process.env.OMB_NATIVE_CHROME_BINARY;
test('caption replacement removes old text and keeps multiline English Arabic and Sorani intact', {skip:!binary||!chrome,timeout:90000},async()=>{
 const home=mkdtempSync(join(tmpdir(),'saman-caption-'));
 const server=createServer((_req,res)=>res.writeHead(200,{'content-type':'text/html; charset=utf-8'}).end('<div contenteditable="true" role="combobox" aria-label="Write in the dialogue box to include text with your post."><div>Old caption</div><div>7,200 IQD</div><div>Ask us for details</div></div><input id="other" value="Keep this field"><script>document.addEventListener("input",e=>{document.title=e.isTrusted?"trusted-input":"synthetic-input"})</script>'));
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const url=`http://127.0.0.1:${server.address().port}/latest/composer/?business_content_id=test&asset_id=fixture`;
 const gate=await openGate({decide:(destination,addresses)=>refusalFor(destination,addresses,{host:'desktop',ownPort:()=>false,botPort:async()=>false,localNetwork:true,allowed:()=>false})});
 const spec=agentBrowserIntegration({egressPort:gate.port,binaryPath:binary,session:'caption',encryptionKey:'1'.repeat(64),persistent:false,restoreSnapshots:false,dataDir:home,env:{HOME:home,PATH:process.env.PATH,AGENT_BROWSER_EXECUTABLE_PATH:chrome}});
 const env={HOME:home,PATH:process.env.PATH,AGENT_BROWSER_EXECUTABLE_PATH:chrome,...spec.env};
 mkdirSync(dirname(env.AGENT_BROWSER_CONFIG),{recursive:true});writeFileSync(env.AGENT_BROWSER_CONFIG,'{}\n');
 const command=async(...args)=>JSON.parse((await run(binary,[...args,'--json'],{env,timeout:30000})).stdout);
 const selector='[contenteditable="true"][role="combobox"]';
 const caption='Corrected offer\nالسعر حسب الطلب\nتەنها فرۆشتن بە کۆمەڵ';
 try {
  await command('open',url);
  const input={editor_url:url,original_caption:(await command('get','text',selector)).data.text,caption};
  assert.equal((await command('eval',captionEditScript('select',input))).data.result.status,'ready');
  await command('type',selector,caption);
  assert.equal((await command('get','text',selector)).data.text,caption);
  assert.equal((await command('eval',captionEditScript('verify',input))).data.result.status,'verified');
  assert.equal((await command('get','value','#other')).data.value,'Keep this field');
  assert.equal((await command('eval','document.title')).data.result,'trusted-input');
  assert.equal((await command('eval',captionEditScript('select',input))).data.result.status,'blocked');
 } finally {await closeBrowserSession(binary,env).catch(()=>{});await new Promise(r=>server.close(r));await gate.close();rmSync(home,{recursive:true,force:true});}
});

test('caption selection refuses another post, changed draft, ambiguous or disabled editors',async()=>{
 const {runInNewContext}=await import('node:vm');
 const input={editor_url:'https://business.facebook.com/latest/composer/?asset_id=one&business_content_id=original',original_caption:'Existing price caption',caption:'Reviewed replacement caption'};
 const field={innerText:input.original_caption,textContent:input.original_caption,isContentEditable:true,getClientRects:()=>[{}],closest:()=>null,getAttribute:()=>null};
 const context={location:{href:input.editor_url},document:{querySelectorAll:()=>[field]}};
 const check=()=>runInNewContext(captionEditScript('select',input),context);
 context.location.href=input.editor_url.replace('original','different');assert.equal(check().status,'blocked');context.location.href=input.editor_url;
 field.innerText='Owner is editing';assert.equal(check().status,'blocked');field.innerText=input.original_caption;
 context.document.querySelectorAll=()=>[field,field];assert.equal(check().status,'blocked');context.document.querySelectorAll=()=>[field];
 field.getAttribute=()=> 'true';assert.equal(check().status,'blocked');
 assert.throws(()=>captionEditScript('select',{...input,editor_url:'https://business.facebook.com/'}),/existing-post editor/);
 assert.throws(()=>captionEditScript('select',{...input,caption:''}),/reviewed replacement/);
});
