const $=s=>document.querySelector(s), el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}, tl=(t,c,x)=>el(t,c,T(x));
let chat=null,files=[],tab='image',picked=[],ver=-1,jobs=[],jobKey='',items=[],wasRunning=false,uploading=0,ready=true,people=[];
const url=(k,f)=>`/${k}?f=${encodeURIComponent(f)}`;
async function api(p,b){const r=await fetch(p,b===undefined?{}:{method:'POST',headers:{'X-Studio':'1'},body:b instanceof Blob?b:JSON.stringify(b)});const d=await r.json();if(!r.ok)throw Error(T(d.error||'Нещо се обърка.'));return d}
function note(t){const e=el('div','err',t);$('#log').append(e);down(true)}
function down(force){const l=$('#log');if(force||l.scrollHeight-l.scrollTop-l.clientHeight<220)l.scrollTop=l.scrollHeight}

// small safe markdown: only builds elements, never inserts HTML
function inline(p,t){t.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/).forEach(x=>{if(/^\*[^*]+\*$/.test(x))p.append(el('em','',x.slice(1,-1)));else if(/^\*\*.+\*\*$/.test(x))p.append(el('strong','',x.slice(2,-2)));else if(/^`.+`$/.test(x))p.append(el('code','',x.slice(1,-1)));else p.append(x)})}
function md(box,t){
  t.split(/(```[\s\S]*?(?:```|$))/).forEach(b=>{
    if(b.startsWith('```')){const pre=el('pre','',b.replace(/^```[^\n]*\n?/,'').replace(/```$/,''));box.append(pre);return}
    let list=null,p=null;
    b.split('\n').forEach(l=>{
      let m;
      if(!l.trim()){list=p=null;return}
      if(m=l.match(/^#{1,4} (.+)/)){list=p=null;const h=el('h3');inline(h,m[1]);box.append(h);return}
      if(m=l.match(/^\s*(?:([-*•])|(\d+)[.)]) (.+)/)){p=null;const k=m[2]?'OL':'UL';if(!list||list.tagName!==k){list=el(k);if(m[2])list.start=+m[2];box.append(list)}const li=el('li');inline(li,m[3]);list.append(li);return}
      list=null;if(p)p.append(el('br'));else{p=el('p');box.append(p)}inline(p,l)})})}

