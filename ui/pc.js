// "Computer" in the menu opens a new chat in which the agent uses other programs. A click writes the sentence, and the user can change it.
let pcChat=false,pcTimer=0;
const PC=[['Какво виждаш?','Гледа екрана и ти казва','Какво виждаш на екрана?'],['Отвори сайт','В твоя браузър','Отвори YouTube'],['Намери нещо','Търси вместо теб','Намери в YouTube клип с дъжд и пиано'],
 ['Напиши бележка','Пише в друга програма','Отвори Notepad и напиши списък за пазар: мляко, яйца и хляб'],['Сметни','Ползва калкулатора','Отвори калкулатора и сметни 348 по 27'],['Помогни ми','Обяснява програмата пред теб','Обясни ми какво е отворено на екрана и къде да натисна, за да започна']];
function openPc(){fxChat=false;pcChat=true;chat=null;ver=-1;live=null;document.body.classList.remove('arch');draw(null);chats();$('#text').focus()}
async function drawPc(log){document.body.classList.remove('home');idle();clearTimeout(pcTimer);
  let c;try{c=await api('/api/settings')}catch(x){return note(x.message)}
  if(!pcChat||chat)return;const w=c.wing||{},s=c.servers.find(x=>x.wing),e=el('div','msg'),g=el('div','pcgrid');log.replaceChildren(e);
  e.append(tl('b','cue','Студио'));
  if(!s){e.append(tl('p','','Тук агентът работи на компютъра ти вместо теб: отваря програми и сайтове, цъка и пише. Казваш му го с думи или с глас.'),tl('p','','Първо добави управлението на компютъра. Прави го Wingmode, свободна програма на fursonek.'));
    if(w.error)e.append(el('p','err',T(w.error)));
    if(w.on){e.append(el('p','',Math.round(w.done/1e6)+' / '+w.mb+' MB'));pcTimer=setTimeout(()=>drawPc(log),1000)}
    else{const b=el('button','main',w.here?T('Добави'):T('Добави ({g} MB)',{g:w.mb}));b.type='button';b.onclick=()=>api('/api/server/wing',{}).then(()=>drawPc(log),x=>note(x.message));e.append(b)}}
  else if(s.state==='on'){e.append(tl('p','','Избери нещо или кажи какво да направя на компютъра ти:'));
    PC.forEach(([n,d,t])=>{const b=el('button');b.type='button';b.append(tl('b','',n),tl('span','',d),el('i','',T(t)));b.onclick=()=>{$('#text').value=T(t);grow();$('#text').focus()};g.append(b)});e.append(g)}
  else{e.append(tl('p','',s.state==='starting'?'Управлението на компютъра се пуска…':'Управлението на компютъра е изключено.'));
    if(s.state==='starting')pcTimer=setTimeout(()=>drawPc(log),1000);
    else{if(s.error)e.append(el('p','err',T(s.error)));const b=tl('button','main','Включи');b.type='button';b.onclick=()=>api('/api/server/set',{name:s.name,on:true}).then(()=>drawPc(log),x=>note(x.message));e.append(b)}}
  e.append(tl('p','dim','Esc два пъти го спира веднага. Пита те на екрана, преди да започне и преди да изпрати, плати или изтрие нещо.'));
  if(s&&c.sight===false){const p=tl('p','dim','Сега вижда само бутони и текст. За да вижда и картината, добави „Очи за екрана“ (1,7 GB) от Настройки, Инсталиране. ');const b=tl('button','','Отвори');b.type='button';b.onclick=()=>openSet('setup');p.append(b);e.append(p)}
  log.scrollTop=0}
