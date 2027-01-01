let conf=null,page='general',edit=null,choose=null;
const send=(p,b)=>api(p,b).then(load).catch(e=>say_(e.message));
function say_(t){const m=$('#setmsg');m.textContent=T(t);m.hidden=!t;if(t)m.scrollIntoView({block:'nearest'})}
async function load(){conf=await api('/api/settings');conf.cast=await api('/api/cast');conf.rules=await api('/api/rules');if(page==='setup'&&$('#set').open)conf.setup=await api('/api/setup');people=conf.cast.filter(c=>c.kind==='person').map(c=>c.name);lang=conf.settings.lang;paint();mode(conf.settings.quality);size(conf.settings.mp);motor(conf.settings.engine);{const b=$('#onetake'),on=!!conf.settings.one_take;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on);b.title=T('Филмът е един непрекъснат кадър, без резове')}{const b=$('#looped'),on=!!conf.settings.loop;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on);b.title=T('Краят на клипа преминава в началото, без да се вижда къде свършва. За отделни клипове без говор')}if($('#set').open)body()}
async function openSet(p,e){page=p||page;edit=e||null;choose=null;say_('');if(!$('#set').open)$('#set').showModal();await load()}
$('#gear').onclick=()=>openSet();$('#set').addEventListener('close',()=>{if(!chat)draw(null)});
$('#setclose').onclick=()=>$('#set').close();
$('#setnav').onclick=e=>{const p=e.target.dataset.p;if(p)openSet(p)};
const row=(name,help,c)=>{const l=el('label','row');const t=el('div');t.append(el('b','',T(name)));if(help)t.append(el('small','',T(help)));l.append(t,c);return l};
const btn=(t,f,c)=>{const b=el('button',c||'',T(t));b.type='button';b.onclick=f;return b};
const inp=(v,p,ty)=>{const i=el(ty==='area'?'textarea':'input');if(ty&&ty!=='area')i.type=ty;i.value=v??'';if(p)i.placeholder=T(p);return i};
const sw=(on,f,label)=>{const i=el('input','sw');i.type='checkbox';i.checked=on;i.setAttribute('role','switch');if(label)i.setAttribute('aria-label',label);i.onchange=()=>f(i.checked);return i};
function pick(list,current,f){const s=el('select');list.forEach(([v,t])=>{const o=el('option','',t);o.value=v;o.selected=String(v)===String(current);s.append(o)});s.onchange=()=>f(s.value);return s}
function body(){
  document.querySelectorAll('#setnav button').forEach(b=>b.classList.toggle('on',b.dataset.p===page));
  const b=$('#setbody');const top=b.scrollTop;b.replaceChildren();({general,rules_,cast_,model,voice:voicePage,skills:skills_,tools,setup})[page](b);b.scrollTop=top}