// a finished endless clip gets a button that makes a GIF, on the screen and in the conversation
const loops=new Map(),gifs=new Map();
async function gifButton(f){
  if(!/^job\d+\//.test(f))return null;
  if(!loops.has(f))loops.set(f,api('/api/loop?f='+encodeURIComponent(f)).then(r=>r.loop,()=>{loops.delete(f);return false}));
  if(!await loops.get(f))return null;
  const b=tl('button','main gif','Направи GIF');b.dataset.gif=f;
  const say=()=>{const g=gifs.get(f);document.querySelectorAll('.gif').forEach(x=>{if(x.dataset.gif===f)paint(x,g)});paint(b,g)};
  const paint=(x,g)=>{x.disabled=g==='busy';x.textContent=g==='busy'?T('Правя GIF…'):g?T('Покажи GIF')+' · '+g+' MB':T('Направи GIF')};
  paint(b,gifs.get(f));
  b.onclick=async()=>{gifs.set(f,'busy');say();try{gifs.set(f,(await api('/api/gif',{f})).mb)}catch(x){gifs.delete(f);note(x.message)}say()};
  return b}
function media(f){const b=el('button','shot'),i=el('img');b.dataset.file=f;b.setAttribute('aria-label',T('Отвори ')+f);i.src=url('thumb',f);i.alt='';i.onload=()=>{b.classList.toggle('tall',i.naturalHeight>i.naturalWidth);down()};b.append(i);if(f.endsWith('.mp4')){b.classList.add('vid');gifButton(f).then(g=>{if(g&&b.parentNode&&!b.parentNode.closest('dialog')){b.after(g);down()}})}b.onclick=()=>show(f,true);return b}
function jobText(j){return j.kind==='film'?'Сглобявам филма…':j.state==='waiting'?(j.kind==='video'?'Клипът чака видеокартата.':'Снимката чака видеокартата.'):j.kind==='video'?(j.magi?T(j.tidy?'Чистя звука на клипа с MiniMax H3. Картината е готова. Отнема около {m} минути.':j.clean?'Refiner изчиства лицата и уголемява клипа до 1080p. Отнема около {m} минути.':'Правя клип от {s} секунди с MAGI-2. Отнема около {m} минути.',{s:j.sec,m:j.min}):j.mp!==1&&!j.best?T('Правя клипа на {mp} мегапиксела.',{mp:j.mp}):j.best?'Правя клипа с 50 стъпки. Често отнема над 20 минути.':j.ultra?'Правя клипа с 2 стъпки. Отнема около 4 минути.':'Правя клипа. Отнема около 6 минути.'):'Правя снимката. Отнема около минута.'}
function waitRow(j){const w=el('div','wait'),on=j.state==='sent'&&jobs.find(x=>x.state==='sent')===j;if(on)w.dataset.run=1;const s=tl('span','',jobText(j));if(on)s.append(el('small','step'),el('i','bar'));w.append(el('div',j.state==='sent'?'spin':'dot'),s);const b=tl('button','','Откажи');b.onclick=()=>api('/api/cancel',{job:j.id}).then(tick,e=>note(e.message));w.append(b);return w}
function fillJob(box){
  const list=jobs.filter(j=>j.job===+box.dataset.job),key=JSON.stringify(list.map(j=>[j.id,j.state,j.files]));
  if(box.dataset.key===key)return;box.dataset.key=key;box.replaceChildren();
  const pics=el('div','pics');
  list.forEach(j=>{if(j.state==='done')j.files.forEach(f=>pics.append(media(f)));
    else if(j.state==='failed')box.append(el('div','err',T('Не стана: ')+(j.error||T('ComfyUI спря задачата.'))));
    else if(j.state==='cancelled')box.append(tl('div','status','Отказано.'));else box.append(waitRow(j))});
  if(pics.children.length)box.prepend(pics);if(box.classList.contains('scene')&&list[0]){box.dataset.state=list[0].state;box.prepend(el('b','num',list[0].scene||''))}down()}

function draw(c){
  const log=$('#log');log.replaceChildren();
  if(fxChat&&!chat)return drawFx(log);
  if(pcChat&&!chat)return drawPc(log);
  if(!c||!c.messages.length){
    document.body.classList.add('home');const h=el('div','hello');idle();if(inst){h.className='hello inst';h.append(el('b','pct'),el('p','what'),el('p','more'),el('button','stop_',T('Спри')));h.querySelector('.stop_').onclick=()=>api('/api/setup/stop',{});log.append(h);fillInst();return}
    if(!ready){const w=el('div','tongues');[['en','English'],['bg','Български'],['ru','Русский']].forEach(([k,n])=>{const b=el('button',k===lang?'on':'',n);b.type='button';b.setAttribute('aria-pressed',k===lang);b.onclick=()=>api('/api/settings',{lang:k}).then(load).then(refresh,x=>note(x.message));w.append(b)});h.append(w);h.append(tl('p','','Преди първата снимка трябва да се инсталират няколко части. Програмата прави всичко сама.'));const g=tl('button','main','Инсталирай');g.onclick=()=>openSet('setup');h.append(g);log.append(h);return}
    const [p,q]=people,go=t=>{$('#text').value=t;grow();$('#text').focus()},put=(k,b)=>{b.dataset.k=k;b.style.setProperty('--pic',`url(/ui/key_${k}.webp)`);b.onmouseenter=b.onfocus=()=>{h.querySelectorAll('.idea').forEach(x=>x.classList.toggle('on',x===b));if(PICS.includes(look))rest(k)}};
    [['photo','Снимка',p?T('Направи снимка на {a} в дъжда, нощем, като истинска снимка',{a:p}):T('Направи снимка на стар фар в буря')],
     ['clip','Клип',q?T('Направи клип, в който {a} и {b} си говорят на покрив над града',{a:p,b:q}):p?T('Направи клип, в който {a} гледа града от покрив',{a:p}):T('Направи клип с кораб, който влиза в пристанище призори')],
     ['film','Филм',p?T('Измисли и направи филм от 4 сцени за {a}',{a:q?p+T(' и ')+q:p}):T('Измисли и направи филм от 3 сцени за последния пазач на фара')],
     ['short','Шортс',p?T('Измисли и направи смешен шортс с {a}',{a:q?p+T(' и ')+q:p}):T('Измисли и направи смешен шортс с котка и робот')],
     ['wild','Изненада',T('Изненадай ме: измисли сам нещо красиво и неочаквано и го направи като клип.')]].forEach(([i,k,t])=>{const b=el('button','idea'+(i==='film'?' on':''));put(i,b);const n=tl('b','',k);n.dataset.n=n.textContent;b.append(n,el('span','',t));b.onclick=()=>go(t);h.append(b)});
    {const b=el('button','idea');put('title',b);const n=tl('b','','Ефекти');n.dataset.n=n.textContent;b.append(n,tl('span','','Огън, мълнии, 3D предмети, заглавия, графики и надписи'));b.onclick=()=>openFx();h.append(b)}
    {const b=el('button','idea');put('pc',b);b.style.setProperty('--pic','url(/ui/hero.webp)');const n=tl('b','','Компютър');n.dataset.n=n.textContent;b.append(n,tl('span','','Отваря програми и сайтове, цъка и пише вместо теб'));b.onclick=()=>openPc();h.append(b)}
    {const b=el('button','idea');put('cast',b);const n=tl('b','','Герои');n.dataset.n=n.textContent;b.append(n,tl('span','',p?'Виж и промени своите герои':'Добави свой герой'));b.onclick=()=>openSet('cast_');h.append(b)}
    log.append(h);return}
  document.body.classList.remove('home');
  const lastA=c.messages.findLastIndex(m=>m.role==='assistant'&&m.content),lastU=c.messages.findLastIndex(m=>m.role==='user'),hide=veil();
  if(hide){reading.base='';reading.breaks=[];c.messages.slice(lastU+1).forEach(m=>{if(m.role==='assistant'&&m.content){reading.base+=m.content;reading.breaks.push(reading.base.length)}})}
  c.messages.forEach((m,n)=>{
    if(m.role==='user'){const e=el('div','msg user');e.append(tl('b','cue','Режисьор'));if(m.files){const a=el('div','att');m.files.forEach(f=>{const i=el('img');i.src=url('thumb',f);i.alt=T('Пратена снимка');i.onclick=()=>show(f);a.append(i)});e.append(a)}(m.songs||[]).forEach(n=>e.append(el('div','tune','♪ '+tune(n))));e.append(m.content);log.append(e)}
    else if(m.role==='assistant'&&m.content){if(hide&&n>lastU)return;const e=el('div','msg');e.append(tl('b','cue','Студио'));md(e,m.content);const a=el('div','acts'),k=tl('button','','Копирай');k.onclick=async()=>{await navigator.clipboard.writeText(m.content);k.textContent=T('Копирано')};a.append(k);(m.fix||[]).forEach(f=>{const r=tl('button','',f.scene?'Направи пак сцена':'Направи пак');if(f.scene)r.append(' '+f.scene);r.onclick=()=>{r.disabled=true;api('/api/remake',{job:f.job}).then(tick,x=>{r.disabled=false;note(x.message)})};a.append(r)});if(n===lastA&&n===c.messages.length-1){const g=tl('button','','Отговори пак');g.onclick=()=>api('/api/again',{id:chat}).then(async()=>{ver=-1;wasRunning=true;speakTurn(chat);draw(await api('/api/chat?id='+chat));tick()},x=>note(x.message));a.append(g);const d=tl('button','','Запази разговора');d.onclick=()=>{const u=URL.createObjectURL(new Blob([c.messages.filter(x=>x.content&&(x.role==='user'||x.role==='assistant')).map(x=>(x.role==='user'?'> '+x.content.replace(/\n/g,'\n> '):x.content)).join('\n\n')],{type:'text/markdown'})),l=el('a');l.href=u;l.download=c.title.replace(/[^\p{L}\p{N} _-]/gu,'').trim()+'.md';l.click();setTimeout(()=>URL.revokeObjectURL(u),5000)};a.append(d)}e.append(a);log.append(e);if(m.job){const b=el('div','job');b.dataset.job=m.job;log.append(b);fillJob(b)}}
    else if(m.role==='tool'&&m.job){const b=el('div','job'),j=jobs.find(x=>x.job===m.job);b.dataset.job=m.job;if(j&&j.film){let r=[...log.querySelectorAll('.reel')].reverse().find(x=>x.dataset.film===j.film);if(!r){r=el('section','reel');r.dataset.film=j.film;r.append(el('h4','',j.film),el('div','frames'));log.append(r)}b.classList.add('scene');r.querySelector('.frames').append(b)}else log.append(b);fillJob(b)}
    else if(m.role==='tool'&&m.pics&&m.pics.length){const b=el('div','job'),p=el('div','pics found');m.pics.forEach((f,i)=>{const s=media(f);s.append(el('b','no',i+1));p.append(s)});b.append(p);log.append(b)}
    else if(m.role==='tool'&&m.film){const b=el('div','job film');b.dataset.film=m.film;log.append(b);film(b)}});
  follow();down(true)}
function film(b){if(b.dataset.ok)return;if(items.some(i=>i.file===b.dataset.film)){b.dataset.ok=1;b.replaceChildren(media(b.dataset.film))}else if(!b.children.length){const w=el('div','wait');w.append(el('div','spin'),tl('span','','Сглобявам филма…'));b.append(w)}}

async function chats(){
  const w=$('#find').value.trim(),l=await api(w?'/api/search?q='+encodeURIComponent(w):'/api/chats'),box=$('#chats');box.replaceChildren();
  l.forEach(c=>{const r=el('div','chat'+(c.id===chat?' on':'')),t=el('button','t',c.title),x=el('button','x','×');t.title=c.title;x.title=T('Изтрий разговора');x.setAttribute('aria-label',x.title);const n=el('button','x','✎');n.title=T('Преименувай разговора');n.setAttribute('aria-label',n.title);n.onclick=async()=>{const v=prompt(T('Ново име на разговора'),c.title);if(v){await api('/api/rename',{id:c.id,title:v});chats()}};
    t.onclick=()=>open_(c.id);x.onclick=async()=>{if(confirm(T('Да изтрия ли този разговор? Снимките и клиповете остават.'))){try{await api('/api/delete',{id:c.id});if(c.id===chat)chat=null,draw(null);chats()}catch(e){note(e.message)}}};r.append(t,n,x);box.append(r)});return l}
async function open_(id){if(look!=='classic')$('#side').close();idle();chat=id;ver=-1;live=null;const c=await api('/api/chat?id='+id);if(chat!==id)return;draw(c);chats();tick()}
let live=null;
async function tick(){
  let s;try{s=await api('/api/state?chat='+(chat||''))}catch(e){lamp('#lamp-model','','Програмата е спряла. Отвори я пак.');return}
  jobs=s.jobs;const k=JSON.stringify(jobs.map(j=>[j.id,j.state]));
  if(k!==jobKey){jobKey=k;now();loadGrid()}
  document.querySelectorAll('.job[data-job]').forEach(fillJob);
  const pend=[...document.querySelectorAll('.film:not([data-ok])')];if(pend.length){await loadGrid();pend.forEach(film)}
  follow();
  installing(s.setup);const g=s.progress;if(!inst)blade(g);document.querySelectorAll('.wait[data-run]').forEach(w=>{const t=w.querySelector('.step'),b=w.querySelector('.bar'),n=g?g[0]:0,m=g?g[1]:0;t.textContent=!g?'':!m?T('Подготвям сцената…'):n<m?T('Стъпка {a} от {b}',{a:n+1,b:m}):T('Довършвам картината и звука…');b.style.setProperty('--p',m?Math.max(4,n/m*100)+'%':'2%')});
  const busy=jobs.some(j=>j.state==='sent');
  lamp('#lamp-model',s.model==='ready'?'good':s.model==='loading'?'work':'',s.foreign?'Друг модел държи видеокартата':s.model==='ready'?'Моделът е готов':s.model==='loading'?'Моделът се зарежда':busy?'Моделът почива':'Моделът се пуска, като пишеш');
  if(s.ready!==ready){ready=s.ready;if(!chat)draw(null)}
  lamp('#lamp-comfy',busy||s.starting||s.setup?'work':s.comfy?'good':'',s.setup?'Инсталирам…':!s.ready?'Липсват части':busy?'Студиото работи':s.starting?'Студиото се пуска':s.comfy?'Студиото е готово':'Студиото се пуска само');
  const t=s.turn;
  if(t&&t.version!==ver){const first=ver===-1;ver=t.version;if(!first||t.running){const id=chat,c=await api('/api/chat?id='+id);if(id!==chat)return;draw(c);live=null}if(!t.running&&!first)chats()}
  if(t&&(t.running||veil())){const hid=veil();if(hid)heardSoFar(t);
    if(!live||!live.isConnected){live=el('div');$('#log').append(live)}
    const key=(hid?'voice':t.text)+'|'+t.status+'|'+(t.ask?t.ask.id:'');if(live.dataset.k!==key){live.dataset.k=key;live.replaceChildren();live.said=null;if(t.text&&!hid){const m=el('div','msg');m.append(tl('b','cue','Студио'));md(m,t.text);live.append(m)}if(t.status){const w=el('div','status');w.append(el('div','spin'),tl('span','',t.status));live.append(w)}if(t.ask)live.append(question(t.ask));down()}if(hid)spoken()
  }else if(live){live.remove();live=null}
  if(t&&t.error&&!t.running&&!$('#log .err.turn')){const e=el('div','err turn',T('Не успях да отговоря: ')+T(t.error));$('#log').append(e);down()}
  holding=!!(t&&t.running&&t.hold);const run=!!(t&&t.running);$('#stop').hidden=!run;$('#send').hidden=run;const over=wasRunning&&!run&&t;wasRunning=run;if(over)answered(chat,t.error).catch(()=>{})}
function blade(g){const b=document.body,n=g?g[0]:0,m=g?g[1]:0;b.classList.toggle('busy',!!g);b.style.setProperty('--done',m?Math.min(1,(n+.35)/m):.03);$('#busy').textContent=!g?'':!m?T('Подготвям сцената…'):n<m?T('Стъпка {a} от {b}',{a:n+1,b:m}):T('Довършвам картината и звука…')}
let inst=null;
const STEP={look:'Проверявам компютъра…',download:'Свалям: {p}',retry:'Връзката прекъсна. Свързвам се пак…',check:'Проверявам файла: {p}',unpack:'Разархивирам: {p}',packages:'Поправям Python пакетите',test:'Изпробвам: {p}','':'Подготвям'};
function clock(n){const m=Math.max(1,Math.round(n/60)),h=Math.floor(m/60);return h?T('около {h} ч {m} мин',{h,m:m%60}):T('около {m} мин',{m})}
function installing(s){const was=!!inst;inst=s||null;const b=document.body;
  if(s){if(!was){chat=null;live=null;b.dataset.look='sword';b.classList.add('setup');draw(null)}else fillInst()}
  else if(was){document.title='NoiraDEVIL Studio';b.classList.remove('setup','busy');b.style.removeProperty('--done');setLook(look);draw(null);openSet('setup')}}
function fillInst(){const s=inst,h=$('.inst');if(!s||!h)return;const b=document.body;b.classList.add('busy');b.style.setProperty('--done',Math.max(.02,s.percent/100));
  h.querySelector('.pct').textContent=s.percent+'%';h.querySelector('.what').textContent=T(STEP[s.step]??STEP[''],{p:T(s.part||'')});
  const m=[];if(s.all)m.push(T('{a} от {b} GB',{a:s.got.toFixed(1),b:s.all.toFixed(1)}));if(s.speed)m.push(s.speed.toFixed(s.speed<10?1:0)+' MB/s');if(s.left)m.push(T('остава')+' '+clock(s.left));
  h.querySelector('.more').textContent=m.join(' · ');document.title=s.percent+'% · NoiraDEVIL Studio'}
function lamp(q,c,t){const l=$(q);l.className='lamp '+c;l.querySelector('span').textContent=T(t)}
function question(q){const b=el('div','ask'),r=el('div','line'),go=(ok,always)=>()=>{b.remove();api('/api/answer',{id:chat,ask:q.id,ok,always})};b.append(el('b','',T('Моделът иска да използва ')+q.name.replace('__',': ')),el('pre','',q.args));if(q.name==='add_character')b.append(tl('p','','Разреши само ако героят е измислен и пълнолетен.'));[['Разреши',true,false,'main'],...(q.name==='add_character'?[]:[['Винаги разрешавай',true,true]]),['Не',false,false]].forEach(([t,o,a,c])=>{const x=tl('button',c||'',t);x.onclick=go(o,a);r.append(x)});b.append(r);return b}
function now(){const b=$('#now');b.replaceChildren();jobs.filter(j=>j.state==='waiting'||j.state==='sent').forEach(j=>b.append(waitRow(j)))}

async function loadGrid(){items=await api('/api/gallery');grid()}
function grid(){
  const g=$('#grid');g.replaceChildren();const l=items.filter(i=>i.kind===tab);
  if(!l.length)g.append(tl('div','none',{image:'Още няма снимки.',video:'Още няма клипове.',film:'Избери клипове и ги сглоби във филм.'}[tab]));
  l.forEach(i=>{const c=el('button','cell'),m=el('img');m.src=url('thumb',i.file);m.alt='';m.loading='lazy';c.append(m);c.setAttribute('aria-label',T('Отвори ')+i.file);
    if(tab==='video'){const n=picked.indexOf(i.file);if(n>=0){c.classList.add('pickd');c.append(el('b','',n+1))}c.append(el('em','',i.file.split('/')[0].replace('job',T('№ '))))}
    c.dataset.file=i.file;c.onclick=()=>show(i.file,true);g.append(c)});mark();
  $('#join').hidden=!(tab==='video'&&picked.length>1)}
let seen='',onScreen='',fxChat=false;
const LOOKS=[['sword','Меч'],['game','Игра'],['manga','Манга'],['cinema','Кино'],['casino','Казино'],['tape','Касета'],['anime','Аниме'],['script','Сценарий'],['classic','Обикновен']],PICS=['sword','game','anime'];
const asked=new URLSearchParams(location.search).get('look');if(LOOKS.some(l=>l[0]===asked))localStorage.look=asked;
let look=LOOKS.some(l=>l[0]===localStorage.look)?localStorage.look:'sword';
const nameOf=f=>f.startsWith('films/')?f.slice(6,-4).replace(/ \d{4}-\d\d-\d\d \d+$/,''):'';
function rest(k){if(k==='pc')k='';const src='/ui/'+(look==='casino'?'casino_table':k?(look==='anime'?'anime_':'key_')+k:'hero')+'.webp',o=$('#screen .rest');if(o&&o.getAttribute('src')===src)return;const i=el('img','rest');i.alt='';i.src=src;$('#screen').replaceChildren(i)}
function idle(){seen=onScreen='';if(look==='classic'||look==='tape')$('#screen').replaceChildren();document.body.classList.remove('watch');$('#acts').replaceChildren();const f=look==='cinema'&&items.find(x=>x.kind==='film');$('#name').textContent=f?nameOf(f.file):'';
  if(f){const v=el('video','rest');v.muted=v.loop=v.autoplay=v.playsInline=true;v.poster=url('thumb',f.file);v.src=url('media',f.file);$('#screen').replaceChildren(v)}else if(look!=='classic'&&look!=='tape')rest(PICS.includes(look)?'film':'');mark()}
function setLook(k){look=localStorage.look=k;document.body.dataset.look=k;document.body.classList.remove('arch');$('#look').value=k;$('#screen').dataset.say=T('Какъв филм ще правим днес?');const side=$('#side');if(k==='classic'){if(!side.open)side.show()}else if(side.open)side.close();if(!onScreen||k==='classic')idle();follow()}
$('#tongue').onchange=e=>api('/api/settings',{lang:e.target.value}).then(load).then(refresh,x=>{note(x.message);$('#tongue').value=lang});
$('#look').onchange=e=>setLook(e.target.value);
$('#arch').onclick=()=>document.body.classList.toggle('arch');
$('#back').onclick=()=>{idle();document.body.classList.remove('arch')};
function mark(){document.querySelectorAll('[data-file]').forEach(b=>b.classList.toggle('on',b.dataset.file===onScreen))}
// the newest finished work of this conversation goes on the screen by itself, unless something is playing there
function follow(){if(look==='classic')return;const m=[...document.querySelectorAll('#log [data-file]')].pop(),v=$('#screen video');if(m&&m.dataset.file!==seen&&!(v&&!v.paused&&!v.ended)){seen=m.dataset.file;show(seen)}}
function show(f,play){
  onScreen=f;$('#name').textContent=nameOf(f);document.body.classList.add('watch');document.body.classList.remove('arch');const a=$('#acts'),vid=f.endsWith('.mp4'),m=el(vid?'video':'img');a.replaceChildren();
  if(vid){m.controls=true;m.preload='metadata';m.poster=url('thumb',f);m.autoplay=!!play}else{m.alt='';m.title=T('На цял екран');m.onclick=()=>document.fullscreenElement?document.exitFullscreen():m.requestFullscreen()}
  m.src=url('media',f);$('#screen').replaceChildren(m);
  const add=(t,fn,c)=>{const b=tl('button',c||'',t);b.onclick=fn;a.append(b)};
  const say=t=>{$('#text').value=t;grow();$('#text').focus();$('#text').setSelectionRange(t.length,t.length)};
  if(vid&&/^job\d+\//.test(f)){const n=picked.indexOf(f);add(n<0?'Избери за филм':'Махни от филма',()=>{n<0?picked.push(f):picked.splice(n,1);setTab('video');show(f)},n<0?'main':'')}
  if(!vid){add('Направи клип от снимката',()=>say(T('Направи клип, който започва от снимката {f}: ',{f})),'main');add('Запази като герой',()=>openSet('cast_',{file:f}))}
  if(vid)add('Ефекти',()=>openFx(f));
  if(vid)gifButton(f).then(b=>{if(!b||onScreen!==f)return;m.loop=true;a.prepend(b)});
  if(!f.startsWith('films/'))add('Провери за дефекти',()=>say(T('Погледни {f} и ми кажи има ли дефекти.',{f})));mark()}
$('#menu').onclick=()=>{$('#side').showModal();chats()};$('#side').onclick=e=>{if(e.target===$('#side'))$('#side').close()};
function setTab(k){tab=k;document.querySelectorAll('#tabs [data-k]').forEach(b=>b.classList.toggle('on',b.dataset.k===k));grid()}
$('#tabs').onclick=e=>{if(e.target.dataset.k)setTab(e.target.dataset.k)};
$('#folder').onclick=()=>api('/api/folder',{kind:tab});
$('#join').onclick=async()=>{const title=prompt(T('Как да се казва филмът?'),T('Моят филм'));if(!title)return;const n=items.filter(i=>i.kind==='film').length;
  try{await api('/api/join',{jobs:picked.map(f=>+f.match(/\d+/)[0]),title});picked=[];setTab('film');$('#grid').prepend(tl('div','none','Сглобявам филма…'));for(let i=0;i<60;i++){await new Promise(r=>setTimeout(r,2000));const l=await api('/api/gallery');if(l.filter(x=>x.kind==='film').length>n){items=l;break}}grid()}catch(e){note(e.message)}};
$('#new').onclick=()=>{fxChat=pcChat=false;chat=null;ver=-1;live=null;draw(null);chats();$('#text').focus()};

function grow(){const t=$('#text');t.style.height='auto';t.style.height=t.scrollHeight+'px'}
$('#text').oninput=grow;
$('#text').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('#form').requestSubmit()}};
async function add(list){for(const f of list){if(/\.safetensors$/i.test(f.name)){await addLora(f);continue}const au=f.type.startsWith('audio/')||/\.(mp3|wav|flac|m4a|ogg|opus|aac)$/i.test(f.name);if(!au&&!f.type.startsWith('image/'))continue;uploading++;if(au)note(T('Отварям песента…'));try{files.push((await api(au?'/api/song?name='+encodeURIComponent(f.name):'/api/upload',f)).file)}catch(e){note(e.message)}uploading--;shelf()}}
const tune=n=>n.replace(/_[0-9a-f]{4}$/,'').replace(/-/g,' ');
function shelf(){const b=$('#files');b.replaceChildren();files.forEach((f,n)=>{const s=f.startsWith('song:'),d=el('div',s?'tune':''),i=s?el('span','','♪ '+tune(f.slice(5))):el('img'),x=el('button','','×');if(!s){i.src=url('thumb',f);i.alt=''}x.type='button';x.setAttribute('aria-label',T('Махни снимката'));x.onclick=()=>{files.splice(n,1);shelf()};d.append(i,x);b.append(d)})}
$('#attach').onclick=()=>$('#pick').click();$('#pick').onchange=e=>{add([...e.target.files]);e.target.value=''};
document.onpaste=e=>{const l=[...e.clipboardData.files];if(l.length){e.preventDefault();add(l)}};
let drags=0;
document.ondragenter=e=>{e.preventDefault();if(e.dataTransfer.types.includes('Files')){drags++;$('#drop').hidden=false}};
document.ondragleave=()=>{if(--drags<=0){drags=0;$('#drop').hidden=true}};
document.ondragover=e=>e.preventDefault();document.ondrop=e=>{e.preventDefault();drags=0;$('#drop').hidden=true;add([...e.dataTransfer.files])};
$('#form').onsubmit=async e=>{
  e.preventDefault();const text=$('#text').value.trim();if((!text&&!files.length)||uploading||wasRunning)return;
  const f=files;try{await keepLora();if(!chat)chat=(await api('/api/new',fxChat?{mode:'effects'}:pcChat?{mode:'computer'}:{})).id;fxChat=pcChat=false;await api('/api/send',{id:chat,text,files:f,voice:talking||!!convo});files=[];shelf();$('#text').value='';grow();ver=-1;wasRunning=true;speakTurn(chat);draw(await api('/api/chat?id='+chat));chats();tick()}catch(x){talking=false;note(x.message)}};
