'use strict';
const by=id=>document.getElementById(id),form=by('intake'),f=form.elements;
const fa=v=>String(v).replace(/[0-9]/g,s=>"۰۱۲۳۴۵۶۷۸۹"[s]);
const rows=[...document.querySelectorAll(".beats button")];
const screenEl=by("screen"),titleEl=by("cardTitle"),eyeEl=by("eyebrow"),pic=by("pic"),clock=by('time');
const samples={
explain:{name:"توضیح مفهوم",kicker:"یک تشبیه",head:["رابطهٔ ابزار و توانایی","هوش مصنوعی مثل برق است"],lines:["هوش مصنوعی چه کار می‌کند؟","برای فهمش یک مثال بزنیم.","برق لامپ را روشن می‌کند.","این ابزار هم به ما کمک می‌کند.","تصمیم نهایی با ماست."]},
howto:{name:"آموزش عملی",kicker:"تمرین ایمیل",head:["پیش‌نویس با هوش مصنوعی","بازبینی پیش از ارسال"],lines:["یک ایمیل کاری لازم داری؟","اول پیش‌نویس را بگیر.","نام و عددها را بررسی کن.","گیرنده را دوباره بخوان.","حالا خودت ارسال کن."]},
talk:{name:"گفت‌وگو",kicker:"در گفت‌وگو",head:["اول، شنیدن","بعد، پرسش روشن"],lines:["چطور بهتر گفت‌وگو کنیم؟","اول خوب گوش بدهیم.","بعد یک پرسش روشن بپرسیم.","این‌طور منظور هم را می‌فهمیم.","نوبت توست که گوش بدهی."]}};
function svg(g){return '<svg viewBox="0 0 266 80" aria-hidden="true" fill="none" stroke="#90eed5" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round">'+g+'</svg>'}
function art(mode,active){
 if(mode==='explain')return svg('<g stroke="#62e6c1" opacity=".8"><path d="M183 39h-24l-14-14h-29L98 43H78M181 52h-15l-11 13h-45l-10-10H79" stroke="#416276"/><path d="M183 39h-24l-14-14h-29'+(active?'L98 43H78':'')+'"/>'+(active?'<path d="M181 52h-15l-11 13h-45l-10-10H79" stroke="#ffd573"/>':'')+'<circle cx="158" cy="39" r="3" fill="#60efcb"/></g><g transform="translate(219 40)"><path d="M-19-35v70M0-35v70M19-35v70M-35-18h70M-35 0h70M-35 18h70"/><rect x="-28" y="-28" width="56" height="56" rx="8" fill="#6aecc9"/><rect x="-22" y="-22" width="44" height="44" rx="6" fill="#103342"/><path d="M-15 9l8-19L1 9M-12 3h10M10-9v18" stroke-width="4"/></g><g transform="translate(47 36)"><path d="M-10 19q0-5-7-11a21 21 0 1 1 34 0q-7 6-7 11Z" fill="'+(active?'#ffcd68':'#173545')+'" stroke="'+(active?'#ffdd8e':'#c3dce2')+'"/>'+(active?'<path d="M-28 4l-7 2M-28-14l-6-4m17-10-3-4M2-30v-4M17-29l4-4M28-13l6-3M29 4l6 2" stroke="#ffce69"/><path d="M3-17l-10 14h7l-2 12 10-14H1Z" fill="#163345" stroke="#163345"/>':'')+'<path d="M-9 25h18M-7 31H7M-2 37H2" stroke="#a4cfdf"/></g>');
 if(mode==='howto')return svg('<rect x="163" y="12" width="80" height="55" rx="10" fill="#ffce75" stroke="#ffdf92"/><path d="M165 19l37 28 39-28M165 61l24-20M241 61l-23-20" stroke="#163747"/><path d="M144 40h-38m13-12-13 12 13 12"/><g stroke="'+(active?'#73f2cd':'#7898a3')+'"><rect x="32" y="5" width="52" height="68" rx="8"/><path d="M43 20h30M43 32h30M43 44h12"/>'+(active?'<circle cx="77" cy="55" r="18" fill="#70eac7"/><path d="M68 55l7 7 11-14" stroke="#082235"/>':'')+'</g>');
 return svg('<path d="M231 22c-4-23-45-21-46 5 0 9 10 14 10 25 0 24 26 24 25 6M220 33q-1-20-18-9t5 17q10 3 2 12M167 16q-18 17 0 31M156 6q-25 22 0 51"/><path d="M123 39H98m8-9-9 9 9 9"/><g stroke="'+(active?'#ffd477':'#7898a3')+'"><path d="M18 18Q18 7 29 7H72Q83 7 83 18V50Q83 61 72 61H51L36 74V61H28Q18 61 18 50Z"/><path d="M42 25c7-15 24-2 13 7q-6 4-6 9m0 7v1"/></g>');
}
let chosenSide=false;
let t=6.8,playing=false,previous=0,frame,manualLayout=false,lastPic='',lastText='',sample;
const styles={};
const styleFor=()=>f.look.value==='auto'?({explain:'educational',howto:'workshop',talk:'minimal'})[f.goal.value]:f.look.value;
const captionsOn=()=>['synced','simple'].includes(f.cc.value);
const seconds=()=>Number(f.target.value.trim().replace(/[۰-۹٠-٩]/g,x=>String(x.charCodeAt(0)&15)));
function configure(){
 const a=styles[styleFor()], auto=f.look.value==="auto", cc=captionsOn();
 const custom=f.lengthMode.value==="target";
 by("targetField").hidden=f.target.disabled=!custom;f.target.required=custom;
 f.target.setCustomValidity(!custom||(/^[۰-۹٠-٩0-9]+$/.test(f.target.value.trim())&&seconds()>0)?"":"مدت را با عدد صحیح و بزرگ‌تر از صفر وارد کن.");
 const limited=f.directionMode.value==='restricted';
 by('phraseBox').hidden=!limited;
 f.phrases.required=limited;
 f.phrases.setCustomValidity(limited&&!f.phrases.value.trim()?"عبارت‌های عین گفتار را بنویس.":"");
 by('cutInfo').hidden=f.keepPauses.checked;
 by('captionWarning').hidden=!(cc&&f.burnt.value==='present');
 by('refNote').hidden=f.reference.value==='none';
 screenEl.style.setProperty("--accent",a.accent);screenEl.dataset.motion=a.motion;
 by("sampleLabel").textContent='نمونهٔ سبک '+a.name;
 by("styleHelp").textContent=(auto?'پیشنهاد ما «'+a.name+'» برای '+a.use+' است. ':'سبک «'+a.name+'» برای '+a.use+' مناسب است. ')+(cc?'حدود '+fa(a.words)+' واژه در هر زیرنویس'+(f.cc.value==='synced'?' با '+({color:'تأکید رنگی',lift:'حرکت واژه',underline:'خط زیر واژه'})[a.motion]:'')+'.':'زیرنویس تازه روی تصویر نمی‌آید.');
 if(f.burnt.value==='present'&&cc)by("styleHelp").textContent+=' مراقب تکرار زیرنویس قبلی باش.';
}
const cuts=[0,3,6,8.5,11,14];
function paint(){
 sample=samples[f.goal.value];
 const split=f.layout.value==="adaptive",web=f.channel.value==='web';
 const section=t<3?0:t<11?1:2, part=cuts.slice(1).findIndex(p=>p>t), i=part===-1?4:part;
 const divided=split&&section===1;const progress=divided&&t>=6;
 screenEl.style.setProperty("--speaker",f.ratio.value+"%");screenEl.classList.toggle('split',divided);
 const wide=f.shape.value==="landscape";
 for(const o of f.side.options)if(["left","right"].includes(o.value))o.hidden=o.disabled=!wide;
 if(!wide && ['left','right'].includes(f.side.value))f.side.value="top";
 screenEl.classList.toggle('wide',wide);
 screenEl.dataset.side=f.side.value;
 screenEl.classList.toggle('lateral',wide&&['left','right'].includes(f.side.value));
 screenEl.classList.toggle('short',+f.ratio.value>=53);
 by('sampleMeta').textContent=(wide?'افقی':'عمودی')+' · ۱۴ ثانیه · بی‌صدا';
 by("board").hidden=false;by("board").setAttribute("aria-hidden",String(!divided));

 const k=f.goal.value+String(progress);
 if(lastPic!==k){eyeEl.textContent=sample.kicker;titleEl.textContent=sample.head[+progress];pic.innerHTML=art(f.goal.value,progress);lastPic=k}
 const words=sample.lines[i].split(" "),active=Math.min(words.length-1,Math.floor((t-cuts[i])/(cuts[i+1]-cuts[i])*words.length));
 const n=styles[styleFor()].words, start=Math.floor(active/n)*n;
 by('caption').hidden=!captionsOn();
 const stamp=sample.name+i+":"+active+styleFor()+f.cc.value;
 if(stamp!==lastText){let sub=by("caption");sub.replaceChildren();words.slice(start,start+n).forEach((s,j)=>{const a=document.createElement("span");a.textContent=s;if(j+start===active&&f.cc.value==='synced')a.className="hot";sub.append(a)});lastText=stamp}
 rows.forEach((b,j)=>b.setAttribute("aria-pressed",String(j===section)));
 clock.value=t;by('timer').textContent=fa("00:"+String(Math.floor(t)).padStart(2,'0')+" / 00:14");
 by('playIcon').setAttribute('d',playing?'M5 4H10V20H5ZM14 4H19V20H14Z':'M6 3L21 12L6 21Z');
 by('play').setAttribute('aria-label',playing?'توقف نمونه':'پخش نمونه');
 by("splitOptions").hidden=f.side.disabled=f.ratio.disabled=!split;
 by("layoutHelp").textContent=split?'هنگام توضیح، گوینده '+fa(f.ratio.value)+'٪ از قاب را در '+f.side.selectedOptions[0].textContent+' می‌گیرد. پس از آن قاب دوباره کامل می‌شود.':'در این حالت تصویر گوینده در تمام قاب باقی می‌ماند.';

 by('helper').textContent=web?'خروجی وب، ویدیو را همراه با متن قابل کلیک نشان می‌دهد.':'این مثال فقط سبک و چیدمان را نشان می‌دهد. زمان توضیحات از گفتار اصلی انتخاب می‌شود.';
}
function stop(){playing=false;cancelAnimationFrame(frame)}

