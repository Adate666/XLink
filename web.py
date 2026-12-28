"""Pages web vues par les visiteurs."""
import json

from i18n import WEB_EN

_HEAD = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>XLink</title><style>
:root{color-scheme:dark;--bg:#18120d;--a:#f4c196;--t:#f4f4f4;--c:#000000}
:root[data-theme=light]{color-scheme:light;--bg:#f4f4f4;--a:#8a4f1f;--t:#18120d;--c:#ffffff}
*{box-sizing:border-box}[hidden]{display:none!important}
body{background:var(--bg);color:var(--t);font-family:system-ui,sans-serif;max-width:760px;margin:0 auto;padding:16px 16px 90px}
h1{color:var(--a);margin:4px 0 12px}
button,.btn,input,select,textarea{font:inherit;padding:9px 13px;border-radius:10px;border:1px solid #8886}
input,select,textarea{background:var(--c);color:var(--t);border-color:#f4c19655}
button,.btn{font-weight:600;background:var(--a);color:var(--bg);border:0;cursor:pointer;text-decoration:none;display:inline-block}
.soft{background:var(--c);color:var(--t);border:1px solid #f4c19655}
button:disabled{opacity:.4}:focus-visible{outline:2px solid var(--t)}
#list.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px}
.grid .row{flex-direction:column;text-align:center;margin:0}.grid .n{flex:none;width:100%}
.grid .ico{width:100%;font-size:3em}.grid img.ico{height:110px}.grid>p,.grid>button{grid-column:1/-1}
.bar{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0;align-items:center}.grow{flex:1;min-width:140px}
.row{display:flex;align-items:center;gap:10px;padding:10px;border-radius:12px;background:var(--c);border:1px solid #f4c19633;margin:6px 0}
.row input{width:20px;height:20px;flex:none}.n{flex:1;min-width:0;overflow-wrap:anywhere;cursor:pointer}
.n small{opacity:.6;display:block}.ico{font-size:1.5em;width:48px;text-align:center;flex:none}img.ico{height:48px;object-fit:cover;border-radius:8px}
progress{width:100%;accent-color:var(--a)}#msg{min-height:1.4em}textarea{width:100%;min-height:110px}
#drop{border:2px dashed var(--a);border-radius:12px;padding:14px;text-align:center;opacity:.8}
#sel{position:fixed;left:0;right:0;bottom:0;padding:14px;background:var(--c);border-top:1px solid #f4c19655;text-align:center}
#view{position:fixed;inset:0;background:#000000f2;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:12px}
#view img,#view video{max-width:100%;max-height:80vh}
h1 img{width:42px;height:42px;vertical-align:middle;margin-right:10px}
#lang,#theme{float:right;padding:6px 10px;font-size:.8em;margin-left:6px}#left{color:var(--a);min-height:0}
#hello{text-align:center;margin:8vh 0 24px}#hello img{width:96px;height:96px;animation:pop .6s ease-out}
@keyframes pop{from{transform:scale(.6);opacity:0}to{transform:none;opacity:1}}
</style></head><body><h1><img src="/logo.png" alt="">XLink</h1>
<button id="lang" class="soft" type="button"></button><button id="theme" class="soft" type="button">◐</button><div id="left"></div>
<script>
const EN=__EN__;
let LANG;try{LANG=localStorage.getItem('lang')}catch(_){}
if(!LANG) LANG=(navigator.language||'fr').startsWith('fr')?'fr':'en';
const T=s=>LANG==='en'&&EN[s]||s;
function translate(){document.documentElement.lang=LANG;
 const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;
 while(n=w.nextNode()){const k=n.nodeValue.trim();if(k&&LANG==='en'&&EN[k]&&n.parentNode.tagName!=='SCRIPT') n.nodeValue=n.nodeValue.replace(k,EN[k])}
 document.querySelectorAll('[placeholder]').forEach(e=>e.placeholder=T(e.placeholder))}
function showLeft(s){document.getElementById('left').textContent=s===null||s===undefined?'':T('Le partage se ferme dans')+' '+Math.max(1,Math.ceil(s/60))+' '+T('min')}
let THEME;try{THEME=localStorage.getItem('theme')}catch(_){}
if(THEME) document.documentElement.dataset.theme=THEME;
// identifiant stable d'un fichier : un envoi interrompu reprend là où il s'était arrêté
function fileId(f,extra){const s=[f.name,f.size,f.lastModified,extra].join('|');let a=0x811c9dc5,b=0x1000193;
 for(let i=0;i<s.length;i++){a=Math.imul(a^s.charCodeAt(i),16777619);b=Math.imul(b^s.charCodeAt(i),2246822519)}
 return (a>>>0).toString(16).padStart(8,'0')+(b>>>0).toString(16).padStart(8,'0')}
async function sendFile(f,opt,signal,onstep){
 const q=new URLSearchParams({name:f.name,total:f.size,id:fileId(f,JSON.stringify(opt))});
 for(const k in opt) if(opt[k]) q.set(k,opt[k]);
 let off=0,tries=0,done=false,first=true;
 while(!done){const part=f.slice(off,off+8*1024*1024);let r,d;
  q.set('offset',off);if(first) q.set('fresh','1'); else q.delete('fresh');
  try{r=await fetch('/api/upload?'+q,{method:'POST',headers:{'X-XLink':'1'},body:part,signal});d=await r.json()}
  catch(_){if(signal&&signal.aborted) throw new Error(T('envoi annulé'));if(++tries>10) throw new Error(T('réseau indisponible'));
   onstep(off,0,T('Coupure réseau, nouvel essai…'));await new Promise(z=>setTimeout(z,3000));continue}
  first=false;
  if(r.status===409&&d.size!==undefined){off=d.size;if(++tries>10) throw new Error(T(d.error));continue}
  if(!r.ok) throw new Error(T(d.error));
  tries=0;off+=part.size;done=d.done;onstep(off,part.size);
  if(signal&&signal.aborted) throw new Error(T('envoi annulé'))}}
document.addEventListener('DOMContentLoaded',()=>{translate();
 document.getElementById('theme').onclick=()=>{const l=document.documentElement.dataset.theme==='light'?'dark':'light';
  document.documentElement.dataset.theme=l;try{localStorage.setItem('theme',l)}catch(_){}};const b=document.getElementById('lang');
 b.textContent=LANG==='fr'?'English':'Français';
 b.onclick=()=>{try{localStorage.setItem('lang',LANG==='fr'?'en':'fr')}catch(_){}location.reload()}});
</script>""".replace("__EN__", json.dumps(WEB_EN, ensure_ascii=False).replace("<", "\\u003c"))

HUB = """
<div id="hub" hidden><div class="bar"><button id="hme" class="soft"></button><button id="hin" class="soft">📥 Reçus</button>
<button id="hch" class="soft">💬 Discussion</button><button id="hpe" class="soft">📤 Envoyer à un appareil</button>
<button id="hsc" class="soft" hidden>🖥 Écran du PC</button><span id="howner"></span></div>
<div id="pme" class="panel" hidden><div class="bar"><input id="pseudo" class="grow" maxlength="24" placeholder="Votre pseudo">
<button id="psave">Enregistrer</button></div><div id="avatars" class="bar"></div></div>
<div id="pin" class="panel" hidden></div>
<div id="pch" class="panel" hidden><small>Toucher un message pour répondre en privé.</small><div id="log"></div><div class="bar"><span>À :</span><select id="rcpt" class="grow"></select></div>
<div id="cerr"></div><div class="bar"><input id="say" class="grow" maxlength="2000" placeholder="Votre message…">
<button id="sayb">Envoyer</button></div></div>
<div id="ppe" class="panel" hidden></div>
<div id="psc" class="panel" hidden><img id="scr" alt=""><div id="ctl" hidden><p>Vous contrôlez le PC : touchez pour cliquer, maintenez pour un clic droit.</p>
<div class="bar"><input id="type" class="grow" placeholder="Écrire sur le PC…"><button id="typeb">Envoyer</button></div>
<div class="bar" id="keys"></div></div></div>
<input id="hfile" type="file" multiple hidden></div>
<style>.panel{background:var(--c);border:1px solid #f4c19633;border-radius:12px;padding:10px;margin:8px 0}
#log{max-height:260px;overflow:auto}#log div{margin:6px 0;overflow-wrap:anywhere;white-space:pre-wrap}#log .mine{text-align:right}#log .copy{padding:0 6px;margin-left:6px;font-size:.75em}
#hub>.bar{gap:6px}#hub>.bar button{padding:6px 9px;font-size:.82em}
#scr{width:100%;border-radius:8px;touch-action:none;user-select:none;-webkit-user-select:none}.dot{color:var(--a)}</style>
<script>
(()=>{const $=id=>document.getElementById(id);let since=0,target=null,need=null,me=null,unread=0,known=-1,avatar='🙂';
const make=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
const post=(url,data)=>fetch(url,{method:'POST',headers:{'X-XLink':'1'},body:JSON.stringify(data)});
const panels=['pme','pin','pch','ppe','psc'];
function open(id){const show=$(id).hidden;panels.forEach(p=>$(p).hidden=true);$(id).hidden=!show;
 if(id==='pch'&&show){unread=0;$('hch').textContent=T('💬 Discussion');$('log').scrollTop=1e9}
 if(id==='psc'&&show) frame()}
$('hme').onclick=()=>open('pme');$('hin').onclick=()=>open('pin');$('hch').onclick=()=>open('pch');
$('hpe').onclick=()=>open('ppe');$('hsc').onclick=()=>open('psc');
function avatars(list){$('avatars').replaceChildren(...list.map(a=>{const b=make('button',a,a===avatar?'':'soft');
 b.onclick=()=>{avatar=a;avatars(list)};return b}))}
$('psave').onclick=async()=>{await post('/api/profile',{pseudo:$('pseudo').value,avatar});open('pme');poll()};
async function sendTo(files,opt,note){
 try{for(const f of files) await sendFile(f,opt,null,(off,n,info)=>{note.textContent=info||f.name+' : '+(f.size?Math.round(off*100/f.size):100)+' %'});
  note.textContent=T('Envoi terminé ✔')}catch(e){note.textContent=T('Échec : ')+e.message}}
$('hfile').onchange=()=>{const files=[...$('hfile').files];if(files.length&&target) sendTo(files,target,need);$('hfile').value=''};
function choose(opt,note){target=opt;need=note;$('hfile').click()}
let sig='',rsig='';
function recipients(list){
 const sel=$('rcpt'),cur=sel.value,label=sel.selectedOptions[0]?sel.selectedOptions[0].textContent:'';
 const all=[['',T('Tous')],['pc','PC'],...list.map(p=>[p.id,p.avatar+' '+p.name])];
 // destinataire parti : on le garde sélectionné pour ne pas écrire à tous par erreur
 if(cur&&!all.some(o=>o[0]===cur)) all.push([cur,label.replace(' '+T('(parti)'),'')+' '+T('(parti)')]);
 const s=JSON.stringify(all);if(s===rsig) return;rsig=s;
 sel.replaceChildren(...all.map(([v,t])=>{const o=make('option',t);o.value=v;return o}));sel.value=cur}
function reply(m){
 const sel=$('rcpt');$('cerr').textContent='';
 // expéditeur parti : on le sélectionne quand même, l'envoi sera refusé au lieu de partir à tous
 if(!m.from){$('cerr').textContent=T("Ce destinataire n'est plus connecté")}
 const value=m.from||'parti';
 if(![...sel.options].some(o=>o.value===value)){const o=make('option',m.who);o.value=value;sel.append(o);rsig=''}
 sel.value=value;$('say').focus()}
function lists(d){
 recipients(d.contacts);
 const s=JSON.stringify([d.inbox,d.peers]);if(s===sig) return;sig=s;
 const inbox=d.inbox.map(o=>{const row=make('div',undefined,'row'),n=make('div',undefined,'n');
  if(o.kind==='request'){n.textContent=o.sender+' '+T('vous demande un fichier');n.append(make('small',o.text));
   const note=make('small');n.append(note);const b=make('button',T('Choisir'));b.onclick=()=>choose({req:o.id},note);row.append(n,b)}
  else{n.textContent=(o.isdir?'📁 ':'📄 ')+o.name;n.append(make('small',T('de')+' '+o.sender));
   const a=make('a','⬇','btn');a.href='/inbox/get?id='+o.id;row.append(n,a)}
  return row}).reverse();
 $('pin').replaceChildren(...(inbox.length?inbox:[make('p',T('Rien reçu pour le moment.'))]));
 $('hin').textContent=T('📥 Reçus')+(d.inbox.length?' ('+d.inbox.length+')':'');
 const peers=d.peers.map(p=>{const row=make('div',undefined,'row'),n=make('div',p.avatar+' '+p.name,'n'),note=make('small');n.append(note);
  const b=make('button',T('Envoyer'));b.onclick=()=>choose({to:p.id},note);row.append(n,b);return row});
 $('ppe').replaceChildren(...(peers.length?peers:[make('p',T('Aucun autre appareil connecté.'))]))}
async function poll(){
 let d;try{const r=await fetch('/api/poll?since='+since);if(!r.ok) return;d=await r.json()}catch(_){return}
 $('hub').hidden=false;
 if(!me){avatar=d.me.avatar;$('pseudo').value=d.me.pseudo;avatars(d.avatars)}
 me=d.me;$('hme').textContent=me.avatar+' '+(me.pseudo||T('Mon profil'));
 $('howner').textContent=T('PC :')+' '+d.owner.avatar+' '+d.owner.name;
 if(d.owner.photo&&!$('howner').querySelector('img')){const i=make('img');i.src='/owner.jpg';i.alt='';i.style.cssText='width:28px;height:28px;border-radius:50%;vertical-align:middle;margin-right:6px';$('howner').prepend(i)}
 for(const id of ['hme','hch']) $(id).hidden=d.guest;
 $('hpe').hidden=d.guest||d.access!=='write';$('hsc').hidden=!d.screen;if(!d.screen) $('psc').hidden=true;
 $('ctl').hidden=!d.control;
 for(const m of d.chat){since=m.n;const tag=m.private?'🔒 '+(m.mine?T('privé à')+' '+m.toname+' : ':T('privé')+' · '):'';
  const line=make('div',tag+(m.mine?'':m.avatar+' '+m.who+' : ')+m.text,m.mine?'mine':'');
  const copy=make('button','📋','soft copy');copy.title=T('Copier');
  copy.onclick=e=>{e.stopPropagation();navigator.clipboard?navigator.clipboard.writeText(m.text):prompt(T('Copier'),m.text)};
  line.append(copy);if(!m.mine) line.onclick=()=>reply(m);if(m.private) line.classList.add('dot');
  $('log').append(line);if(!m.mine&&known>=0&&$('pch').hidden) unread++}
 if(d.chat.length){$('log').scrollTop=1e9;if(unread) $('hch').textContent=T('💬 Discussion')+' ('+unread+')'}
 if(known>=0&&d.inbox.length>known){$('hin').classList.remove('soft');if(navigator.vibrate) navigator.vibrate(150)}
 known=d.inbox.length;lists(d)}
$('hin').addEventListener('click',()=>$('hin').classList.add('soft'));
async function say(){const t=$('say').value.trim();if(!t) return;const r=await post('/api/chat',{text:t,to:$('rcpt').value});
 $('cerr').textContent='';if(r.ok){$('say').value='';poll()}else $('cerr').textContent=T((await r.json()).error)}
$('sayb').onclick=say;$('say').onkeydown=e=>{if(e.key==='Enter') say()};
// écran du PC
let loading=false;
function frame(){if($('psc').hidden||loading) return;loading=true;const i=new Image();
 i.onload=()=>{$('scr').src=i.src;loading=false;setTimeout(frame,350)};
 i.onerror=()=>{loading=false;setTimeout(frame,2000)};i.src='/screen.jpg?'+Date.now()}
const input=data=>post('/api/input',data);
const at=e=>{const r=$('scr').getBoundingClientRect();return {x:(e.clientX-r.left)/r.width,y:(e.clientY-r.top)/r.height}};
let down=null;
$('scr').onpointerdown=e=>{if($('ctl').hidden) return;e.preventDefault();down={t:Date.now(),p:at(e)}};
$('scr').onpointerup=e=>{if(!down) return;const p=at(e),long=Date.now()-down.t>500;
 if(Math.hypot(p.x-down.p.x,p.y-down.p.y)>.03) input({type:'drag',...down.p,x2:p.x,y2:p.y});
 else input({type:long?'right':'click',...down.p});down=null};
$('scr').oncontextmenu=e=>e.preventDefault();
$('typeb').onclick=()=>{if($('type').value) input({type:'text',text:$('type').value});$('type').value=''};
for(const [label,key] of [['⏎','enter'],['⌫','backspace'],['⇥','tab'],['Échap','escape'],['←','left'],['↑','up'],['↓','down'],['→','right'],['▲','wheelup'],['▼','wheeldown']]){
 const b=make('button',label,'soft');b.onclick=()=>input({type:'key',key});$('keys').append(b)}
addEventListener('DOMContentLoaded',()=>{poll();setInterval(poll,2500)});
})();
</script>"""

LOGIN_PAGE = _HEAD + """
<style>h1{display:none}</style><form id="f"><div id="hello"><img src="/logo.png" alt=""><h2>Bienvenue sur XLink</h2>
<p>Entrez le mot de passe affiché sur le PC.</p></div>
<div class="bar"><input id="p" type="password" autocomplete="off" required autofocus class="grow">
<button>Entrer</button></div><div id="msg"></div></form>
<script>
async function login(pw){
 try{const r=await fetch('/api/login',{method:'POST',headers:{'X-XLink':'1'},body:pw});
  if(r.ok) location.reload(); else msg.textContent=T((await r.json()).error)}
 catch(_){msg.textContent=T('Serveur injoignable')}}
f.onsubmit=e=>{e.preventDefault();login(p.value)};
// QR code : le mot de passe est après « # », il n'apparaît donc pas dans l'adresse envoyée
if(location.hash.startsWith('#k=')){const k=decodeURIComponent(location.hash.slice(3));
 history.replaceState(null,'','/');login(k)}
</script></body></html>"""

APP_PAGE = _HEAD + HUB + """
<div id="crumb" class="bar"></div>
<div class="bar"><input id="q" class="grow" type="search" placeholder="Rechercher…">
<select id="sort"><option value="name">Nom</option><option value="size">Taille</option><option value="date">Date</option></select></div>
<div class="bar"><a class="btn" id="zip">⬇ Tout (ZIP)</a>
<button id="send" class="write">⬆ Envoyer</button><button id="mk" class="write soft">Nouveau dossier</button>
<button id="sendd" class="write soft">📁 Envoyer un dossier</button><input id="pickd" type="file" webkitdirectory hidden>
<button id="nb" class="soft">📝 Bloc-notes</button><button id="gv" class="soft">▦ Grille</button><input id="pick" type="file" multiple hidden></div>
<div id="notes" hidden><textarea id="note" maxlength="20000" placeholder="Texte ou lien à partager entre les appareils"></textarea>
<div class="bar"><button id="save" class="write">Enregistrer</button><button id="copy" class="soft">Copier</button></div></div>
<div id="drop" class="write">Glissez des fichiers ici</div>
<progress id="bar" max="100" hidden></progress><div id="msg"></div>
<button id="stop" class="soft" hidden>Annuler l'envoi</button><div id="list"></div>
<div id="sel" hidden><a class="btn" id="zsel"></a></div>
<div id="view" hidden></div>
<script>
let path='',max=0,canWrite=false,busy=false,items=[],shown=[],last='',noteV=-1,dirty=false,ctrl=null;
const picked=new Set(),enc=encodeURIComponent,$=id=>document.getElementById(id);
const size=b=>{const u=LANG==='en'?['B','KB','MB','GB','TB']:['o','Ko','Mo','Go','To'];let i=0;while(b>=1024&&i<4){b/=1024;i++}return (i?b.toFixed(1):b)+' '+u[i]};
function el(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
const ext=n=>n.slice(n.lastIndexOf('.')+1).toLowerCase();
const IMG=['jpg','jpeg','png','gif','webp','bmp'],VID=['mp4','webm'],AUD=['mp3','m4a','ogg','wav'],DOC=['pdf','txt','md','log','csv'];
const icon=i=>i.dir?'📁':IMG.includes(ext(i.name))?'🖼️':VID.includes(ext(i.name))?'🎬':AUD.includes(ext(i.name))?'🎵':'📄';
const post=(u,body,signal)=>fetch(u,{method:'POST',headers:{'X-XLink':'1'},body,signal});
function go(p){path=p;picked.clear();q.value='';last='';load()}
function zipLink(){return '/zip?path='+enc(path)+[...picked].map(n=>'&f='+enc(n)).join('')}
function selection(){sel.hidden=!picked.size;zsel.textContent=T('⬇ Télécharger la sélection')+' ('+picked.size+')';zsel.href=zipLink()}
const MEDIA=[...IMG,...VID,...AUD];
const urlOf=(route,name)=>route+'?path='+enc(path?path+'/'+name:name);
function preview(i){
 const url=urlOf('/view',i.name);
 if(DOC.includes(ext(i.name))) return window.open(url,'_blank','noopener');
 const all=shown.filter(x=>!x.dir&&MEDIA.includes(ext(x.name))),at=all.findIndex(x=>x.name===i.name);
 const tag=IMG.includes(ext(i.name))?'img':VID.includes(ext(i.name))?'video':'audio';
 const m=el(tag);m.src=url;if(tag!=='img'){m.controls=true;m.autoplay=true;m.playsInline=true}
 const x=el('button',T('Fermer'));x.onclick=closeView;
 const nav=el('div',undefined,'bar'),prev=el('button',T('‹ Précédent'),'soft'),next=el('button',T('Suivant ›'),'soft');
 prev.disabled=at<=0;next.disabled=at>=all.length-1;
 prev.onclick=()=>preview(all[at-1]);next.onclick=()=>preview(all[at+1]);
 nav.append(prev,x,next);view.replaceChildren(m,nav);view.hidden=false}
function closeView(){view.hidden=true;view.replaceChildren()}
function render(){
 crumb.replaceChildren();const parts=path?path.split('/'):[];
 [T('Accueil'),...parts].forEach((n,k)=>{const b=el('button',n,'soft');b.onclick=()=>go(parts.slice(0,k).join('/'));crumb.append(b)});
 const s=sort.value,f=q.value.toLowerCase();
 shown=items.filter(i=>i.name.toLowerCase().includes(f)).sort((a,b)=>
   (b.dir-a.dir)||(s==='size'?b.size-a.size:s==='date'?b.time-a.time:a.name.localeCompare(b.name)));
 list.replaceChildren();
 for(const i of shown){
  const p=path?path+'/'+i.name:i.name,row=el('div',undefined,'row'),c=el('input');c.type='checkbox';c.checked=picked.has(i.name);
  c.onchange=()=>{c.checked?picked.add(i.name):picked.delete(i.name);selection()};
  const n=el('div',i.name,'n'),e=ext(i.name),see=!i.dir&&[...IMG,...VID,...AUD,...DOC].includes(e);
  if(!i.dir) n.append(el('small',size(i.size)+(see?' · '+T('toucher pour ouvrir'):'')));
  if(i.dir) n.onclick=()=>go(p); else if(see) n.onclick=()=>preview(i);
  let pic=el('span',icon(i),'ico');
  if(!i.dir&&IMG.includes(e)){const im=el('img',undefined,'ico');im.loading='lazy';im.alt='';
   im.src=urlOf('/thumb',i.name)+'&v='+i.time;const fallback=pic;im.onerror=()=>im.replaceWith(fallback);
   im.onclick=()=>preview(i);pic=im}
  const a=el(i.dir?'button':'a',i.dir?T('Ouvrir'):'⬇','btn');
  if(i.dir) a.onclick=()=>go(p); else a.href='/download?path='+enc(p);
  row.append(c,pic,n,a);list.append(row)}
 if(!shown.length) list.append(el('p',T(items.length?'Aucun résultat.':'Dossier vide.')));
 zip.href='/zip?path='+enc(path);selection()}
async function loadNote(){
 const d=await (await fetch('/api/note')).json();noteV=d.v;
 if(!dirty) note.value=d.text;
 if(d.text&&notes.hidden) nb.textContent=T('📝 Bloc-notes •')}
async function load(){
 const asked=path;
 try{const r=await fetch('/api/list?path='+enc(asked));
  if(asked!==path) return;
  if(r.status===401||r.status===403) return location.reload();
  if(r.status===404&&path) return go('');
  const d=await r.json();max=d.max;canWrite=d.upload;showLeft(d.left);
  document.querySelectorAll('.write').forEach(e=>e.hidden=!canWrite);note.readOnly=!canWrite;
  if(d.note!==noteV) await loadNote();
  const sig=asked+JSON.stringify(d.items);if(sig===last) return;last=sig;items=d.items;
  for(const n of [...picked]) if(!items.some(i=>i.name===n)) picked.delete(n);
  render();
 }catch(_){msg.textContent=T('Connexion perdue : le partage est peut-être arrêté.');last=''}}
async function upload(files){
 if(busy||!canWrite||!files.length) return;
 busy=true;const dir=path;send.disabled=sendd.disabled=true;bar.hidden=false;
 ctrl=new AbortController();stop.hidden=false;const t0=Date.now();let sent=0;
 try{for(let k=0;k<files.length;k++){const f=files[k];
  if(f.size>max) throw new Error(f.name+' '+T('dépasse la limite de')+' '+size(max));
  const rel=(f.webkitRelativePath||'').split('/').slice(0,-1).join('/');
  await sendFile(f,{dir,rel},ctrl.signal,(off,n,info)=>{
   if(info){msg.textContent=info;return}
   sent+=n;const pc=f.size?Math.round(off*100/f.size):100;bar.value=pc;
   const speed=sent/Math.max(1,(Date.now()-t0)/1000);
   msg.textContent=`(${k+1}/${files.length}) ${f.name} : ${pc} % · ${size(speed)}/s`})}
  msg.textContent=T('Envoi terminé ✔');
 }catch(e){msg.textContent=T('Échec : ')+e.message}
 busy=false;send.disabled=sendd.disabled=false;bar.hidden=true;stop.hidden=true;pick.value=pickd.value='';last='';load()}
stop.onclick=()=>ctrl&&ctrl.abort();
document.onkeydown=e=>{if(e.key==='Escape') closeView()};
send.onclick=()=>pick.click();pick.onchange=()=>upload([...pick.files]);
sendd.onclick=()=>pickd.click();pickd.onchange=()=>upload([...pickd.files]);
document.ondragover=e=>e.preventDefault();
document.ondrop=e=>{e.preventDefault();upload([...e.dataTransfer.files])};
mk.onclick=async()=>{const n=prompt(T('Nom du nouveau dossier'));if(!n)return;
 const r=await post('/api/mkdir?dir='+enc(path)+'&name='+enc(n));if(!r.ok) msg.textContent=T((await r.json()).error);load()};
nb.onclick=()=>{notes.hidden=!notes.hidden;nb.textContent=T('📝 Bloc-notes')};
note.oninput=()=>dirty=true;
save.onclick=async()=>{const r=await post('/api/note',note.value);
 if(r.ok){dirty=false;msg.textContent=T('Bloc-notes enregistré ✔')}else msg.textContent=T((await r.json()).error)};
$('copy').onclick=()=>{note.select();if(navigator.clipboard) navigator.clipboard.writeText(note.value);else document.execCommand('copy');msg.textContent=T('Copié')};
q.oninput=render;sort.onchange=render;
function grid(on){list.classList.toggle('grid',on);gv.textContent=T(on?'☰ Liste':'▦ Grille');try{localStorage.setItem('grid',on?'1':'')}catch(_){}}
gv.onclick=()=>grid(!list.classList.contains('grid'));
document.addEventListener('DOMContentLoaded',()=>{try{grid(!!localStorage.getItem('grid'))}catch(_){}});
window.onbeforeunload=()=>busy?true:undefined;
load();setInterval(load,4000);
</script></body></html>"""


DROP_PAGE = _HEAD + HUB + """
<p>Déposez vos fichiers ici. Ils seront envoyés au PC.</p>
<button id="send">⬆ Choisir des fichiers</button><input id="pick" type="file" multiple hidden>
<progress id="bar" max="100" hidden></progress><div id="msg"></div>
<script>
let busy=false;
async function state(){const r=await fetch('/api/state');if(r.status===401) return location.reload();
 const d=await r.json();if(d.access!=='drop') location.reload();showLeft(d.left);return d}
async function upload(files){
 if(busy||!files.length) return;
 busy=true;send.disabled=true;bar.hidden=false;
 try{const {max}=await state();
  for(let k=0;k<files.length;k++){const f=files[k];
   if(f.size>max) throw new Error(f.name+' '+T('est trop volumineux'));
   await sendFile(f,{},null,(off,n,info)=>{bar.value=f.size?off*100/f.size:100;
    msg.textContent=info||`(${k+1}/${files.length}) ${f.name}`})}
  msg.textContent=T('Bien reçu ✔')+' ('+files.length+')';
 }catch(e){msg.textContent=T('Échec : ')+e.message}
 busy=false;send.disabled=false;bar.hidden=true;pick.value=''}
send.onclick=()=>pick.click();pick.onchange=()=>upload([...pick.files]);
document.ondragover=e=>e.preventDefault();
document.ondrop=e=>{e.preventDefault();upload([...e.dataTransfer.files])};
window.onbeforeunload=()=>busy?true:undefined;
setInterval(()=>state().catch(()=>{}),5000);
</script></body></html>"""

WAIT_PAGE = _HEAD + """
<p id="msg">⏳ En attente d'acceptation sur le PC…</p>
<script>
setInterval(async()=>{try{const s=(await (await fetch('/api/wait')).json()).status;
 if(s==='ok') location.reload(); if(s==='refused') msg.textContent=T('Accès refusé ou session terminée.')}
 catch(_){msg.textContent=T('Le partage est arrêté.')}},2000);
</script></body></html>"""

BLOCKED_PAGE = _HEAD + """<p>Accès refusé par le propriétaire du partage.</p>
<script>setInterval(()=>location.reload(),5000)</script></body></html>"""
