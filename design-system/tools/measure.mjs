// node tools/measure.mjs NAME URL : what a public page is made of, in measured/NAME/data.json with pictures of its parts. Reads only. DARK=1 asks for its dark version.
import fs from 'fs'; import path from 'path'; import {open} from './browser.mjs';
const [slug,url]=process.argv.slice(2); const out=path.join(path.dirname(path.resolve(process.argv[1])),'../measured',slug); fs.mkdirSync(out,{recursive:true});
const b=await open();
const kill=setTimeout(()=>{console.log(slug,'TIMEOUT');process.exit(3)},85000);
const pg=await b.newPage({viewport:{width:1440,height:900},deviceScaleFactor:1.5,colorScheme:process.env.DARK?'dark':'light'});
await pg.goto(url,{waitUntil:'domcontentloaded',timeout:25000}); await pg.waitForTimeout(3500);
for(const t of ['Accept all','Accept All','Accept','Got it','Allow all','I agree','OK']){const x=pg.getByRole('button',{name:t,exact:true}).first(); if(await x.isVisible().catch(()=>false)){await x.click({timeout:1000}).catch(()=>{});break}}
await pg.screenshot({path:out+'/fold.jpg',type:'jpeg',quality:82});
const H=Math.min(await pg.evaluate(()=>document.documentElement.scrollHeight),16000);
let i=0; for(let y=0;y<H&&i<16;y+=850,i++){await pg.evaluate(y=>window.scrollTo(0,y),y);await pg.waitForTimeout(420);await pg.screenshot({path:`${out}/s${String(i).padStart(2,'0')}.jpg`,type:'jpeg',quality:70})}
await pg.evaluate(()=>window.scrollTo(0,0)); await pg.waitForTimeout(400);
const data=await pg.evaluate(()=>{
 const cv=document.createElement('canvas').getContext('2d',{willReadFrequently:true}); const cc={};
 const hex=c=>{if(cc[c])return cc[c];cv.clearRect(0,0,1,1);cv.fillStyle='#000';cv.fillStyle=c;cv.fillRect(0,0,1,1);const d=cv.getImageData(0,0,1,1).data;const h='#'+[...d].slice(0,3).map(x=>x.toString(16).padStart(2,'0')).join('');return cc[c]=d[3]==0?null:d[3]<255?h+' @'+Math.round(d[3]/2.55)+'%':h};
 const all=[...document.querySelectorAll('body *')]; const type={},bg={},bd={},rad={},sh={},gap={},pad={},tr={},maxw={}; const add=(o,k,n=1)=>{if(k)o[k]=(o[k]||0)+n};
 const comps=[]; let cid=0; const seen={};
 for(const e of all){const r=e.getBoundingClientRect(); if(r.width<4||r.height<4)continue; const s=getComputedStyle(e); if(s.visibility=='hidden'||s.display=='none')continue;
  const own=[...e.childNodes].filter(n=>n.nodeType==3).map(n=>n.textContent.trim()).join(' ').trim(); const y=Math.round(r.top+scrollY);
  if(own){const k=[s.fontFamily.split(',')[0].replace(/"/g,''),s.fontSize,s.fontWeight,s.lineHeight,s.letterSpacing,s.textTransform].join(' | ');const t=type[k]??={chars:0,n:0,colors:{},sample:own.slice(0,60),y,tag:e.tagName};t.chars+=own.length;t.n++;add(t.colors,hex(s.color),own.length)}
  const B=hex(s.backgroundColor); if(B)add(bg,B,Math.round(r.width*r.height/1000));
  const bw=parseFloat(s.borderTopWidth)||parseFloat(s.borderBottomWidth); const bc=bw?hex(parseFloat(s.borderTopWidth)?s.borderTopColor:s.borderBottomColor):null; if(bc)add(bd,bw+'px '+s.borderTopStyle+' '+bc);
  if(s.borderTopLeftRadius!='0px')add(rad,s.borderTopLeftRadius); if(s.boxShadow!='none')add(sh,s.boxShadow.slice(0,220)); if(s.gap!='normal'&&s.gap!='normal normal')add(gap,s.gap);
  for(const p of [s.paddingTop,s.paddingLeft])if(p!='0px')add(pad,p); if(s.transitionDuration!='0s')add(tr,s.transitionDuration.split(',')[0]+' '+s.transitionTimingFunction.split(/,(?![^(]*\))/)[0]); if(/px/.test(s.maxWidth)&&r.width>500)add(maxw,s.maxWidth);
  const role=e.getAttribute('role'); let kind=null; const click=e.tagName=='BUTTON'||e.tagName=='A'||role=='button';
  if(role=='tab')kind='tab'; else if(e.tagName=='SUMMARY'||(e.tagName=='BUTTON'&&e.hasAttribute('aria-expanded')&&r.width>380))kind='accordion';
  else if(e.tagName=='INPUT'||e.tagName=='TEXTAREA')kind='input'; else if(e.tagName=='NAV'||e.tagName=='HEADER')kind='nav'; else if(e.tagName=='FOOTER')kind='footer';
  else if(click&&r.height>=22&&r.height<=72&&r.width<360&&(B||bc))kind='button'; else if(click&&own&&r.height<50&&r.width<300)kind='link';
  else if(!click&&(B||bc)&&r.height>=16&&r.height<=34&&r.width>=24&&r.width<260&&e.innerText)kind='badge';
  else if((B||bc||s.boxShadow!='none')&&r.width>=220&&r.width<=1000&&r.height>=120&&r.height<=900&&(bc||s.borderTopLeftRadius!='0px'||s.boxShadow!='none'))kind='card';
  if(kind){const st={w:Math.round(r.width),h:Math.round(r.height),bg:B,color:hex(s.color),border:bc?bw+'px '+bc:null,radius:s.borderTopLeftRadius,padding:s.padding,font:`${s.fontFamily.split(',')[0].replace(/"/g,'')} ${s.fontSize}/${s.lineHeight} ${s.fontWeight} ${s.letterSpacing}`,shadow:s.boxShadow=='none'?null:s.boxShadow.slice(0,300),bgi:s.backgroundImage=='none'?null:s.backgroundImage.slice(0,200),blur:s.backdropFilter=='none'?null:s.backdropFilter,gap:s.gap,display:s.display,position:s.position,transition:s.transitionDuration=='0s'?null:(s.transitionProperty+' '+s.transitionDuration).slice(0,160)};
   const sig=kind+[st.bg,st.border,st.radius,kind=='card'?'':st.h,st.font].join('~'); seen[sig]=(seen[sig]||0)+1; if(seen[sig]==1){e.dataset.mid=++cid;comps.push({id:cid,kind,sig,y,text:(e.innerText||'').slice(0,90).replace(/\n/g,' / '),...st})}}
 }
 for(const c of comps){c.count=seen[c.sig];delete c.sig}
 const top=(o,n)=>Object.entries(o).sort((a,b)=>b[1]-a[1]).slice(0,n); const bps={},kf=[],vars={}; let blocked=0;
 const walk=rs=>{for(const r of rs){if(r.media&&r.cssRules){(r.conditionText.match(/[\d.]+(px|rem|em)/g)||[]).forEach(x=>add(bps,x))} if(r.type==7)kf.push(r.name); if(r.selectorText&&/^(:root|html|:host|body|\[data-theme)/.test(r.selectorText))for(const p of r.style)if(p.startsWith('--'))vars[p]=r.style.getPropertyValue(p).trim().slice(0,90); if(r.cssRules&&r.type!=7)try{walk(r.cssRules)}catch{}}};
 for(const s of document.styleSheets)try{walk(s.cssRules)}catch{blocked++}
 let main=document.querySelector('main')||document.body; while(main.children.length==1)main=main.children[0];
 const sections=[...main.children].map(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e),h=e.querySelector('h1,h2,h3');return{y:Math.round(r.top+scrollY),h:Math.round(r.height),w:Math.round(r.width),pt:s.paddingTop,pb:s.paddingBottom,mt:s.marginTop,head:h?.innerText.slice(0,80)}}).filter(x=>x.h>60);
 const heads=[...document.querySelectorAll('h1,h2,h3')].map(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return{tag:e.tagName,text:e.innerText.slice(0,80).replace(/\n/g,' / '),x:Math.round(r.left),y:Math.round(r.top+scrollY),w:Math.round(r.width),font:s.fontFamily.split(',')[0].replace(/"/g,''),size:s.fontSize,weight:s.fontWeight,lh:s.lineHeight,ls:s.letterSpacing,color:hex(s.color),align:s.textAlign,kids:[...new Set([...e.querySelectorAll('*')].map(k=>hex(getComputedStyle(k).color)))]}}).filter(x=>x.w>10).slice(0,40);
 return{title:document.title,height:document.documentElement.scrollHeight,bodyBg:hex(getComputedStyle(document.body).backgroundColor),looked:all.length,sheetsBlocked:blocked,fonts:[...new Set([...document.fonts].filter(f=>f.status=='loaded').map(f=>f.family.replace(/"/g,'')+' '+f.weight))],type:Object.entries(type).map(([k,v])=>({k,...v,colors:top(v.colors,4)})).sort((a,b)=>b.chars-a.chars).slice(0,30),bg:top(bg,14),border:top(bd,12),radius:top(rad,10),shadow:top(sh,8),gap:top(gap,12),pad:top(pad,14),transition:top(tr,8),maxw:top(maxw,8),breakpoints:top(bps,10),keyframes:[...new Set(kf)].slice(0,60),varCount:Object.keys(vars).length,vars,sections,heads,comps}});
// crops and hover, a few of each kind
const want={nav:2,button:7,badge:4,card:8,tab:2,accordion:1,input:2,link:3,footer:1}; const got={};
for(const c of data.comps){got[c.kind]=(got[c.kind]||0)+1; if(got[c.kind]>want[c.kind])continue; const el=pg.locator(`[data-mid="${c.id}"]`).first();
 try{await el.scrollIntoViewIfNeeded({timeout:1200});await pg.waitForTimeout(c.kind=='card'?350:80);const f=`c${c.id}-${c.kind}.jpg`;
  if(['button','link','tab'].includes(c.kind)){const g=()=>el.evaluate(e=>{const s=getComputedStyle(e);return{bg:s.backgroundColor,color:s.color,border:s.borderTopColor,opacity:s.opacity,transform:s.transform,shadow:s.boxShadow,filter:s.filter}});await pg.mouse.move(2,2);const a=await g();const bx=await el.boundingBox();if(bx)await pg.screenshot({path:out+'/'+f,type:'jpeg',quality:90,clip:{x:Math.max(0,bx.x-16),y:Math.max(0,bx.y-12),width:bx.width+32,height:bx.height+24},timeout:3000});c.crop=f;await el.hover({timeout:1000});await pg.waitForTimeout(350);const z=await g();c.hover=Object.fromEntries(Object.keys(z).filter(k=>z[k]!=a[k]).map(k=>[k,a[k]+' -> '+z[k]]))}
  else{await el.screenshot({path:out+'/'+f,type:'jpeg',quality:85,timeout:3500});c.crop=f}
 }catch(e){c.cropError=String(e).slice(0,80)}}
fs.writeFileSync(out+'/data.json',JSON.stringify({slug,url,...data},null,1));
await pg.setViewportSize({width:390,height:844});await pg.reload({waitUntil:'domcontentloaded',timeout:15000}).catch(()=>{});await pg.waitForTimeout(2000);await pg.screenshot({path:out+'/mobile.jpg',type:'jpeg',quality:75}).catch(()=>{});
console.log(slug,'ok nodes',data.looked,'type',data.type.length,'comps',data.comps.length,'crops',data.comps.filter(c=>c.crop).length,'failed',data.comps.filter(c=>c.cropError).length,'vars',data.varCount,'height',data.height);clearTimeout(kill);await b.close();process.exit(0);
