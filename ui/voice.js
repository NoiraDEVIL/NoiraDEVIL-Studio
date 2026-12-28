// Talking: press Говори, speak, stop speaking. The answer is read aloud, and after a question the microphone opens again.
let convo=null,mic=null,talkLang='',talking=false,voiceOut=null,replies='talk',reading=null,later=false;
const micSay=(t,c)=>{if(convo&&t==='Говори'){t='Слушам те';c='on'}const b=$('#mic');b.textContent=T(t);b.dataset.t=t;b.className=c||'';b.setAttribute('aria-pressed',!!(mic||convo))};
// While the voice reads, the words appear together with it, not before it.
const veil=()=>!!(reading&&reading.id===chat&&!reading.open);
async function unveil(){const id=chat;try{const c=await api('/api/chat?id='+id);if(id!==chat)return;if(live){live.remove();live=null}draw(c)}catch(e){}}
function lift(){if(veil()){reading.open=true;unveil()}}
function heardSoFar(t){const r=reading,x=(r.base||'')+(t.running?t.text:'');if(x.length>r.full.length)r.full=x;
  if(r.full&&!r.t0)r.t0=performance.now();
  if(t.ask||r.full.includes('```')||(r.t0&&!r.sound&&performance.now()-r.t0>6000))lift()}  // a question, words that are not read, or no voice: show everything
function spoken(){if(!veil()||!live)return;const r=reading,a=r.sound,p=a&&a.duration>0?Math.min(1,(a.currentTime+.2)/(a.duration*.95)):0;
  let n=Math.round(r.from+(r.to-r.from)*p),x=r.full.slice(0,n);if(n<r.full.length&&p<1)x=x.slice(0,Math.max(r.from,x.search(/\S*$/)));
  [...(r.breaks||[])].reverse().forEach(b=>{if(b<x.length)x=x.slice(0,b)+'\n\n'+x.slice(b)});
  if(live.said===x)return;live.said=x;let m=live.querySelector('.said');if(!m){m=el('div','msg said');live.prepend(m)}m.replaceChildren(tl('b','cue','Студио'));m.hidden=!x.trim();md(m,x);down()}
setInterval(spoken,90);
function hush(){const was=veil();reading=null;if(was)unveil();if(voiceOut){voiceOut.pause();URL.revokeObjectURL(voiceOut.src);voiceOut=null;micSay('Говори')}}
function micOff(){const m=mic;mic=null;if(!m)return null;m.node.disconnect();m.src.disconnect();m.stream.getTracks().forEach(t=>t.stop());m.ctx.close();const a=new Float32Array(m.n);let k=0;m.parts.forEach(p=>{a.set(p,k);k+=p.length});return{a,heard:m.heard}}
async function listen(){
  hush();let v;
  try{v=await api('/api/voice?warm=1')}catch(e){note(e.message);return}
  if(!v.ready){openSet('voice');return}
  let stream;
  try{stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}})}
  catch(e){talking=false;note(T(e.name==='NotFoundError'?'Не намирам микрофон.':'Windows не ми дава микрофона. Разреши го от Настройки, Поверителност, Микрофон.'));return}
  const ctx=new AudioContext({sampleRate:16000}),src=ctx.createMediaStreamSource(stream),node=ctx.createScriptProcessor(2048,1,1);
  const m=mic={stream,ctx,src,node,parts:[],n:0,heard:0,quiet:0,floor:.004,t:0};
  node.onaudioprocess=e=>{
    if(mic!==m)return;const x=new Float32Array(e.inputBuffer.getChannelData(0)),s=x.length/16000;m.parts.push(x);m.n+=x.length;m.t+=s;
    let p=0;for(const y of x)p+=y*y;p=Math.sqrt(p/x.length);
    const loud=p>Math.max(.008,m.floor*3);if(!loud)m.floor=m.floor*.9+p*.1;
    if(loud){m.heard+=s;m.quiet=0}else m.quiet+=s;
    m.loud=Math.min(1,p*9);$('#mic').style.setProperty('--v',m.loud.toFixed(2));
    if(m.heard>.25?m.quiet>1.1||m.t>90:m.t>9)heard()};
  src.connect(node);node.connect(ctx.destination);micSay('Слушам…','on')}