function go(at){stop();t=at;paint()}
function tick(now){t=Math.min(14,t+(now-previous)/1000);previous=now;

 if(t>=14)stop();paint();if(playing)frame=requestAnimationFrame(tick)}
by('play').onclick=()=>{if(playing){stop();paint();return}if(t>=14)t=0;playing=true;previous=performance.now();paint();frame=requestAnimationFrame(tick)};
rows.forEach(b=>b.onclick=()=>go(+b.dataset.t));clock.oninput=()=>go(+clock.value);

form.onchange=e=>{let key=e.target.name;
 if(key==="lengthMode")f.keepPauses.checked=f.lengthMode.value==="preserve";
 if(key==="keepPauses")f.lengthMode.value=f.keepPauses.checked?"preserve":"trim";
 if(key==="goal"&&!manualLayout)f.layout.value=f.goal.value==='talk'?'single':'adaptive';
 if(key==="layout")manualLayout=true;
 if(key==="side")chosenSide=true;
 if(key==="shape"&&!chosenSide)f.side.value=f.shape.value==="landscape"?"right":"top";
 configure();
 if(['goal','channel','layout','ratio','cc','look','shape','side'].includes(key))go(6.8);
};
form.addEventListener("input",e=>{if(['target','phrases'].includes(e.target.name))configure()});
form.onreset=()=>{manualLayout=false;chosenSide=false;setTimeout(()=>{configure();go(6.8)},0)};
let result,share;
form.onsubmit=e=>{e.preventDefault();stop();paint();let split=f.layout.value==='adaptive', web=f.channel.value==='web', preview=f.approval.value==='preview';
 let get=x=>x.selectedOptions[0].textContent;
 let advice={basic:"بین توضیحات تصویری فرصت بیشتری برای خواندن بگذار.",general:"فاصلهٔ معمول میان توضیحات تصویری را رعایت کن.",advanced:"در صورت نیاز، توضیحات تصویری را با فاصلهٔ کوتاه‌تری نمایش بده."};
 const look=styles[styleFor()],fx=f.audioFx.value!=='none',manual=f.directionMode.value==='restricted';
 const duration=f.lengthMode.value==='target'?fa(seconds())+' ثانیه، فقط در صورت وجود سکوت کافی':get(f.lengthMode);
 let task=[sample.name+' برای '+get(f.audience)+'، با خروجی «'+get(f.channel)+'».', f.takeaway.value.trim()?'هدف مخاطب — '+f.takeaway.value.trim():'', 'سبک «'+look.name+'»'+(f.look.value==='auto'?' بر اساس هدف پیشنهاد شده است. ':' انتخاب کاربر است. ')+advice[f.audience.value],
 'قاب '+(f.shape.value==='landscape'?'افقی':'عمودی')+' باشد.', 'مدت خروجی — '+duration+'.', 'زیرنویس — '+get(f.cc)+'.',
 split?'هنگام توضیح، گوینده '+fa(f.ratio.value)+'٪ از قاب را در '+get(f.side)+' بگیرد. سپس به نمای کامل برگرد.':'قاب کامل گوینده حفظ شود.',
 manual?'تصویر فقط برای این عبارت‌ها — '+f.phrases.value.trim().split('\n').join('، '):'انتخاب‌ها را به گفتار واقعی و معنای کل جمله پیوند بده.',
 f.reference.value!=='none'?'مرجع محلی — '+get(f.reference)+'.':'',
 web?'صفحهٔ درس با متن قابل کلیک همراه ویدیو ساخته شود.':'',
 f.keepPauses.checked?'مکث‌ها را حفظ کن.':'فقط سکوت‌های امن را کوتاه کن.',
 fx?'افکت‌ها کوتاه و کم‌صدا باشند.':'صدای اصلی را حفظ کن و افکت صوتی اضافه نکن.',f.noZoom.checked?'از نمای نزدیک دیجیتال استفاده نکن.':'',
 captionsOn()?{unknown:'پیش از چیدمان، وجود متن روی ویدیوی اصلی را بررسی کن.',present:'محدودهٔ زیرنویس قبلی را در هر دو نما بررسی کن تا متن تکراری دیده نشود.',none:'زیرنویس فارسی را با گفتار هماهنگ کن.'}[f.burnt.value]:'متن قبلی روی تصویر را حفظ کن.',
 f.notes.value.trim()?'یادداشت کاربر — '+f.notes.value.trim():''].filter(Boolean).join('\n');
 let next=preview?'اول نسخهٔ کامل با وضوح کمتر برای تأیید ساخته می‌شود.':'با همین انتخاب‌ها ادامه بده و ابهام در عدد یا مفهوم را خودکار به ادعای تصویری تبدیل نکن.';

 if(session.command==="plan")next="در این مرحله فقط طرح و تنظیمات ذخیره می‌شوند. برای اجرای آن دستور تدوین را از همین پروژه ادامه بده.";
 result={goal:f.goal.value,viewer:f.audience.value,destination:f.channel.value,requested_takeaway:f.takeaway.value.trim(),
 approval:f.approval.value,composition:f.layout.value,speaker_percent:split?+f.ratio.value:null,
 speaker_position:split?f.side.value:null,orientation:f.shape.value,notes:f.notes.value.trim(),
 embedded_captions:f.burnt.value,preserve_pauses:f.keepPauses.checked,sound_effects:fx,allow_zoom:!f.noZoom.checked,
 style:f.look.value,captions:f.cc.value,duration_policy:f.lengthMode.value,target_seconds:f.lengthMode.value==='target'?seconds():null,
 reference_intent:f.reference.value,direction:f.directionMode.value,phrases:manual?f.phrases.value.split('\n').map(s=>s.trim()).filter(Boolean):[]};
 by('apply').textContent=session.command==='plan'?'ثبت طرح تدوین':preview?'ساخت پیش‌نمایش واقعی':'ساخت خروجی نهایی';
 share=task+'\n'+next;by('summary').textContent=task;by('next').textContent=next;status('');by('plan').showModal();by('plan').scrollTop=0};

