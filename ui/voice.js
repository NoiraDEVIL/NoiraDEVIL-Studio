// Talking: press Говори, speak, stop speaking. The answer is read aloud, and after a question the microphone opens again.
let mic=null,talkLang='',talking=false,voiceOut=null,replies='talk';
const micSay=(t,c)=>{const b=$('#mic');b.textContent=T(t);b.dataset.t=t;b.className=c||'';b.setAttribute('aria-pressed',!!mic)};
function hush(){if(voiceOut){voiceOut.pause();URL.revokeObjectURL(voiceOut.src);voiceOut=null;micSay('Говори')}}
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
    if(m.heard>.25?m.quiet>1.5||m.t>90:m.t>9)heard()};
  src.connect(node);node.connect(ctx.destination);micSay('Слушам…','on')}
async function heard(){
  const r=micOff();if(!r)return;
  if(r.heard<=.25){talking=false;micSay('Говори');return}
  micSay('Разпознавам…','work');
  try{const h=await api('/api/hear',new Blob([r.a.buffer]));talkLang=h.lang;const b=$('#text');b.value=(b.value.trim()+' '+h.text).trim();grow();talking=true;
    if(!wasRunning)$('#form').requestSubmit()}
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
async function answered(id,error){
  if(error){talking=false;return}
  if(replies==='never'||(replies==='talk'&&!talking)){talking=false;return}
  const c=await api('/api/chat?id='+id),m=c.messages[c.messages.length-1];
  if(id===chat&&m&&m.role==='assistant'&&m.content)readOut(m.content);else talking=false}
$('#mic').onclick=()=>{if(mic)heard();else if(voiceOut){talking=false;hush()}else if(!$('#mic').classList.contains('work'))listen()};
api('/api/settings').then(d=>{replies=d.settings.voice_reply;if(host&&d.settings.voice_icon){ndShown=true;post('show')}}).catch(()=>{});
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
function ndClick(){if(mic)heard();else if(ndOn)stopTalk();else listen()}
function ndLoud(ms){const t=ms/1000;
  if(ndOn==='listen')return mic?mic.loud||0:0;if(ndOn!=='speak'||!voiceOut)return 0;
  if(!voiceOut.real)return voiceOut.paused?0:.35+.3*Math.sin(t*9)*Math.sin(t*3.7);
  ear.n.getFloatTimeDomainData(ear.d);let p=0;for(const y of ear.d)p+=y*y;return Math.min(1,Math.sqrt(p/ear.d.length)*5.5)}
const ndState=()=>mic?'listen':voiceOut?'speak':talking||$('#mic').classList.contains('work')?'think':'';
function stopTalk(){talking=false;if(mic)micOff();hush();micSay('Говори')}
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