const RULE={"image1": "Започва с мястото и времето от деня", "image2": "Едно ясно действие на герой", "image3": "Една главна светлина", "image4": "Казва камерата и ъгъла", "image5": "Описва дрехите само ако са други", "image6": "Описва какво има, не какво липсва", "video1": "Един клип: едно място, до 3 кадъра", "video2": "Едно действие на кадър, същите страни", "video3": "Кратки реплики, един говорещ на кадър", "video4": "Емоциите се виждат на лицето", "video5": "Не гледат в камерата", "video6": "Мека светлина, без музика при говор", "video7": "Различна камера, главите са в кадъра", "video8": "Филмът има история: желание, пречка, край", "video9": "Всяка сцена идва от предишната", "video10": "Дългите клипове са сцени по 10 секунди", "short1": "Най-неочакваната шега", "short2": "Една шега, която се вижда и без звук", "short3": "Странно още в първата секунда", "short4": "Подготовка, обрат, сериозно лице", "short5": "Най-много 12 думи", "short6": "Важното е в средата", "short7": "Добра шега, без обиди"},FOR=[['all','За всичко'],['image','За снимки'],['video','За клипове и филми'],['short','За шортс']];let editing='';
function rules_(b){const d=conf.rules,put=o=>api('/api/rules',o).then(r=>{conf.rules=r;say_('');body()}).catch(e=>say_(e.message)),pickFor=v=>pick(FOR.map(([k,t])=>[k,T(t)]),v,()=>{});
  b.append(el('p','dim',T('Промените важат от следващото ти съобщение. Не е нужен рестарт.')));
  b.append(el('h3','',T('Твоите правила')));
  const n=inp('','Например: винаги нощ и червена светлина','area'),f=pickFor('all'),r=el('div','line');n.rows=2;n.setAttribute('aria-label',T('Ново правило'));r.append(f,btn('Добави правило',()=>put({do:'add',text:n.value,for:f.value}),'main'));b.append(n,r);
  const one=(x,name,own)=>{const c=el('div','row rule'),t=el('div');if(editing===x.id){const i=inp(x.text,'','area'),w=own?pickFor(x.for):null,l=el('div','line');i.rows=4;l.append(...(w?[w]:[]),btn('Запази',()=>{editing='';put({do:'text',id:x.id,text:i.value,for:w?w.value:''})},'main'),btn('Назад',()=>{editing='';body()}));if(x.changed)l.append(btn('Върни старото',()=>{editing='';put({do:'text',id:x.id,text:''})}));t.append(el('b','',name),i,l);c.append(t);return c}
    t.append(el('b','',name),el('small','',own?T(FOR.find(y=>y[0]===x.for)[1]):x.text));c.append(t,btn('Редактирай',()=>{editing=x.id;body()}));if(own)c.append(btn('Изтрий',()=>confirm(T('Да изтрия ли това правило?'))&&put({do:'delete',id:x.id})));c.append(sw(x.on,on=>put({do:'on',id:x.id,on}),name));if(!x.on)c.classList.add('off');return c};
  d.own.forEach(x=>b.append(one(x,x.text,true)));
  b.append(el('h3','',T('Забранени думи')),el('p','dim',T('Пиши ги на английски, защото описанията са на английски. Ако моделът ги използва, програмата го кара да го напише отново.')));
  const w=inp('','Например: neon, epic'),q=el('div','line'),go=()=>w.value.trim()&&put({do:'word',text:w.value});w.setAttribute('aria-label',T('Забранени думи'));w.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();go()}};q.append(w,btn('Забрани',go,'main'));b.append(q);
  d.words.forEach(x=>{const c=el('div','row rule'),t=el('div');t.append(el('b','',x.word));c.append(t,btn('Изтрий',()=>put({do:'word_delete',word:x.word})),sw(x.on,on=>put({do:'word_on',word:x.word,on}),x.word));if(!x.on)c.classList.add('off');b.append(c)});
  b.append(el('p','dim',T('Голота, секс и непълнолетни са винаги спрени.')));
  FOR.slice(1).forEach(([k,t])=>{b.append(el('h3','',T('Вградени правила')+': '+T(t)));d.base.filter(x=>x.for===k).forEach(x=>b.append(one(x,T(RULE[x.id]||x.id)+(x.changed?' ('+T('променено')+')':''),false)))})}
async function again(force){
  let r;try{r=await api('/api/restart',{force:!!force})}catch(e){return say_(e.message)}
  if(r.bad){const[f,n]=r.bad.split(', ');return say_(T('Не рестартирах, защото има грешка във файла {f}, ред {n}. Програмата нямаше да тръгне. Поправи го и пробвай пак.',{f,n}))}
  if(r.busy)return confirm(T('В момента се прави нещо и то ще спре. Да рестартирам ли все пак?'))?again(true):0;
  document.querySelectorAll('#set button').forEach(x=>x.disabled=true);say_('Рестартирам…');
  for(let i=0;i<90;i++){await new Promise(z=>setTimeout(z,700));try{const s=await api('/api/state');if(s.boot!==r.boot)return location.reload()}catch(e){}}
  document.querySelectorAll('#set button').forEach(x=>x.disabled=false);say_('Програмата не тръгна. Затвори прозореца и я отвори пак.')}
let news=null;
async function fresh(force){try{news=await api('/api/update'+(force?'?force=1':''))}catch(e){news=null;if(force)say_(e.message)}$('#fresh').hidden=!(news&&news.new);return news}
$('#fresh').onclick=()=>openSet('general');
async function renew(force){
  say_('Свалям новата версия…');let r;try{r=await api('/api/update',{force:!!force})}catch(e){return say_(e.message)}
  if(r.busy){say_('');return confirm(T('В момента се прави нещо и то ще спре. Да обновя ли все пак?'))?renew(true):0}
  document.querySelectorAll('#set button').forEach(x=>x.disabled=true);say_('Обновявам и рестартирам…');
  for(let i=0;i<140;i++){await new Promise(z=>setTimeout(z,700));try{const s=await api('/api/state');if(s.boot!==r.boot)return location.reload()}catch(e){}}
  document.querySelectorAll('#set button').forEach(x=>x.disabled=false);say_('Програмата не тръгна. Затвори прозореца и я отвори пак.')}
