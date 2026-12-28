'use strict';
// Same interaction for the full preview and the standalone page. All author data is text.
const lessonNumber=value=>String(value).replace(/[0-9]/g,n=>'۰۱۲۳۴۵۶۷۸۹'[n]);
function lessonTime(seconds,precise=false){
  const centis=Math.round(seconds*100);
  const stamp=[Math.floor(centis/6000),Math.floor(centis/100)%60].map(n=>String(n).padStart(2,'0')).join(':');
  return lessonNumber(precise?stamp+'٫'+String(centis%100).padStart(2,'0'):stamp);
}
function lessonNode(tag,label='',name=''){
  const node=document.createElement(tag);
  node.textContent=label;
  if(name)node.className=name;
  if(tag==='button')node.type='button';
  return node;
}
function mountQuestions(video,host,rows){
  const events=new AbortController();
  const on=(target,name,handler)=>target.addEventListener(name,handler,{signal:events.signal});
  const header=lessonNode('div','','quizHeader'),counter=lessonNode('strong');
  const toggle=lessonNode('label','','quizToggle'),enabled=lessonNode('input');
  enabled.type='checkbox';enabled.checked=true;
  toggle.append(enabled,'مکث برای پرسش‌ها');
  header.append(counter,toggle);
  const stops=lessonNode('div','','quizStops'),info=lessonNode('p','','quizHelp');
  const card=lessonNode('div','','quizCard'),prompt=lessonNode('h3');
  const choices=lessonNode('div','','quizAnswers'),feedback=lessonNode('p','','quizResult');
  const actions=lessonNode('div','','quizControls'),carry=lessonNode('button','ادامهٔ درس','carry');
  const skip=lessonNode('button','رد کردن پرسش','skip'),repeat=lessonNode('button','مرور این بخش','repeat');
  const error=lessonNode('p','','quizHelp');
  feedback.setAttribute('role','status');
  error.setAttribute('role','alert');
  prompt.id=host.id+'Prompt';
  choices.setAttribute('role','group');choices.setAttribute('aria-labelledby',prompt.id);
  actions.append(carry,skip,repeat);
  card.append(prompt,choices,feedback,actions);
  host.replaceChildren(header,stops,card,info,error);
  host.hidden=false;
  let next=0,active=-1,tick=0,jumping=false;
  const epsilon=.002;
  function play(){
    error.textContent='';
    video.play().catch(e=>{
      if(e.name!=='AbortError')error.textContent='برای ادامه، دکمهٔ پخش ویدیو را بزن.';
    });
  }
  function idle(){
    active=-1;
    card.hidden=true;
    stops.hidden=!enabled.checked;
    counter.textContent=lessonNumber(rows.length)+' پرسش';
    info.textContent=enabled.checked?'برای رفتن به هر پرسش، زمان آن را انتخاب کن.':'ویدیو بدون مکث پخش می‌شود.';
    feedback.textContent='';
    choices.replaceChildren();
  }
  function seek(at,resume=true){
    if(video.readyState===0||video.error){
      error.textContent='ویدیو هنوز آمادهٔ پخش نیست.';return;
    }
    video.pause();
    idle();
    video.currentTime=at;
    if(resume)play();
  }
  rows.forEach((row,i)=>{
    const button=lessonNode('button','پرسش '+lessonNumber(i+1));
    button.append(lessonNode('time',lessonTime(row.at,true)));
    button.setAttribute('aria-label','پرسش '+lessonNumber(i+1)+'، '+lessonTime(row.at,true));
    button.onclick=()=>seek(row.at,false);
    stops.append(button);
  });
  function answer(index){
    const row=rows[active];
    if(!row||!choices.children[index])return;
    const ok=index+1===row.answer;
    for(const option of choices.children){
      option.setAttribute('aria-pressed','false');
      delete option.dataset.verdict;
    }
    const selected=choices.children[index];
    selected.setAttribute('aria-pressed','true');
    selected.dataset.verdict=feedback.dataset.verdict=ok?'right':'wrong';
    const label=ok?'درست است. ':'پاسخ درست نیست. ';
    feedback.replaceChildren(lessonNode('strong',label),lessonNode('bdi',ok?row.correct:row.incorrect));
    carry.hidden=false;skip.hidden=true;
    selected.focus();
    feedback.scrollIntoView({block:'nearest'});
  }
  function show(index){
    if(!video.paused&&!video.ended)video.pause();
    if(document.fullscreenElement===video)document.exitFullscreen().catch(()=>{});
    if(document.pictureInPictureElement===video)document.exitPictureInPicture().catch(()=>{});
    active=index;next=index+1;
    const row=rows[index];
    stops.hidden=true;
    counter.textContent='پرسش '+lessonNumber(index+1)+' از '+lessonNumber(rows.length)+' · '+lessonTime(row.at,true);
    prompt.replaceChildren(lessonNode('bdi',row.prompt));
    choices.replaceChildren(...row.options.map((text,i)=>{
      const option=lessonNode('button');
      option.setAttribute('aria-pressed','false');
      option.append(lessonNode('span',lessonNumber(i+1)),lessonNode('bdi',text));
      option.onclick=()=>answer(i);
      return option;
    }));
    feedback.textContent='';
    carry.hidden=true;skip.hidden=false;
    carry.textContent=video.ended||video.currentTime>=video.duration?'پایان درس':'ادامهٔ درس';
    info.textContent='با کلیدهای عددی پاسخ بده یا با کلید گریز از پرسش بگذر.';
    card.hidden=false;
    choices.firstChild.focus({preventScroll:true});
    host.scrollIntoView({block:'nearest'});
  }
  function check(){
    if(!enabled.checked||jumping||video.seeking||active!==-1||next>=rows.length)return;
    // Pausing exactly at duration can suppress the browser's ended transition.
    // Wait for that transition before showing a terminal question during playback.
    if(video.ended||(video.currentTime<video.duration&&video.currentTime>=rows[next].at))show(next);
  }
  function step(){
    check();
    if(!video.paused&&!video.ended)tick=requestAnimationFrame(step);
  }
  // Seek past earlier stops without queuing them. Seeking back re-arms later stops.
  function reposition(){
    if(video.seeking)return;
    jumping=false;
    idle();
    next=0;
    while(next<rows.length&&rows[next].at<video.currentTime-epsilon)next++;
    if(enabled.checked&&next<rows.length&&video.currentTime+epsilon>=rows[next].at)show(next);
  }
  function resume(){
    if(active===-1)return;
    idle();
    video.focus({preventScroll:true});
    video.scrollIntoView({block:'nearest'});
    if(video.ended||video.currentTime>=video.duration){
      check();
      if(active===-1)info.textContent='درس تمام شد. برای مرور، ویدیو را دوباره پخش کن.';
    }else play();
  }
  carry.onclick=skip.onclick=resume;
  repeat.onclick=()=>{
    if(active===-1)return;
    const from=Math.max(0,rows[active].at-8,active?rows[active-1].at+.005:0);
    video.focus();seek(from);
  };
  enabled.onchange=()=>{
    if(!enabled.checked&&active!==-1)resume();
    else{
      idle();next=0;
      while(next<rows.length&&rows[next].at<=video.currentTime+epsilon)next++;
    }
  };
  on(video,'play',()=>{
    if(active!==-1&&!video.seeking&&!jumping){video.pause();return}
    cancelAnimationFrame(tick);step();
  });
  on(video,'pause',()=>cancelAnimationFrame(tick));
  on(video,'timeupdate',check);
  on(video,'ended',check);
  on(video,'seeking',()=>{jumping=true;idle()});
  on(video,'seeked',reposition);
  on(document,'keydown',event=>{
    if(active===-1||event.altKey||event.metaKey||event.ctrlKey||event.isComposing||
       (!host.contains(event.target)&&event.target!==video))return;
    const key=event.key;
    if(key==='Escape'){
      event.preventDefault();resume();return;
    }
    if(/^[1-4۱-۴١-٤]$/.test(key)){
      event.preventDefault();answer((key.charCodeAt(0)&15)-1);return;
    }
    const item=[...choices.children].indexOf(event.target);
    if(item<0)return;
    const direction={ArrowUp:-1,ArrowDown:1,ArrowRight:-1,ArrowLeft:1}[key];
    if(direction){
      event.preventDefault();
      const size=choices.childElementCount;
      choices.children[(item+direction+size)%size].focus();
    }
  });
  idle();
  return ()=>{
    events.abort();cancelAnimationFrame(tick);
    host.replaceChildren();host.hidden=true;
  };
}

