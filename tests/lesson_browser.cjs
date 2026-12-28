/* Real playback, native seeks, keyboard focus and the shared preview controls. */
const assert=require('node:assert/strict');

async function responsive(page,container){
  for(const width of [320,390,768,930,1280]){
    await page.setViewport({width,height:820});
    assert.ok(await page.evaluate(el=>{
      const root=document.documentElement;
      return root.scrollWidth<=innerWidth+1&&[...document.querySelectorAll(el)].every(n=>n.scrollWidth<=n.clientWidth+1);
    },container),'Overflow at '+width+' in '+container);
  }
}

async function author(page,{choose,clickRadio,submit,check}){
  await choose('channel','web');await choose('look','minimal');
  await clickRadio('goal','talk');await choose('cc','none');
  await page.type('#message','جلسهٔ نمونه');
  await page.click('#questionEditor summary');
  await page.click('#saveQuestion');
  assert.equal(await page.$eval('#questionStatus',s=>s.dataset.error),'true');
  await responsive(page,'#questionEditor');
  const write=async(id,value)=>page.$eval('#'+id,(e,text)=>{
    e.value=text;e.dispatchEvent(new Event('input',{bubbles:true}));
  },value);
  const add=async(word,title)=>{
    await page.select('#questionWord',word);
    await write('questionText',title);
    await write('option1','زمان');await write('option2','دقت');
    await page.select('#rightAnswer','2');
    await write('feedbackRight','میزان دقت مهم است.');
    await write('feedbackWrong','پاسخ را با نمونه مقایسه کن.');
    await page.click('#saveQuestion');
  };
  await add('w4','دومین پرسش');
  await add('w2','پرسش نخست');
  await add('w6','پرسش پایانی');
  await add('w6','تکراری');
  assert.equal(await page.$eval('#questionStatus',s=>s.dataset.error),'true');
  await page.click('#summaryBtn');
  assert.equal(await page.$eval('#plan',p=>p.open),false);
  await page.click('#stopQuestion');
  await page.click('#questionList li button:first-of-type');
  await write('questionText','ملاک کدام است؟');
  await page.click('#saveQuestion');
  assert.equal(await page.$eval('#questionList',l=>l.children.length),3);
  await choose('channel','course');
  assert.equal(await page.$eval('#noQuestions',n=>n.hidden),false);
  await choose('channel','web');
  if(process.env.PVE_QUESTION_SHOT){
    await page.$eval('#questionEditor',el=>el.scrollIntoView({block:'start'}));
    await page.screenshot({path:process.env.PVE_QUESTION_SHOT});
  }
  await submit();
  await check('#approve:not([hidden]):enabled');
  assert.equal(await page.$eval('#proofQuestions .quizStops',n=>n.children.length),3);
  await page.click('#proofQuestions .quizStops button');
  await page.waitForSelector('#proofQuestions .quizAnswers button',{timeout:5000});
  await page.keyboard.press('1');
  assert.equal(await page.$eval('.quizResult',n=>n.dataset.verdict),'wrong');
  await responsive(page,'#plan,#proofQuestions');
  await page.click('#revise');await check('#plan:not([open])');
  assert.equal(await page.$eval('#questionList',l=>l.children.length),3);
  await page.click('#questionList li button:last-child');
  assert.equal(await page.$eval('#questionList',l=>l.children.length),2);
  await add('w2','ملاک کدام است؟');
  await submit();await check('#approve:not([hidden]):enabled');
  await page.click('#proofQuestions .quizStops button');
  await page.waitForSelector('#proofQuestions .quizAnswers button',{timeout:5000});
  await page.keyboard.press('2');
  assert.equal(await page.$eval('.quizResult',n=>n.dataset.verdict),'right');
  await page.click('#approve');await check('#plan #approve[hidden]:enabled');
  assert.match(await page.$eval('#status',n=>n.textContent),/lesson.html/);
}

