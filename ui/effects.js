// "Effects" in the menu opens a new chat in which the studio shows what it can compute. A click writes the sentence, and the user can change it.
let fxClip='';
const FX=[['title','Заглавие','Големи думи с линия',()=>T('Сложи заглавие „{t}“ {c}, с втори ред {s}',{t:T('МОЯТ ФИЛМ'),c:fxOn(),s:'NoiraDEVIL'})],
 ['fire','Огън','Истински пресметнат пламък',()=>T('Сложи огън отдясно {c}',{c:fxOn()})],['lightning','Мълния','Удря няколко пъти',()=>T('Сложи червени мълнии отляво {c}',{c:fxOn()})],['embers','Искри','Бавно се издигат',()=>T('Сложи сини искри {c}',{c:fxOn()})],
 ['ring','Метален пръстен','3D предмет, който се върти',()=>T('Направи златен пръстен, който се върти, 5 секунди')],['ball','Лъскава топка','3D предмет в тъмно студио',()=>T('Направи червена лъскава топка, 5 секунди')],['crystal','Кристал','3D стъкло, което пречупва светлината',()=>T('Направи кристал, който се върти, 5 секунди')],
 ['chart','Графика','Стълбовете растат',()=>T('Направи графика „Гледания“: понеделник 120, вторник 300, сряда 520')],['credits','Финални надписи','Вървят нагоре като в кино',()=>T('Сложи финални надписи след последния клип: История NoiraDEVIL, Музика NoiraDEVIL')],['lines','Редове текст','Идват един след друг',()=>T('Сложи {c} три реда текст един след друг: ',{c:fxOn()})]];
const fxOn=()=>fxClip?T('на {f}',{f:fxClip}):T('на последния клип');
function openFx(f){fxClip=typeof f==='string'?f:'';fxChat=true;pcChat=false;chat=null;ver=-1;live=null;document.body.classList.remove('arch');draw(null);chats();$('#text').focus()}
function drawFx(log){document.body.classList.remove('home');if(!fxClip)idle();
  const e=el('div','msg'),g=el('div','fxgrid');e.append(tl('b','cue','Студио'),tl('p','','Тук правя неща с код, без генериране. Избери нещо или ми напиши какво искаш:'));
  FX.forEach(([k,n,d,s])=>{const b=el('button'),i=el('img');i.src='/ui/fx_'+k+'.webp';i.alt='';b.type='button';b.append(i,tl('b','',n),tl('span','',d));b.onclick=()=>{const t=s();$('#text').value=t;grow();$('#text').focus();$('#text').setSelectionRange(t.length,t.length)};g.append(b)});e.append(g);log.append(e);log.scrollTop=0}