function version(b){const n=news;if(!n)return;
  if(n.last){const l=n.last;b.append(row(l.ok?'Обновено':'Обновяването не стана',T(l.ok?'Вече ползваш версия {v}.':'Версия {v} не тръгна, затова върнах старата. Нищо не е загубено.',{v:l.version}),btn('Добре',()=>api('/api/update',{seen:true}).then(()=>fresh()).then(body))))}
  if(n.new){const c=el('div','row'),t=el('div');t.append(el('b','',T('Нова версия {v}',{v:n.new.version})),el('small','notes',n.new.notes),el('small','',T('Моделите, разговорите, героите и настройките остават. Старите файлове на програмата се пазят в папката old_version.')));c.append(t,btn('Обнови',()=>renew(),'main'));b.append(c)}
  b.append(row(T('Версия {v}',{v:n.mine}),n.new?'':n.error||'',btn('Провери за нова',async()=>{const r=await fresh(true);body();if(r)say_(r.error||(r.new?'':'Имаш най-новата версия.'))})));
  b.append(row('Проверявай за нови версии','Пита GitHub най-много веднъж на 6 часа. Не праща нищо за теб.',sw(conf.settings.updates,on=>send('/api/settings',{updates:on}),T('Проверявай за нови версии'))))}
function general(b){const s=conf.settings;if(news)version(b);else fresh().then(n=>{if(n&&page==='general'&&$('#set').open)body()});
  b.append(row('Език','',pick([['en','English'],['bg','Български'],['ru','Русский']],s.lang,async v=>{await send('/api/settings',{lang:v});refresh()})));
  const a=inp(s.about,'Например: пиши кратко, филмите ми са в стил аниме.','area');a.rows=7;
  const l=el('label','stack');l.append(el('b','',T('Какво да знае моделът за теб')),a);b.append(l,btn('Запази',()=>send('/api/settings',{about:a.value}).then(()=>say_('Запазено')),'main'));
  b.append(row('Проверка на готовите филми','Щом филмът стане, моделът търси двойници и сменени места и ти пише в разговора. Отнема около минута, докато видеокартата е свободна.',sw(conf.settings.review,on=>send('/api/settings',{review:on}),T('Проверка на готовите филми'))));
  b.append(row('Търсене в интернет','Агентът търси герои, места и епохи в Wikipedia, Fandom и AniList. Навън излизат само търсените думи.',sw(conf.settings.internet,on=>send('/api/settings',{internet:on}),T('Търсене в интернет'))));
  b.append(row('Рестартиране','Нужно е само ако си променил файл на програмата. Разговорите и настройките остават.',btn('Рестартирай',()=>again())))}
function model(b){const s=conf.settings,set=o=>send('/api/settings',o);
  b.append(row('Кой модел да отговаря','',pick(conf.models.map(m=>[m.path,`${m.name} (${m.gb} GB)`]),s.model,v=>set({model:v,gpu_layers:v.includes('Muse-Glimmer')?44:-1}))));
  const kinds=[['Модел за клипове','video_model',conf.clips||[]],['Модел за снимки','picture_model',conf.pictures||[]]];
  kinds.forEach(([t,k,l])=>b.append(row(t,'От папка models/diffusion_models. По-малък е по-бърз.',pick([['',T('Автоматично')],...l.map(m=>[m.name,`${m.name} (${m.gb} GB)`])],s[k]||'',v=>set({[k]:v})))));
  b.append(row('Памет за разговора','По-голяма памет помни повече, но е по-бавна и взима от видеокартата.',pick([8192,12288,16384,24576,32768,65536].map(n=>[n,n/1024+'K']),s.context,v=>set({context:+v}))));
  const g=inp(s.gpu_layers,'','number');g.min=-1;g.max=200;g.onchange=()=>set({gpu_layers:+g.value});b.append(row('Слоеве на видеокартата','-1 значи автоматично. За Muse-Glimmer най-доброто е 44.',g));
  b.append(row('Мислене преди отговор','0 е най-бързо, 1024 е за трудни задачи.',pick([0,512,1024,2048,4096].map(n=>[n,n]),s.thinking,v=>set({thinking:+v}))));
  const t=inp(s.temperature,'','range');t.min=0;t.max=1.5;t.step=.1;t.title=s.temperature;t.onchange=()=>set({temperature:+t.value});b.append(row('Свобода на отговорите','Ниско число е по-точно, високо е по-изненадващо.',t));
  b.append(el('h3','',T('Изтегли нов модел')));
  const d=conf.load;
  if(d.on){const p=el('progress');p.max=d.total||1;p.value=d.done;b.append(el('p','',d.name),p,el('p','dim',T('Свалено: ')+(d.done/1e9).toFixed(1)+' / '+(d.total/1e9).toFixed(1)+' GB'),btn('Спри',()=>send('/api/model/stop',{})))}
  else{if(d.error)b.append(el('p','err',T(d.error)));const i=inp('','Адрес на .gguf файл от huggingface.co','url'),r=el('div','line');
    r.append(i,btn('Провери',async()=>{say_('');try{const x=await api('/api/model/size',{link:i.value});if(confirm(T('{n} е {g} GB. Свободни са {f} GB. Да го изтегля ли?',{n:x.name,g:x.gb,f:x.free})))await send('/api/model/get',{link:i.value})}catch(e){say_(e.message)}},'main'));b.append(r)}}