function mode(q){document.querySelectorAll('#mode [data-q]').forEach(b=>{b.classList.toggle('on',b.dataset.q===q);b.setAttribute('aria-pressed',b.dataset.q===q)});$('#mode span').textContent=T(q==='best'?'Клипове с 50 стъпки, без турбо':q==='ultra'?'Клипове с 2 стъпки, най-бързо':'Клипове с 4 стъпки, с турбо')}
$('#looped').onclick=()=>api('/api/settings',{loop:$('#looped').getAttribute('aria-pressed')!=='true'}).then(load,x=>note(x.message));
$('#onetake').onclick=()=>api('/api/settings',{one_take:$('#onetake').getAttribute('aria-pressed')!=='true'}).then(load,x=>note(x.message));
// which model makes the clips
$('#eng').onchange=e=>api('/api/settings',{engine:e.target.value}).then(load,x=>{note(x.message);load()});
function motor(m){const on=m==='magi'&&conf.magi;$('#eng').value=on?'magi':'h3';$('#eng').title=T(on?'MAGI-2: един клип от 5 до 30 секунди, до 10 сцени, с говор':'H3: клипове от 5 до 10 секунди и цели филми');
  $('#mp').disabled=$('#onetake').disabled=$('#looped').disabled=on;if(on){$('#mp').title=T('MAGI-2 сам избира размера според дължината');$('#mode span').textContent=T({ultra:'MAGI-2 в малък размер, за бързи проби',fast:'MAGI-2 на 896×512, без турбо',best:conf.refiner?'MAGI-2 с Refiner до 1080p, най-добро и най-бавно':'MAGI-2 с 8 стъпки, най-добро качество'}[conf.settings.quality])}}