if(document.getElementById('lessonData')){
  const {questions,captions}=JSON.parse(document.getElementById('lessonData').textContent);
  const video=document.querySelector('video'),lines=document.getElementById('lines');
  const report=()=>{document.getElementById('mediaError').hidden=false};
  video.addEventListener('error',report);
  if(video.error)report();
  if(questions.length)mountQuestions(video,document.getElementById('questions'),questions);
  if(!captions.length)lines.parentElement.hidden=true;
  const buttons=captions.map(row=>{
    const button=lessonNode('button');
    button.append(lessonNode('time',lessonTime(row.start)),lessonNode('bdi',row.text));
    button.onclick=()=>{
      if(video.error){report();return}
      video.currentTime=row.start;
      video.play().catch(e=>{if(e.name!=='AbortError')video.focus()});
    };
    lines.append(button);
    return button;
  });
  let current=-1;
  video.addEventListener('timeupdate',()=>{
    const index=captions.findIndex(c=>c.start<=video.currentTime&&video.currentTime<c.end);
    if(current===index)return;
    if(current>=0)buttons[current].removeAttribute('aria-current');
    if(index>=0){
      const button=buttons[index];
      button.setAttribute('aria-current','true');
      if(!lines.matches(':hover,:focus-within')){
        const box=button.getBoundingClientRect(),area=lines.getBoundingClientRect();
        if(box.top<area.top||box.bottom>area.bottom)lines.scrollTop+=box.top-area.top-6;
      }
    }
    current=index;
  });
}