setInterval(()=>{if($('#set').open&&page==='model'&&conf&&conf.load.on)load()},1500);
function chooser(b,names,go){const got=new Set;b.append(el('h3','',T(page==='skills'?'Избери кои умения да добавя':'Добави от Atomic Chat')));
  if(!names.length)b.append(el('p','dim',T('Всичките вече са тук.')));
  names.forEach(n=>{const l=el('label','row'),i=el('input');i.type='checkbox';i.onchange=()=>i.checked?got.add(n):got.delete(n);l.append(el('span','',n),i);b.append(l)});
  const r=el('div','line');r.append(btn('Назад',()=>{choose=null;body()}));if(names.length)r.append(btn('Добави избраните',()=>{choose=null;go([...got])},'main'));b.append(r)}
const OWN_SKILLS={songs:["Песни","Лирики и текст за стила за Suno."],fights:["Битки","Как се прави смислена битка: замах, удар, реакция, край."],story:["История и филм","Желание, пречка, обрат и край. За филми и дълги клипове."],magi2:["MAGI-2 клипове","Как се пише цяла малка история от 5 до 30 секунди за MAGI-2."],camera:["Камера и кадри","Кога отблизо, кога отдалеч, ъгъл, движение и светлина."]};
function skills_(b){
  if(choose)return chooser(b,conf.local,n=>send('/api/skill/local',{names:n}));
  if(edit){const n=inp(edit.id,''),d=inp(edit.description,'','area'),t=inp(edit.body,'','area');n.disabled=!!edit.id;d.rows=3;t.rows=16;
    [['Име',n],['Кога да се ползва',d],['Какво да прави',t]].forEach(([k,i])=>{const l=el('label','stack');l.append(el('b','',T(k)),i);b.append(l)});
    const r=el('div','line');r.append(btn('Назад',()=>{edit=null;body()}),btn('Запази',async()=>{try{await api('/api/skill/save',{name:n.value,description:d.value,body:t.value});edit=null;say_('Запазено');load()}catch(e){say_(e.message)}},'main'));b.append(r);return}
  b.append(el('p','dim',T('Уменията са инструкции, които моделът чете, когато му трябват. Включвай само тези, които ползваш.')));
  const f=el('input');f.type='file';f.accept='.md,.txt,.zip,.skill';f.hidden=true;f.onchange=()=>{const x=f.files[0];if(x)send('/api/skill/import?name='+encodeURIComponent(x.name),x)};
  const r=el('div','line');r.append(btn('Ново умение',()=>{edit={};body()},'main'),btn('Добави от файл',()=>f.click()),btn('Добави от този компютър',()=>{choose=1;body()}),f);b.append(r);
  if(!conf.skills.length)b.append(el('p','dim',T('Още няма умения.')));
  conf.skills.forEach(s=>{const c=el('div','row'),t=el('div');const own=s.base&&!s.changed&&OWN_SKILLS[s.id];t.append(el('b','',own?T(own[0]):s.id),el('small','',own?T(own[1]):s.description));
    c.append(t,btn('Редактирай',async()=>{edit=await api('/api/skill?id='+encodeURIComponent(s.id));body()}),...(s.base&&!s.changed?[]:[btn(s.base?'Върни оригинала':'Изтрий',()=>confirm(T(s.base?'Да върна ли умението {n}, както беше в началото?':'Да изтрия ли умението {n}?',{n:s.id}))&&send('/api/skill/delete',{id:s.id}))]),sw(s.on,on=>send('/api/skill/toggle',{id:s.id,on}),s.id));b.append(c)})}