// the size of the clips
$('#mp').onchange=e=>api('/api/settings',{mp:+e.target.value}).then(load,x=>note(x.message));
function size(mp){const s=$('#mp'),k=v=>Math.sqrt(v*1048576/144),r=v=>Math.round(v/32)*32;s.replaceChildren(...[['Малки, за бързи проби',v=>v<.8],['Нормални',v=>v>=.8&&v<1.5],['Големи, за лица и подробности',v=>v>=1.5]].map(([t,ok])=>{const g=el('optgroup');g.label=T(t);
  conf.sizes.filter(ok).forEach(v=>{const o=el('option','',v+' MP');o.value=v;o.title=r(16*k(v))+' × '+r(9*k(v));g.append(o)});return g}));s.value=mp;s.title=T('Мегапиксели')+': '+r(16*k(mp))+' × '+r(9*k(mp))}
$('#mode').onclick=e=>{const q=e.target.dataset.q;if(q)api('/api/settings',{quality:q}).then(load,x=>note(x.message))};
$('#stop').onclick=()=>api('/api/stop',{id:chat});
let ft;$('#find').oninput=()=>{clearTimeout(ft);ft=setTimeout(chats,250)};
let loras=[],lora=null,saidL='';
async function loadLoras(){const d=await api('/api/loras');loras=d.loras;lora=loras.find(l=>l.file===d.chosen)||null;drawLora()}
function drawLora(){const s=$('#lora');s.replaceChildren(...[['',T('Без LoRA')],...loras.map(l=>[l.file,l.name]),['+',T('Добави LoRA…')]].map(([v,t])=>{const o=el('option','',t);o.value=v;return o}));s.value=lora?lora.file:'';
  $('#trig').hidden=!lora;document.body.classList.toggle('withlora',!!lora);if(!lora)return;$('#trigger').value=lora.trigger;$('#power').value=lora.strength;
  const fill=(q,l,v)=>{$(q).replaceChildren(...l.map(([k,t])=>{const o=el('option','',T(t));o.value=k;return o}));$(q).value=v};
  fill('#lorause',[['video','За клипове'],['image','За снимки'],['both','За двете']],lora.use);fill('#lorastyle',[['','Както кажа'],['anime','Аниме'],['photo','Като истинска снимка']],lora.style);
  $('#lorasay').textContent=T(saidL||(lora.bad?'ComfyUI не позна тази LoRA и тя не промени нищо.':''));$('#trigger').placeholder=T('Напиши тригера веднъж. Ще го помня и ще го слагам пред всеки промпт.')}