// A conversation: the microphone stays open. A pause ends the user's sentence, and speaking over the voice stops it, as between people.
const HM=/^(?:м+х*м*|а?ха|ага|хм+|(?:ха|хе){1,}х?|да+|ок(?:ей)?|добре|ясно|супер|yeah|yes|uh ?huh|mhm+|ok(?:ay)?|right|haha\w*|угу|ясно|понятно)$/iu,
  HALT=/^(?:спри|стига|млъкни|тихо|чакай|стоп|хватит|подожди|замолчи|stop|wait|quiet|enough)(?: (?:малко|де|бе|please|немного))?$/iu,
  BYE=/(?:^|\s)(?:чао|довиждане|до утре|лека нощ|приключваме|край на разговора|пока|до свидания|goodbye|bye|good night)(?: нойра| noira)?$/iu,
  MORE=/(?:,|\.\.\.|…|(?:^|\s)(?:и|а|но|че|да|за|на|с|със|от|или|ако|като|защото|който|която|което|което|в|във|по|до|and|but|or|the|a|to|of|with|because|if|that|что|чтобы|или|если|потому|для))[.?!]*$/iu;
const bare=t=>t.replace(/[^\p{L}\p{N} ]+/gu,' ').replace(/ +/g,' ').trim();
async function converse(){
  hush();let v;try{v=await api('/api/voice?warm=1')}catch(e){note(e.message);return}
  if(!v.ready){openSet('voice');return}
  let stream;try{stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}})}
  catch(e){note(T(e.name==='NotFoundError'?'Не намирам микрофон.':'Windows не ми дава микрофона. Разреши го от Настройки, Поверителност, Микрофон.'));return}
  const ctx=new AudioContext({sampleRate:16000}),src=ctx.createMediaStreamSource(stream),node=ctx.createScriptProcessor(1024,1,1);
  const c=convo={stream,ctx,src,node,pre:[],seg:null,run:0,floor:.004,echo:.006,loud:0,bye:false,warm:performance.now()};talking=true;
  stream.getTracks()[0].onended=()=>{if(convo===c)stopTalk()};
  node.onaudioprocess=e=>{if(convo===c)hearing(c,new Float32Array(e.inputBuffer.getChannelData(0)))};
  src.connect(node);node.connect(ctx.destination);micSay('Говори')}
function hearing(c,x){
  const s=x.length/16000,says=!!(voiceOut&&!voiceOut.paused);let p=0;for(const y of x)p+=y*y;p=Math.sqrt(p/x.length);
  const loud=p>(says?Math.max(.016,c.floor*3,c.echo*3):Math.max(.008,c.floor*3));
  if(!loud){if(says)c.echo=c.echo*.92+p*.08;else c.floor=Math.max(.0008,c.floor*.92+p*.08)}else c.floor=Math.min(.03,c.floor*1.002);  // a fan that starts is soon part of the silence
  c.loud=Math.min(1,p*9);$('#mic').style.setProperty('--v',c.loud.toFixed(2));
  if(performance.now()-c.warm>240000){c.warm=performance.now();api('/api/voice?warm=1').catch(()=>{})}
  let g=c.seg;
  if(!g){c.pre.push(x);if(c.pre.length>8)c.pre.shift();c.run=loud?c.run+1:Math.max(0,c.run-1);
    if(c.run>=3){g=c.seg={parts:c.pre,n:0,heard:c.run*s,quiet:0,v:0,asked:-1,h:null,over:says||wasRunning};c.pre=[];c.run=0;g.parts.forEach(q=>g.n+=q.length);if(says)voiceOut.volume=.25}
    return}
  g.parts.push(x);g.n+=x.length;
  if(loud){g.heard+=s;if(g.quiet>.12)g.v++;g.quiet=0}else g.quiet+=s;
  if(says&&voiceOut.volume>.25)voiceOut.volume=.25;  // the next sentence began meanwhile
  if(says&&g.heard>.9)cut();
  if(g.quiet>.55&&g.heard<.2)return drop(c,g);
  if((g.quiet>.55||g.n>16000*60)&&g.asked!==g.v){g.asked=g.v;ask(c,g,g.v)}
  if(g.h&&g.h.v===g.v&&g.quiet>1.5)said(c,g,g.h)}