function tools(b){
  if(choose)return chooser(b,conf.atomic,n=>send('/api/server/atomic',{names:n}));
  b.append(el('p','dim',T('Външните инструменти (MCP) дават на модела нови възможности, например търсене в интернет. Те са програми: добавяй само такива, на които вярваш.')));
  const w=conf.wing;if(w&&!w.added){const c=el('div','row'),t=el('div');t.append(el('b','',T('Управление на компютъра (Wingmode)')),
      el('small','',T('Агентът вижда прозорците, движи мишката и пише в други програми.')),el('small','',T('Пита те на екрана, преди да започне и преди да изпрати, плати, изтрие или пусне команда.')),el('small','',T('Esc два пъти го спира.')),el('small','',T('Програма на fursonek, лиценз MIT или Apache 2.0. Още е нова и може да греши.')));
    if(w.error)t.append(el('small','err',T(w.error)));c.append(t,w.on?el('span','dim',Math.round(w.done/1e6)+' / '+w.mb+' MB'):btn(w.here?'Добави':T('Добави ({g} MB)',{g:w.mb}),()=>send('/api/server/wing',{}),'main'));b.append(c);
    if(w.on)setTimeout(()=>$('#set').open&&page==='tools'&&load(),1000)}
  {const c=el('div','tool'),h0=el('div','row'),t=el('div');t.append(el('b','',T('Съобщения в Discord')),el('small','',T('Кажи например: пиши на Иван, че ще закъснея. Съобщението се чете на глас и след няколко секунди заминава само, от името на Нойра. „Спри“ или цъкане на логото го отказва.')));h0.append(t);c.append(h0);
    (conf.discord||[]).forEach(x=>{const h=el('div','row'),d=el('div');d.append(el('span','',x.name));if(x.ping)d.append(el('small','',T('Получава известие')));h.append(d,btn('Изтрий',()=>confirm(T('Да махна ли {n}?',{n:x.name}))&&send('/api/discord/delete',{name:x.name})));c.append(h)});
    const n=inp('','Име, например Иван'),l=inp('','Адрес на webhook','password'),p=inp('','Номер на човека (по желание, за да получи известие)'),g=el('div','stack'),r=el('div','line');l.autocomplete='off';
    r.append(btn('Добави',()=>send('/api/discord/add',{name:n.value,link:l.value,person:p.value}),'main'));g.append(el('small','dim',T('В Discord: настройки на канала, Integrations, Webhooks, New Webhook, Copy Webhook URL. Който има този адрес, може да пише в канала, затова не го показвай на никого.')),n,l,p,r);c.append(g);b.append(c)}
  if(!conf.servers.length&&!(w&&!w.added))b.append(el('p','dim',T('Още няма инструменти.')));
  conf.servers.forEach(s=>{const c=el('div','tool'),h=el('div','row'),t=el('div');
    t.append(el('b','',s.wing?T('Управление на компютъра (Wingmode)'):s.name),el('small','',s.wing?T('Кажи например: отвори Notepad и напиши списък за пазар. Esc два пъти го спира.'):s.what),el('small',s.state==='error'?'err':'',T({starting:'Пуска се',on:'Работи',off:'Изключен',error:'Грешка'}[s.state])+(s.state==='on'?`: ${s.tools.length} ${T('инструмента')}`:s.error?': '+T(s.error):'')));t.title=s.tools.join(', ');
    h.append(t,btn('Изтрий',()=>confirm(T('Да махна ли инструмента {n}?',{n:s.name}))&&send('/api/server/set',{name:s.name,delete:true})),sw(s.on,on=>send('/api/server/set',{name:s.name,on}),s.name));
    c.append(h);
    if(s.wing){const w=el('label','stack'),v=conf.wing.level,p=pick([['look','Само да гледа'],['each','Да пита преди всяка стъпка'],['normal','Да пита, когато започва'],['free','Да работи свободно']].map(([k,t])=>[k,T(t)]),v,level=>send('/api/server/level',{level}));
      w.append(el('b','',T('Колко му позволяваш')),p,el('small','dim',T({look:'Вижда екрана и ти казва какво има. Не цъка, не пише и не отваря нищо.',each:'Показва ти всяка стъпка в разговора и чака да разрешиш.',normal:'Wingmode те пита, когато агентът започне, и пак, ако 30 минути не го ползваш.',free:'Wingmode те пита веднъж, при пускането на програмата. После агентът работи без да пита.'}[v])),
        ...(v==='look'?[]:[el('small','dim',T('Преди да изпрати, плати или изтрие нещо през екрана, винаги пита. Esc два пъти го спира.'))]));c.append(w)}
    else{const a=el('label','row sub');a.append(el('span','',T('Питай ме преди всяко използване')),sw(s.ask,ask=>send('/api/server/set',{name:s.name,ask})));c.append(a)}
    b.append(c)});
  const n=inp('','Име'),l=inp('','Команда или адрес'),e=inp('','Ключове, по един на ред: ИМЕ=стойност','area');e.rows=2;
  const r=el('div','line');r.append(btn('Добави',()=>send('/api/server/add',{name:n.value,line:l.value,env:e.value}),'main'),btn('Добави от Atomic Chat',()=>{choose=1;body()}));
  const g=el('div','stack');g.append(n,l,e,r);b.append(g);
  if(conf.servers.some(s=>s.state==='starting'))setTimeout(()=>$('#set').open&&page==='tools'&&!g.contains(document.activeElement)&&load(),2000)}