const dialog=by('plan'), video=by('video'), token=location.hash.slice(1);
let session, busy=false, blobURL;
function status(value,failed=false) {
 by('status').className=failed?'error':busy?'busy':'';
 by('status').textContent=value;
 if(failed)by('status').scrollIntoView({block:'nearest'});
}
function lock(value){
 busy=value;
 for(const el of dialog.querySelectorAll('button'))el.disabled=value;
 dialog.setAttribute('aria-busy',String(value));
}
function restore(x) {
 const fields={goal:x.goal,audience:x.viewer,channel:x.destination,takeaway:x.requested_takeaway,
 approval:x.approval,layout:x.composition,ratio:String(x.speaker_percent??50),shape:x.orientation,
 side:x.speaker_position||(x.orientation==='landscape'?'right':'top'),notes:x.notes,burnt:x.embedded_captions,
 look:x.style,cc:x.captions,lengthMode:x.duration_policy,target:x.target_seconds?fa(x.target_seconds):'',
 reference:x.reference_intent,directionMode:x.direction,phrases:x.phrases.join('\n'),audioFx:x.sound_effects?'sparse':'none'};
 for(const [name,value] of Object.entries(fields))f.namedItem(name).value=value;
 f.keepPauses.checked=x.preserve_pauses; f.noZoom.checked=!x.allow_zoom;
 for(const option of f.reference.options)option.disabled=option.value==='framing'?!session.has_framing:
   option.value!=='none'&&!session.has_reference;
 by("refUnavailable").hidden=session.has_reference;
 if(f.directionMode.value==='restricted'||x.notes||!x.allow_zoom||x.embedded_captions!=='unknown'||x.reference_intent!=='none')
   document.querySelector("details").open=true;
 manualLayout=session.command==='render'||session.prefilled||!!result;chosenSide=manualLayout;
 configure();go(6.8);
}
async function request(payload,media=false){
 const r=await fetch(media?'/preview':'/session',{method:'POST',credentials:'omit',
   headers:{'Content-Type':'application/json','X-PVE-Session':token},body:JSON.stringify(payload)});
 if(!r.ok){const err=await r.json();throw new Error(err.error)}
 return media?r.blob():r.json();
}
function resetProof(){
 video.pause();video.removeAttribute('src');video.load();
 if(blobURL){URL.revokeObjectURL(blobURL);blobURL=null}
}
function mode(name){
 const proof=name==='preview', formMode=name==='form';
 by('proof').hidden=!proof;
 by('outcome').hidden=!(proof||name==='done'&&session.applied);
 if(!by('outcome').hidden){
   const a=session.applied;
   by('effective').textContent='سبک '+styles[a.style].name+' · '+fa(Math.round(a.duration*10)/10).replace('.','٫')+' ثانیه · '+
     fa(a.panel_count)+' نمای دونیمه · '+fa(a.sound_count)+' افکت صوتی';
   by('warnings').replaceChildren(...session.warnings.map(x=>{const el=document.createElement('li');el.textContent=x;return el}));
 }
 for(const key of ['close','apply','copy','next','summary'])by(key).hidden=!formMode;
 for(const key of ['approve','revise','cancelReview'])by(key).hidden=!proof;
 by('download').hidden=!formMode&&!proof;
 by('plTitle').firstChild.textContent=proof?'پیش‌نمایش ویدیوی شما ':formMode?'برنامهٔ تدوین ':
    name==='closed'?'تدوین لغو شد ':session.command==='plan'?'طرح ذخیره شد ':'خروجی آماده است ';
}
async function run(action){
 if(busy)return;
 lock(true);
 const terminal=action==='cancel';
 status(terminal?'در حال پایان دادن به نشست…':action==='revise'?'بازگشت به فرم…':
    action==='approve'?'در حال ساخت خروجی تأییدشده…':'در حال بررسی و پردازش ویدیو…');
 let seen=false;
 try{
   const payload={action,nonce:session.nonce};
   if(action==='apply')payload.settings=result;
   if(action==='approve')video.pause();
   session=await request(payload);
   mode(session.state);
   if(session.state==='form'){
     resetProof();restore(session.settings);dialog.close();status('');return;
   }
   if(!dialog.open)dialog.showModal();
   if(session.state==='preview'){
     by('approve').hidden=true;
     const blob=await request({nonce:session.nonce},true);
     blobURL=URL.createObjectURL(blob);video.src=blobURL;
     await new Promise((ok,fail)=>{
       video.onloadeddata=ok;video.onerror=()=>fail(new Error('پخش نمونه ممکن نشد. به تنظیمات برگردید.'));
       video.load();
     });
     by('approve').hidden=false;seen=true;
     status('پیش از تأیید، ویدیو و صدا را بررسی کن. برای تغییر انتخاب‌ها به فرم برگرد.'+
        (session.pending?' تعداد موارد بازبینی در گزارش تدوین — '+fa(session.pending):''));
     dialog.scrollTop=0;video.focus({preventScroll:true});
   }else{
     resetProof();
     status(session.state==='closed'?'خروجی نهایی ساخته نشد. اکنون می‌توانی صفحه را ببندی.':
       session.command==='plan'?'طرح و تنظیمات در پوشهٔ پروژه ذخیره شدند. اکنون می‌توانی صفحه را ببندی.':
       'ویدیو در پوشهٔ خروجی پروژه ذخیره شد. اکنون می‌توانی صفحه را ببندی.\n'+'renders/'+session.folder);
   }
 }catch(err){
   status(err.message==='Failed to fetch'?'ارتباط محلی قطع شد. پیش از تلاش دوباره وضعیت پروژه را بررسی کن.':err.message,true);
 }finally{
   lock(false);by('status').classList.remove('busy');
   if(seen)video.focus({preventScroll:true});
 }
}
by('apply').onclick=()=>run('apply');
by('approve').onclick=()=>run('approve');
by('revise').onclick=()=>run('revise');
by('cancelReview').onclick=by('cancel').onclick=()=>run('cancel');
by('close').onclick=()=>dialog.close();
dialog.oncancel=e=>{if(busy||session.state!=='form')e.preventDefault()};
by('download').onclick=()=>{
 const obj={schema:'pve-brief/1',source_sha256:session.source_sha256,settings:result};
 const a=document.createElement('a');
 const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));
 a.href=url;a.download='edit-brief.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),4000);
};
by('copy').onclick=async()=>{try{await navigator.clipboard.writeText(share);status('متن کپی شد.')}
 catch{const range=document.createRange();range.setStartBefore(by('summary'));range.setEndAfter(by('next'));
 const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);status('متن انتخاب شد. از گزینهٔ کپی مرورگر استفاده کن.')}};
window.addEventListener('pagehide',()=>{
 if(!busy&&session&&['form','preview'].includes(session.state)){
   fetch('/session',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json','X-PVE-Session':token},
    body:JSON.stringify({action:'cancel',nonce:session.nonce})}).catch(()=>{});
 }
});
(async()=>{
 try{
   session=await request({action:'load'});
   if(session.state!=='form')throw new Error('این نشست در صفحهٔ دیگری در حال اجراست.');
   Object.assign(styles,session.styles);
   by('sourceName').textContent=session.source.name;
   by('seconds').textContent=fa(session.source.seconds).replace('.','٫')+' ثانیه';
   if(session.command==='plan')by('purpose').textContent='در این مرحله تنظیمات و طرح ذخیره می‌شوند. پس از بررسی متن، ویدیوی واقعی را از همین پروژه بساز.';
   form.inert=false;
   restore(session.settings);
   by('summaryBtn').disabled=false;
 }catch{
   by('notice').hidden=false;by('notice').textContent='این صفحه به نشست محلی فعال نیاز دارد. آن را از طریق مهارت باز کن.';
   form.inert=true;
 }
})();