async function offline(page,url){
  const wait=fn=>page.waitForFunction(fn,{timeout:6500});
  const visible=async title=>{
    await page.waitForFunction(s=>document.querySelector('.quizAnswers button')&&
      document.querySelector('.quizCard h3').textContent===s,{timeout:6500},title);
    assert.equal(await page.$eval('video',v=>v.paused),true);
  };
  const time=()=>page.$eval('video',v=>v.currentTime);
  const play=()=>page.$eval('video',v=>v.play());
  const seek=async to=>{
    await page.$eval('video',(v,t)=>new Promise(resolve=>{
      v.addEventListener('seeked',()=>resolve(),{once:true});v.currentTime=t;
    }),to);
  };
  const checkChoice=async (value,label)=>{
    assert.equal(await page.$eval('.quizResult',p=>p.dataset.verdict),value);
    assert.ok((await page.$eval('.quizResult',p=>p.textContent)).includes(label));
  };
  const first='ملاک کدام است؟',second='دومین پرسش',last='پرسش پایانی';
  try{
    await page.goto(url.href);
    await page.evaluate(()=>document.fonts.ready);
    if(process.argv[4]==='missing'){
      await wait(()=>!document.querySelector('#mediaError').hidden);
      return;
    }
    await wait(()=>document.querySelector('video').readyState>=1);
    if(process.argv[4]==='portrait'){
      const literal='</script><script>window.marker=77</script><img src=x>';
      assert.equal(await page.$eval('h1',n=>n.textContent),literal);
      assert.equal(await page.$eval('video',v=>v.videoHeight>v.videoWidth),true);
      await page.click('.quizStops button');await visible(literal);
      await page.keyboard.press('3');await checkChoice('right','میزان دقت');
      await responsive(page,'.pveQuiz,.quizAnswers button,#lines');
      assert.equal(await page.evaluate(()=>!!window.marker||!!document.querySelector('img')),false);
      return;
    }
    assert.equal(await page.$eval('.quizStops',n=>n.children.length),3);
    assert.deepEqual(await page.evaluate(()=>{
      // A timeupdate may reach duration one tick before the native ended transition.
      const host=document.createElement('section');
      const player=Object.assign(new EventTarget(),{
        currentTime:4,duration:4,ended:false,seeking:false,paused:false,pause(){this.paused=true}
      });
      const stop=mountQuestions(player,host,[{at:4,prompt:'آخر',options:['الف','ب']}]);
      player.dispatchEvent(new Event('timeupdate'));
      const before=[player.paused,host.querySelector('.quizCard').hidden];
      player.ended=player.paused=true;
      player.dispatchEvent(new Event('ended'));
      const after=host.querySelector('.quizCard').hidden;
      stop();
      return [...before,after];
    }),[false,true,false]);
    await page.$eval('video',v=>{v.muted=true});
    await play();await visible(first);
    assert.ok(Math.abs((await time())-.94)<.2,'Pause near the real word end');
    assert.equal(await page.evaluate(()=>document.activeElement===document.querySelector('.quizAnswers button')),true);
    await page.keyboard.press('Enter');await checkChoice('wrong','با نمونه');
    await page.keyboard.press('ArrowDown');await page.keyboard.press('Space');await checkChoice('right','میزان دقت');
    await responsive(page,'.pveQuiz,.quizAnswers button,#lines');
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(()=>document.activeElement.className),'carry');
    await page.keyboard.press('Enter');
    await visible(second);
    await page.click('.repeat');
    await wait(()=>!document.querySelector('video').paused);
    assert.ok(await time()<2);
    await visible(second);
    await page.keyboard.press('Escape');
    await visible(last);
    await page.click('.skip');
    await wait(()=>document.querySelector('video').ended);
    await play();await visible(first);
    await page.click('.skip');await visible(second);
    await seek(.25);
    assert.equal(await page.$eval('.quizCard',n=>n.hidden),true);
    await play();await visible(first);
    await page.evaluate(()=>document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'۲',bubbles:true})));
    await checkChoice('right','میزان دقت');
    await seek(3.2);
    await play();await visible(last);
    await page.click('.quizAnswers button');
    await page.click('.carry');
    await wait(()=>document.querySelector('video').ended);
    await seek(0);
    await page.click('.quizStops button:nth-child(2)');await visible(second);
    await page.click('.quizToggle input');
    await wait(()=>document.querySelector('video').ended);
    await page.click('#lines button');
    await wait(()=>!document.querySelector('video').paused);
    await wait(()=>document.querySelector('video').currentTime>1.2);
    assert.equal(await page.$eval('.quizCard',n=>n.hidden),true);
    await page.click('.quizToggle input');
    await visible(second);
    await page.click('#lines button');await visible(first);
    assert.equal(await page.evaluate(()=>document.querySelector('header a').getAttribute('href')),'video.mp4');
    assert.equal(await page.evaluate(()=>!!window.marker||!!document.querySelector('img')),false);
  }catch(error){
    const state=await page.evaluate(()=>{
      const v=document.querySelector('video');
      return {time:v.currentTime,paused:v.paused,end:v.ended,duration:v.duration,
        question:document.querySelector('h3')?.textContent,hidden:document.querySelector('.quizCard')?.hidden,
        focus:document.activeElement?.className};
    });
    throw new Error(error.stack+' '+JSON.stringify(state));
  }
}
module.exports={author,offline};