const field=(b,k,i,help)=>{const l=el('label','stack');l.append(el('b','',T(k)));if(help)l.append(el('small','dim',T(help)));l.append(i);b.append(l)};
function cast_(b){
  if(edit){const c=edit,n=inp(c.name,'Например: Mira'),k=pick([['person',T('Герой')],['thing',T('Вещ')]],c.kind||'person',v=>{c.kind=v}),lo=inp(c.look,'','area'),v=inp(c.voice,'Например: a warm deep male voice'),r=inp(c.rules,'','area'),st=pick([['photo',T('Като истинска снимка')],['anime',T('Аниме')]],c.style||'photo',x=>{c.style=x}),ok=el('input'),im=el('img','face');lo.rows=3;r.rows=2;ok.type='checkbox';ok.checked=!!c.adult;ok.onchange=()=>c.adult=ok.checked;
    const keep=()=>{c.name=n.value;c.look=lo.value;c.voice=v.value;c.rules=r.value};
    const src=c.file?url('thumb',c.file):c.photo||c.anime?'/castpic?f='+encodeURIComponent(c.photo||c.anime):'';im.hidden=!src;if(src)im.src=src;im.alt='';
    const f=el('input');f.type='file';f.accept='image/*';f.hidden=true;f.onchange=async()=>{const x=f.files[0];if(!x)return;keep();say_('');try{c.file=(await api('/api/upload',x)).file;body();if(!c.look)describe()}catch(e){say_(e.message)}};
    const describe=async()=>{say_('Гледам снимката и пиша описанието. Около половин минута…');try{const x=await api('/api/cast/describe',{file:c.file});if(edit===c){keep();c.look=x.look;say_('');body()}}catch(e){say_(e.message)}};
    const p=el('div','line');p.append(im,btn('Избери снимка',()=>f.click()),f);b.append(p);
    if(c.file){b.append(row('Стил на снимката','',st));const l=el('label','row');l.append(el('span','',T('Героят е измислен и пълнолетен')),ok);b.append(l)}
    field(b,'Име на латиница',n);if(!c.id)b.append(row('Вид','',k));field(b,'Как изглежда, на английски',lo,'Попълва се само от снимката. Можеш да го поправиш.');field(b,'Глас, на английски',v);field(b,'Правила за героя, на английски',r,'По желание. Например: She always wears gloves.');
    const g=el('div','line');g.append(btn('Назад',()=>{edit=null;say_('');body()}),btn('Запази',async()=>{keep();try{await api('/api/cast/save',c);edit=null;say_('Запазено');await load()}catch(e){say_(e.message)}},'main'));b.append(g);if(c.file&&!c.look&&!c.asked){c.asked=1;describe()}return}
  b.append(el('p','dim',T('Герой, запазен тук, изглежда еднакво във всяка снимка, клип и филм.')),btn('Добави герой или вещ',()=>{edit={};body()},'main'));
  conf.cast.forEach(c=>{const w=el('div','row'),i=el('img','face'),t=el('div');i.src='/castpic?f='+encodeURIComponent(c.photo||c.anime);i.alt='';t.append(el('b','',c.name),el('small','',c.look));w.append(i,t,btn('Редактирай',()=>{edit={...c};body()}),btn('Изтрий',()=>confirm(T('Да изтрия ли {n}?',{n:c.name}))&&send('/api/cast/delete',{id:c.id})));b.append(w)})}