function drop(c,g){if(c.seg===g)c.seg=null;if(voiceOut)voiceOut.volume=1}
async function ask(c,g,v){
  const a=new Float32Array(g.n);let k=0;for(const p of g.parts){if(k+p.length>a.length)break;a.set(p,k);k+=p.length}
  let h;try{h=await api('/api/hear',new Blob([a.buffer]))}catch(e){if(convo===c&&c.seg===g&&g.v===v)drop(c,g);return}
  if(convo!==c||c.seg!==g||g.v!==v)return;  // the user went on speaking: the whole sentence is heard again after the next pause
  h.v=v;if(MORE.test(h.text.trim())&&g.quiet<1.4){g.h=h;return}
  said(c,g,h)}
function cut(){hush();if(wasRunning)api('/api/stop',{id:chat}).catch(()=>{})}
function said(c,g,h){
  const t=bare(h.text),says=!!voiceOut;drop(c,g);
  if(!t)return;
  if((says||wasRunning||!c.asked)&&(HM.test(t)||/^[аaеeоoхhуu ]+$/iu.test(t)))return;  // "mhm" and laughter are no question, only an answer to one
  if(HALT.test(t)&&(says||wasRunning||g.over)){letGo()||cut();return}
  if(says||wasRunning)cut();
  c.bye=BYE.test(t)&&t.split(' ').length<6;talkLang=h.lang;talking=true;
  const b=$('#text');b.value=(b.value.trim()+' '+h.text).trim();grow();
  if(wasRunning)later=true;else $('#form').requestSubmit()}
function endConvo(){const c=convo;convo=null;if(!c)return;c.node.disconnect();c.src.disconnect();c.stream.getTracks().forEach(t=>t.stop());c.ctx.close()}
async function heard(){
  const r=micOff();if(!r)return;
  if(r.heard<=.25){talking=false;micSay('Говори');return}
  micSay('Разпознавам…','work');
  try{const h=await api('/api/hear',new Blob([r.a.buffer]));talkLang=h.lang;const b=$('#text');b.value=(b.value.trim()+' '+h.text).trim();grow();talking=true;
    if(!wasRunning)$('#form').requestSubmit();
    else if(/^\W*(спри|стига|стоп|хватит|остановись|stop)(?![\p{L}])/iu.test(h.text)){b.value='';grow();talking=false;api('/api/stop',{id:chat})}else later=true}
  catch(e){talking=false;note(e.message)}
  if(!mic)micSay('Говори')}