async function pickLora(f){saidL='';try{await api('/api/settings',{lora:f});await loadLoras();if(lora&&!lora.trigger)$('#trigger').focus()}catch(e){note(e.message)}}
$('#lora').onchange=async e=>{const v=e.target.value;if(v==='+'){e.target.value=lora?lora.file:'';$('#pickl').click();return}await keepLora();pickLora(v)};
$('#pickl').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)addLora(f)};
async function addLora(f){note(T('Слагам {n}…',{n:f.name}));try{const r=await fetch('/api/loras/add?name='+encodeURIComponent(f.name),{method:'POST',headers:{'X-Studio':'1'},body:f}),d=await r.json();if(!r.ok)throw Error(d.error);await pickLora(d.file);note('LoRA файлът е добавен.')}catch(e){note(e.message)}}
async function keepLora(){if(!lora)return;const a={file:lora.file,trigger:$('#trigger').value.trim(),strength:+$('#power').value||0,use:$('#lorause').value,style:$('#lorastyle').value};
  if(lora.set&&['trigger','strength','use','style'].every(k=>a[k]===lora[k]))return;if(a.style===lora.style)delete a.style;const f=lora.file,n=await api('/api/loras/change',a);if(lora&&lora.file===f){Object.assign(lora,n);saidL='Запомних го.';drawLora();setTimeout(()=>{saidL='';if(lora&&lora.file===f)$('#lorasay').textContent=''},2500)}}
for(const q of ['#trigger','#power','#lorause','#lorastyle'])$(q).onchange=()=>keepLora().catch(e=>{$('#lorasay').textContent=T(e.message)});
$('#trigger').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('#text').focus()}};
function looks(){$('#tongue').value=lang;$('#look').replaceChildren(...LOOKS.map(([k,t])=>{const o=tl('option','',t);o.value=k;return o}));setLook(look)}
async function refresh(){paint();looks();drawLora();jobKey='';document.querySelectorAll('.job').forEach(b=>delete b.dataset.key);draw(chat?await api('/api/chat?id='+chat):null);chats();grid();tick()}
addEventListener('load',async()=>{looks();for(let i=0;i<20;i++){try{await load();break}catch(e){await new Promise(r=>setTimeout(r,500))}}looks();try{ready=(await api('/api/state')).ready}catch(e){}draw(null);await chats();await loadLoras();await loadGrid();if(!onScreen)idle();fresh();(async function loop(){try{await tick()}catch(e){console.error(e)}setTimeout(loop,wasRunning?300:1500)})()});