const TV=(t,v)=>{const w={};for(const k in v||{})w[k]=v[k];return T(t,w)};
const MARK={ok:'✓',warn:'!',stop:'✕'};
function found(b,list){list.forEach(i=>{const r=el('div','find '+i.level),t=el('div');t.append(el('b','',T(i.title)),el('small','',TV(i.text,i.v)));
  if(i.link){const a=el('a','',T('Отвори страницата'));a.href=i.link;a.target='_blank';a.rel='noopener noreferrer';t.append(a)}r.append(el('i','',MARK[i.level]),t);r.querySelector('i').setAttribute('aria-label',T({ok:'Наред',warn:'Внимание',stop:'Проблем'}[i.level]));b.append(r)})}
let looking=false,looked=false,searched=false;
async function look_(){if(looking)return;looking=true;looked=true;if(page==='setup')body();try{await api('/api/setup/look',{})}catch(e){say_(e.message)}looking=false;if(page==='setup')await load()}
async function go_(p,d){say_('');try{await api(p,d||{});$('#set').close();chat=null;tick()}catch(e){say_(e.message)}}
let magiOk=false,magiBest=false;
function magiPart(b,m){b.append(el('h3','','MAGI-2 '+T('(по избор)')));
  b.append(el('p','dim',T('Втори модел за клипове: до 30 секунди наведнъж, до 10 сцени, с говор и звук. Нужни са карта NVIDIA RTX с 16 GB, 32 GB памет и бърз NVMe диск.')));
  const by=el('p','dim',T('Моделът е на Sand.ai. Файловете за домашен компютър и нодовете са направени от mamad8.')+' '),lk=(t,u)=>{const a=el('a','',t);a.href=u;a.target='_blank';a.rel='noopener noreferrer';by.append(a,' ')};
  lk('ComfyUI-MAGI2-Mamad','https://github.com/mamad8c/ComfyUI-MAGI2-Mamad');lk(T('Моделът'),'https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit');lk(T('Лицензът'),m.licence);b.append(by);
  if(m.ready){b.append(el('p','allgood',T('MAGI-2 е готов. Избери го до бутоните за клиповете.')));b.append(row('Чист звук при MAGI-2','Щом клипът стане, MiniMax H3 прерисува само звука му и маха бълбукането. Картината не се променя. Клипът отнема няколко минути повече. При бързите проби се прескача.',sw(conf.settings.magi_sound,on=>send('/api/settings',{magi_sound:on}),T('Чист звук при MAGI-2'))))}
  if(m.ready&&m.best)return;
  if(m.old)b.append(el('p','',T('Има по-нови нодове за MAGI-2. Свали ги, за да работи отново: малки са и моделът остава.')));
  if(!m.comfy){b.append(el('p','dim',T('Първо инсталирай основните части.')));return}
  b.append(row('Приемам лиценза на MAGI-2','Само за некомерсиално ползване. Клиповете не може да се ползват за обучение на други модели.',sw(magiOk,v=>{magiOk=v})));
  if(!m.best)b.append(row('И Refiner за най-добро качество',T('Още {g} GB. В режим Качество изчиства лицата и уголемява клипа до 1080p, но е бавно.',{g:m.more}),sw(magiBest||m.ready,v=>{magiBest=v;body()})));
  const g=m.gb+((magiBest||m.ready)&&!m.best?m.more:0);b.append(btn(T('Свали MAGI-2 ({g} GB)',{g:g<1?g.toFixed(1):g.toFixed(0)}),()=>{if(!magiOk)return say_('Първо приеми лиценза на MAGI-2.');go_('/api/setup/magi',{agree:true,best:magiBest||m.ready})},'main'));
  b.append(el('p','dim',T('Свободно място: {f} GB. Ако спреш, после продължава от същото място.',{f:m.free})))}
