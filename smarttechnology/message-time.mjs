import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

function hoverTarget(expected) {
  const scope='[role="region"][aria-label="Message list container with messages, suggestions and typing indicators"]';
  const before=new URL(expected.source_url),current=new URL(location.href);
  const keys=['asset_id','business_id','selected_item_id','thread_type'];
  if(before.origin!==current.origin||before.pathname!==current.pathname
    ||keys.some(key=>JSON.stringify(before.searchParams.getAll(key))!==JSON.stringify(current.searchParams.getAll(key))))
    return {status:'blocked',reason:'Thread changed before message selection'};
  const region=document.querySelector(scope);
  if(!region)return {status:'blocked',reason:'Message region missing'};
  const matches=Array.from(region.querySelectorAll('span')).filter(el=>!el.children.length
    && el.getClientRects().length && el.innerText.trim()===expected.text.trim());
  if(matches.length!==1)return {status:'blocked',reason:'Exact incoming text is not unique; identify its specific incoming bubble'};
  const path=[];
  for(let el=matches[0];el!==region;el=el.parentElement){
    const siblings=Array.from(el.parentElement.children).filter(item=>item.tagName===el.tagName);
    path.unshift(`${el.tagName.toLowerCase()}:nth-of-type(${siblings.indexOf(el)+1})`);
  }
  return {...expected,source_url:location.href,text:matches[0].innerText,selector:scope+' > '+path.join(' > ')};
}

function hoverCapture(target) {
  if(location.href!==target.source_url)return {status:'blocked',reason:'Thread changed during timestamp capture'};
  const node=document.querySelector(target.selector);
  if(!node||node.innerText!==target.text||!node.matches(':hover'))return {status:'blocked',reason:'The exact message is no longer hovered'};
  const tips=Array.from(document.querySelectorAll('[role="tooltip"]')).filter(el=>el.getClientRects().length);
  if(tips.length!==1)return {status:'blocked',reason:'Read one visible message timestamp tooltip after hover'};
  return {channel:target.channel,thread_id:target.thread_id,text:node.innerText,source_url:location.href,
    url_before:target.source_url,url_after:location.href,tooltip_text:tips[0].innerText,
    method:'message_hover',observed_at:new Date().toISOString()};
}

export function messageTimeScript(mode,input) {
  if(!input||typeof input.text!=='string'||typeof input.source_url!=='string'
    ||typeof input.channel!=='string'||typeof input.thread_id!=='string')throw new Error('Use the observed message text, source_url, channel and thread_id.');
  if(mode==='capture'&&typeof input.selector!=='string')throw new Error('Use the actual selector returned by target.');
  const action=mode==='target'?hoverTarget:mode==='capture'?hoverCapture:null;
  if(!action)throw new Error('Choose target or capture.');
  return `(${action.toString()})(${JSON.stringify(input)})`;
}

if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
  if(process.argv.length!==4)throw new Error('Usage: node message-time.mjs target|capture INPUT.json');
  process.stdout.write(messageTimeScript(process.argv[2],JSON.parse(readFileSync(process.argv[3],'utf8')))+'\n');
}
