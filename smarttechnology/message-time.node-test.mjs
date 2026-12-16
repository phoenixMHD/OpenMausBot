import assert from 'node:assert/strict';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';
import {messageTimeScript} from './message-time.mjs';

function page(text='بە چەند'){
  const region={children:[]};
  const span={tagName:'SPAN',parentElement:region,children:[],innerText:text,getClientRects:()=>[{}],matches:()=>true};
  region.children=[span];region.querySelectorAll=()=>[span];
  const tip={innerText:'Tuesday 13:24',getClientRects:()=>[{}]};
  const input={channel:'facebook',thread_id:'123',text,source_url:'https://business.facebook.com/latest/inbox/messenger?asset_id=456&selected_item_id=123'};
  const scope='[role="region"][aria-label="Message list container with messages, suggestions and typing indicators"]';
  const selector=scope+' > span:nth-of-type(1)';
  const context={URL,location:{href:input.source_url},document:{querySelector:s=>s===scope?region:s===selector?span:null,querySelectorAll:()=>[tip]}};
  return {input,context,region,span,tip};
}

test('message hover scripts capture only the unique hovered message in the unchanged thread',()=>{
  const p=page();
  const target=runInNewContext(messageTimeScript('target',p.input),p.context);
  assert.match(target.selector,/span:nth-of-type\(1\)$/);
  const capture=runInNewContext(messageTimeScript('capture',target),p.context);
  assert.equal(capture.text,p.input.text);assert.equal(capture.tooltip_text,'Tuesday 13:24');
  assert.equal(capture.url_before,capture.url_after);
  p.context.location.href=p.input.source_url.replace('123','other');
  assert.equal(runInNewContext(messageTimeScript('capture',target),p.context).status,'blocked');
});

test('Meta mailbox parameters do not hide the same recipient, but identity changes stay blocked',()=>{
  const p=page();p.context.location.href+='&mailbox_id=456';
  const target=runInNewContext(messageTimeScript('target',p.input),p.context);
  assert.equal(target.source_url,p.context.location.href);
  assert.ok(target.selector);
  for(const url of [p.context.location.href.replace('selected_item_id=123','selected_item_id=other'),
    p.context.location.href.replace('asset_id=456','asset_id=other'),
    p.context.location.href.replace('/messenger','/instagram_direct')]){
    p.context.location.href=url;
    assert.equal(runInNewContext(messageTimeScript('target',p.input),p.context).status,'blocked');
  }
});

test('ambiguous text, lost hover and missing tooltip remain blocked',()=>{
  const p=page();const target=runInNewContext(messageTimeScript('target',p.input),p.context);
  p.region.querySelectorAll=()=>[p.span,p.span];
  assert.equal(runInNewContext(messageTimeScript('target',p.input),p.context).status,'blocked');
  p.span.matches=()=>false;
  assert.equal(runInNewContext(messageTimeScript('capture',target),p.context).status,'blocked');
  p.span.matches=()=>true;p.tip.getClientRects=()=>[];
  assert.equal(runInNewContext(messageTimeScript('capture',target),p.context).status,'blocked');
});

test('customer text is serialized as data rather than executable browser code',()=>{
  const p=page('";globalThis.compromised=true;//');
  assert.equal(runInNewContext(messageTimeScript('target',p.input),p.context).text,p.input.text);
  assert.equal(p.context.compromised,undefined);
  assert.throws(()=>messageTimeScript('capture',p.input),/actual selector/);
});