async function readOut(text){
  hush();let r;
  try{r=await fetch('/api/say',{method:'POST',headers:{'X-Studio':'1'},body:JSON.stringify({text,lang:talkLang})});if(!r.ok)throw Error(T((await r.json()).error))}
  catch(e){talking=false;note(e.message);return}
  const a=voiceOut=new Audio(URL.createObjectURL(await r.blob())),again=talking&&/\?["»”)\s]*$/.test(text.trim());
  micSay('Спри гласа','work');
  a.onended=()=>{if(voiceOut!==a)return;hush();if(again&&!wasRunning)listen();else talking=false};
  await tap(a);if(voiceOut===a)a.play().catch(()=>hush())}
// The answer is spoken sentence by sentence while it is still being written. The next sentence is made while this one is heard.
async function part(id,n){
  for(;;){const r=await fetch('/api/speech',{method:'POST',headers:{'X-Studio':'1'},body:JSON.stringify({id,n,lang:talkLang})});
    if(r.ok&&r.headers.get('Content-Type')==='audio/wav'){const b=await r.blob();b.end=+r.headers.get('X-End')||0;return b}const d=await r.json();if(!r.ok)return{error:d.error};if(d.over)return null}}
async function speakTurn(id){
  if(!convo&&(replies==='never'||(replies==='talk'&&!talking))){talking=false;return}
  hush();const me=reading={id,from:0,to:0,full:'',base:''},mine=()=>reading===me&&chat===id,off=()=>{if(reading===me)hush()};let n=0,told=false,next=part(id,0);
  try{for(;;){const w=await next;if(!mine())return off();if(!w)break;next=part(id,++n);next.catch(()=>{});
    if(w.error){if(!told)note(T(w.error));told=true;lift();continue}
    const a=voiceOut=new Audio(URL.createObjectURL(w));if(convo&&convo.seg)a.volume=.25;micSay('Спри гласа','work');await tap(a);if(!mine()){a.pause();return off()}
    me.from=me.to;me.to=Math.max(me.to,w.end);me.sound=a;
    await new Promise(end=>{a.onended=a.onerror=a.onpause=end;a.play().catch(end)});
    URL.revokeObjectURL(a.src);if(!mine())return off();voiceOut=null}
    const c=await api('/api/chat?id='+id),m=c.messages[c.messages.length-1];if(!mine())return off();
    if(convo){convo.asked=!!(m&&m.role==='assistant'&&/\?["»”)*\s]*$/.test(m.content||''));const bye=convo.bye;hush();if(bye)stopTalk();return}
    const again=talking&&m&&m.role==='assistant'&&/\?["»”)*\s]*$/.test(m.content||'');hush();micSay('Говори');if(again&&!wasRunning)listen();else talking=false}
  catch(e){if(reading===me){hush();talking=false;micSay('Говори');note(e.message)}}}
async function answered(id,error){if(error&&!convo)talking=false;if(later){later=false;talking=true;$('#form').requestSubmit()}}
// A message is about to be sent: the same click that stops the voice stops the message.
let holding=false;
function letGo(){if(!holding)return false;holding=false;api('/api/stop',{id:chat});talking=false;hush();micSay('Говори');return true}
$('#mic').onclick=()=>{if(letGo())return;if(convo){stopTalk();return}if(mic)heard();else if(voiceOut||reading){talking=false;hush();micSay('Говори')}else if(!$('#mic').classList.contains('work'))begin()};
let liveTalk=true;const begin=()=>liveTalk?converse():listen();
api('/api/settings').then(d=>{replies=d.settings.voice_reply;liveTalk=d.settings.voice_live!==false;if(host&&d.settings.voice_icon){ndShown=true;post('show')}}).catch(()=>{});
function voicePage(b){
  const s=conf.settings,v=conf.voice;
  b.append(el('p','dim',T('Натисни „Говори“ до полето за писане и кажи какво искаш. Щом замълчиш, агентът го разбира и отговаря. Всичко става на твоя компютър, записи не се пазят.')));
  const t=el('div'),r=el('div','row');t.append(el('b','',T('Разпознаване на глас')),el('small',v.error&&v.of!=='noira'?'err':'',T((v.of!=='noira'&&v.error)||(v.small?'Бързо. Сам познава 25 езика на Европа.':v.ready?'Работи с Whisper, който вече имаш. По-бързият вариант е по избор.':'Още го няма. Разбира български, английски, руски и други езици.'))));
  r.append(t);const some=()=>el('span','dim',Math.round(v.done/1e6)+' / '+Math.round(v.all/1e6)+' MB');
  if(v.on)setTimeout(()=>$('#set').open&&page==='voice'&&load(),1000);
  if(v.on==='ear')r.append(some());else if(!v.small&&!v.on)r.append(btn(T('Добави ({g} MB)',{g:v.mb}),()=>send('/api/voice/get',{what:'ear'}),v.ready?'':'main'));b.append(r);
  const names=c=>{try{const n=new Intl.DisplayNames([lang],{type:'language'}).of(c);return n[0].toUpperCase()+n.slice(1)}catch(e){return c}};
  b.append(row('На какъв език говориш','Автоматично познава езика сам.',pick([['',T('Автоматично')],...['bg','en','ru','de','fr','es','it','pt','pl','tr','el','ro','uk','sr','ja','ko','zh'].map(c=>[c,names(c)])],s.voice_lang,x=>send('/api/settings',{voice_lang:x}))));
  if(v.noira)b.append(row('Чий глас говори','Гласът на Нойра говори български, английски, руски и много други езици. Докато се прави клип, говори гласът на Windows.',pick([['noira',T('Нойра')],['windows','Windows']],s.voice_who,x=>send('/api/settings',{voice_who:x}))));
  else{const n=el('div'),q=el('div','row'),bad=v.of==='noira'&&v.error;n.append(el('b','',T('Гласът на Нойра')),el('small',bad?'err':'',T(bad||v.noira_why||'Агентът говори с нейния глас на български, английски, руски и много други езици. По избор. Работи с видеокарта NVIDIA и заема около 2 GB от паметта ѝ.')),el('small','',T('Моделът е OmniVoice. Лицензът му е само за нетърговска употреба.')));
    q.append(n);if(v.on==='noira')q.append(some());else if(!v.on&&!v.noira_why)q.append(btn(v.noira_mb<1000?T('Добави ({g} MB)',{g:v.noira_mb}):T('Добави ({g} GB)',{g:(v.noira_mb/1000).toFixed(1)}),()=>send('/api/voice/get',{what:'noira'})));b.append(q)}
  b.append(row('Жив разговор','Микрофонът остава включен, докато говорите. Можеш да я прекъснеш по всяко време. „Чао“ или бутонът приключват разговора.',sw(s.voice_live!==false,on=>{liveTalk=s.voice_live=on;send('/api/settings',{voice_live:on})},T('Жив разговор'))));
  if(v.light)b.append(row('По-бърз разговор','Отговаря за около 2 секунди с по-лекия Muse, но е по-малко умен. Изключено: пълният модел, по-бавно и по-точно.',sw(s.voice_fast,on=>{s.voice_fast=on;send('/api/settings',{voice_fast:on})},T('По-бърз разговор'))));
  b.append(row('Отговори на глас','',pick([['talk',T('Когато аз говоря')],['always',T('Винаги')],['never',T('Никога')]],s.voice_reply,x=>{replies=x;send('/api/settings',{voice_reply:x})})));
  if(host)b.append(row('Лого на екрана','Стои над другите програми. Влачиш го където искаш. Едно цъкане отваря програмата, две пускат или спират разговора.',sw(s.voice_icon,on=>{s.voice_icon=on;ndIcon(on)},T('Лого на екрана'))));
  const g=el('div'),q=el('div','row');g.append(el('b','',T('Гласове на този компютър')),el('small','',v.voices.length?v.voices.map(names).join(', '):T('Няма')),el('small','',T('Още гласове се добавят от Настройки на Windows, Време и език, Говор.')));
  q.append(g,btn('Чуй гласа',()=>{talkLang=lang;readOut(T('Здравей! Аз съм твоето студио. Какво ще правим днес?'))}));b.append(q)}

// the ND sign: silver line while it listens, slow sway while it thinks, horns, letters and star move with its voice
let ear=null,ndOn='',ndV=0,ndRun=0;
const still=matchMedia('(prefers-reduced-motion:reduce)');
async function tap(a){  // measures the loudness of the voice; without it the sign moves by itself
  try{if(!ear){const c=new AudioContext(),n=c.createAnalyser();n.fftSize=1024;n.connect(c.destination);ear={c,n,d:new Float32Array(1024)}}
    await Promise.race([ear.c.resume(),new Promise(r=>setTimeout(r,400))]);
    a.real=ear.c.state==='running';if(a.real)ear.c.createMediaElementSource(a).connect(ear.n)}catch(e){a.real=false}}
const host=window.chrome&&chrome.webview,post=t=>host&&host.postMessage('nd '+t);let ndShown=false;  // host: our own window, it draws the sign on the desktop
function ndIcon(on){ndShown=on;post(on?'show':'hide');api('/api/settings',{voice_icon:on}).catch(()=>{})}
function ndClick(){if(letGo())return;if(convo)stopTalk();else if(mic)heard();else if(ndOn)stopTalk();else begin()}
function ndLoud(ms){const t=ms/1000;
  if(ndOn==='listen')return(mic||convo||{}).loud||0;if(ndOn!=='speak'||!voiceOut)return 0;
  if(!voiceOut.real)return voiceOut.paused?0:.35+.3*Math.sin(t*9)*Math.sin(t*3.7);
  ear.n.getFloatTimeDomainData(ear.d);let p=0;for(const y of ear.d)p+=y*y;return Math.min(1,Math.sqrt(p/ear.d.length)*5.5)}
const ndState=()=>convo?(voiceOut?'speak':wasRunning||reading?'think':'listen'):mic?'listen':voiceOut?'speak':talking||$('#mic').classList.contains('work')?'think':'';
function stopTalk(){talking=false;endConvo();if(mic)micOff();hush();micSay('Говори')}
function ndFrame(ms){
  if(!ndOn){ndRun=0;return}ndRun=requestAnimationFrame(ndFrame);
  const t=ms/1000,b=$('#nd'),q=c=>b.querySelector(c);const v=ndLoud(ms);
  ndV+=(v-ndV)*(v>ndV?.55:.16);const k=still.matches?0:1,s=ndOn==='speak'?ndV:ndOn==='listen'?ndV*.35:0,sway=ndOn==='think'?Math.sin(t*2.6)*4:Math.sin(t*1.3)*1.2;
  q('.ltr').style.transform=`scale(${1+s*.07*k})`;
  q('.hl').style.transform=`translateY(${-s*7*k}px) rotate(${(-s*20+sway)*k}deg)`;q('.hr').style.transform=`translateY(${-s*7*k}px) rotate(${(s*20-sway)*k}deg)`;
  q('.st').style.transform=`translateY(${s*7*k}px) scale(${1+(s*.75+(ndOn==='think'?.22*(1+Math.sin(t*5.2)):0))*k})`;
  q('.st').style.filter=`brightness(${1+ndV*1.3})`;
  const c=q('canvas'),g=c.getContext('2d'),W=c.width,H=c.height,m=W/2,y0=H*.53;g.clearRect(0,0,W,H);if(ndOn==='think')return;
  const amp=ndOn==='speak'?1:.7;
  for(const side of[-1,1]){g.beginPath();for(let i=0;i<=120;i++){const u=i/120,x=m+side*(135+u*(W/2-150)),fall=(1-u)**1.4*Math.min(1,u*9),w=(Math.sin(u*34-t*15)+.6*Math.sin(u*61-t*23))*ndV*62*amp*k;
      g.lineTo(x,y0+w*fall)}
    const gr=g.createLinearGradient(m+side*135,0,m+side*(W/2),0),col=ndOn==='speak'?'224,35,63':'214,206,206';gr.addColorStop(0,`rgba(${col},1)`);gr.addColorStop(1,`rgba(${col},0)`);g.strokeStyle=gr;g.lineWidth=2.5+ndV*3;g.lineJoin='round';g.stroke()}}
setInterval(()=>{const n=ndState();if(n===ndOn)return;ndOn=n;if(host){if(n&&!ndShown)ndIcon(true);if(!n&&ndShown)post('rest');return}const b=$('#nd');b.hidden=!n;b.dataset.s=n;b.querySelector('p').textContent=T({listen:'Слушам те',think:'Мисля…',speak:'Говоря'}[n]||'');if(n&&!ndRun)ndRun=requestAnimationFrame(ndFrame)},80);
if(host)setInterval(()=>{if(ndOn&&ndShown)post(ndOn+' '+ndLoud(performance.now()).toFixed(3))},33);
$('#nd button').onclick=ndClick;
addEventListener('keydown',e=>{if(e.key==='Escape'&&ndOn){e.preventDefault();stopTalk()}});
