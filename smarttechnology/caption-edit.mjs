import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

function captionEdit(mode,expected){
 if(location.href!==expected.editor_url)return {status:'blocked',reason:'The exact existing post editor changed'};
 const selector='[contenteditable="true"][role="combobox"][aria-label="Write in the dialogue box to include text with your post."]';
 const matches=Array.from(document.querySelectorAll(selector)).filter(el=>el.getClientRects().length);
 if(matches.length!==1)return {status:'blocked',reason:'Exactly one visible caption editor is required'};
 const field=matches[0],text=field.innerText.replace(/\r\n/g,'\n');
 if(field.closest('[inert]')||field.getAttribute('aria-disabled')==='true'||!field.isContentEditable)
  return {status:'blocked',reason:'The caption editor is not editable'};
 if(mode==='verify')return {status:text===expected.caption?'verified':'blocked',exact_match:text===expected.caption,observed_length:text.length,selector};
 if(text!==expected.original_caption)return {status:'blocked',reason:'Caption changed since the before observation; preserve the current draft'};
 field.focus();
 if(field.ownerDocument.activeElement!==field||!field.isContentEditable)return {status:'blocked',reason:'Caption focus could not be verified'};
 const selection=field.ownerDocument.getSelection(),range=field.ownerDocument.createRange();
 range.selectNodeContents(field);selection.removeAllRanges();selection.addRange(range);
 const selected=selection.rangeCount===1?selection.getRangeAt(0):null;
 if(!selected||selected.startContainer!==field||selected.startOffset!==0||selected.endContainer!==field||selected.endOffset!==field.childNodes.length)
  return {status:'blocked',reason:'The complete original caption was not selected'};
 return {status:'ready',selector,selected_length:selection.toString().length,text_unchanged:field.innerText.replace(/\r\n/g,'\n')===expected.original_caption};
}

export function captionEditScript(mode,input){
 if(!['select','verify'].includes(mode))throw new Error('Choose select or verify.');
 if(!input||typeof input.editor_url!=='string'||typeof input.original_caption!=='string'||typeof input.caption!=='string'
   ||input.original_caption.length>2200||input.caption.length<20||input.caption.length>2200)throw new Error('Supply the observed editor_url, complete original_caption and reviewed replacement caption.');
 const url=new URL(input.editor_url);
 if(!['https:','http:'].includes(url.protocol)||url.username||url.password||!url.searchParams.get('business_content_id')||!url.searchParams.get('asset_id'))
  throw new Error('Use the observed existing-post editor URL with its content and account identifiers.');
 return `(${captionEdit.toString()})(${JSON.stringify(mode)},${JSON.stringify(input)})`;
}

if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
 if(process.argv.length!==4)throw new Error('Usage: node caption-edit.mjs select|verify INPUT.json');
 process.stdout.write(captionEditScript(process.argv[2],JSON.parse(readFileSync(process.argv[3],'utf8')))+'\n');
}