function setup(b){const s=conf.setup;if(!s){load();return}const j=s.job,need=s.parts.filter(p=>!p.ok),gb=need.reduce((a,p)=>a+p.gb,0),stop=s.check.some(i=>i.level==='stop'),broken=s.test.some(i=>i.level==='stop');
  if(j.on){b.append(el('p','',T('Инсталирането върви. Затвори настройките, за да го видиш.')));return}
  if(j.error){const e=el('p','err',T(j.error));b.append(e);if(j.link){const a=el('a','',T('Отвори страницата'));a.href=j.link;a.target='_blank';a.rel='noopener noreferrer';e.append(' ',a)}}
  if(!need.length&&!broken&&s.test.length&&!j.error)b.append(el('p','allgood',T('Всичко работи. Можеш да започваш.')));
  if(!looked&&!s.check.length)look_();
  const q=s.search,miss=need.some(p=>['text','image','video','chat','eyes'].includes(p.id));
  if(miss&&!searched){searched=true;api('/api/setup/search',{}).then(load,()=>{})}
  if(miss&&(q.on||!q.done))b.append(el('p','dim',T('Търся модели, които вече имаш на този компютър…')));
  else if(q.files.length){const c=el('div','row'),t=el('div'),sum=q.files.reduce((a,f)=>a+f.gb,0),say=use=>api('/api/setup/found',{use}).then(load).then(()=>look_(),e=>say_(e.message));
    t.append(el('b','',T('Вече имаш {g} GB от нужните модели',{g:sum.toFixed(1)})));q.files.forEach(f=>t.append(el('small','',f.gb.toFixed(1)+' GB · '+f.name)));[...new Set(q.files.map(f=>f.path.slice(0,-f.name.length-1)))].forEach(d=>t.append(el('small','where',d)));t.append(el('small','',T('Ще ги чета оттам, без да ги копирам или променям. Ако ги преместиш или изтриеш, ще трябва да се свалят.')));
    const l=el('div','line');l.append(btn('Ползвай ги',()=>say(true),'main'),btn('Не, свали нови',()=>say(false)));t.append(l);c.append(t);b.append(c)}
  const bar=el('div','line');
  if(need.length)bar.append(btn(T(s.begun?'Продължи инсталирането ({g} GB)':'Инсталирай всичко ({g} GB)',{g:Math.max(1,gb-s.begun/1e9).toFixed(0)}),()=>{if(miss&&(q.on||!q.done))return say_('Още търся модели, които вече имаш. Изчакай малко.');if(q.files.length)return say_('Първо избери дали да ползвам моделите, които вече имаш.');if(stop&&!confirm(T('Има проблем, отбелязан в червено. Да инсталирам ли въпреки това?')))return;go_('/api/setup',{anyway:stop})},'main'));
  else if(broken)bar.append(btn('Поправи',()=>go_('/api/setup/repair'),'main'));
  bar.append(btn('Провери всичко',()=>go_('/api/setup/test'),need.length||broken?'':'main'),btn('Копирай отчета',async()=>{try{const r=await api('/api/setup/report');await navigator.clipboard.writeText(r.text);say_('Отчетът е копиран. Постави го в съобщение.')}catch(e){say_(e.message)}}));b.append(bar);
  b.append(el('h3','',T('Компютърът')));if(looking)b.append(el('p','dim',T('Проверявам компютъра…')));else found(b,s.check);
  b.append(el('h3','',T('Частите')));if(s.test.length&&!need.length)found(b,s.test);
  else s.parts.forEach(p=>{const r=el('div','find '+(p.ok?'ok':'none')),t=el('div');t.append(el('b','',T(p.name)),el('small','',p.ok?T('Готово'):p.gb.toFixed(1)+' GB'));r.append(el('i','',p.ok?'✓':'↓'),t);b.append(r)});
  if(need.length)b.append(el('p','dim',T('Частите се свалят от официалните страници на авторите си и важат техните лицензи. Ако спреш, после продължава от същото място.')));
  if(s.magi)magiPart(b,s.magi);
  const i=inp(conf.settings.comfy_dir,'Например: D:\\ComfyUI_windows_portable');field(b,'Имам вече ComfyUI portable',i,'Папката, в която са python_embeded и ComfyUI. Така не се сваля втори път.');b.append(btn('Запази',()=>send('/api/settings',{comfy_dir:i.value})))}
setInterval(()=>{if($('#set').open&&page==='setup'&&conf&&conf.setup&&(conf.setup.job.on||conf.setup.search.on))load()},1500);
