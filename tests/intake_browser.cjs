/* Drive only the loopback session started by release_120.py. */
const {createRequire} = require('node:module');
const {join} = require('node:path');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const pp = createRequire(join(__dirname,'../skills/persian-video-editor/package.json'))('puppeteer-core');
const chrome = process.env.PVE_CHROME || process.env.CHROME_PATH ||
  [process.env.PROGRAMFILES,process.env['PROGRAMFILES(X86)'],process.env.LOCALAPPDATA].filter(Boolean)
  .flatMap(root=>[root+'/Google/Chrome/Application/chrome.exe',root+'/Microsoft/Edge/Application/msedge.exe'])
  .concat(['/usr/bin/google-chrome','/usr/bin/chromium','/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'])
  .find(x=>fs.existsSync(x));
const offline=process.argv[2]==='offline';
const url=offline ? require('node:url').pathToFileURL(process.argv[3]) : new URL(fs.readFileSync(0,'utf8').trim());
if(!offline){
  assert.equal(url.hostname,'127.0.0.1');
  assert.equal(url.protocol,'http:');
}
(async()=>{
  const browser = await pp.launch({executablePath:chrome,headless:true,args:['--disable-background-networking']});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e=>errors.push(e.message));
    await page.setRequestInterception(true);
    page.on('request',req=>{
      const target = new URL(req.url());
      const allowed=offline ? [url.href,new URL('video.mp4',url).href].includes(target.href) : target.origin===url.origin;
      if (allowed || target.protocol==='data:')return req.continue();
      errors.push('Non-local request');return req.abort();
    });
    if(offline){
      await page.setOfflineMode(true);
      await require('./lesson_browser.cjs').offline(page,url);
      assert.deepEqual(errors,[]);
      return;
    }
    const check = async selector=>{
      try {
        await page.waitForFunction(s=>document.querySelector(s)||document.querySelector('#status.error'),{timeout:60000},selector);
        assert.equal(await page.$eval('#status',s=>s.matches('.error')?s.textContent:''),'');
        assert.deepEqual(errors,[]);
      } catch(e) {throw new Error([selector,...errors,e.message].join(' / '))}
    };
    const choose = (key,value)=>page.select('select[name='+key+']',value);
    const clickRadio = (key,value)=>page.$eval('input[name='+key+'][value='+value+']',el=>el.click());
    const submit = async()=>{
      await page.click('#summaryBtn');
      await check('#plan[open] #apply:enabled:not([hidden])');
      await page.click('#apply');
    };
    await page.setViewport({width:1320,height:940});
    await page.goto(url.href,{waitUntil:'networkidle0'});
    assert.deepEqual(errors,[]);
    assert.equal(await page.$eval('#summaryBtn',el=>el.disabled),false);
    assert.equal(await page.$eval('select[name=reference]',el=>el.options[1].disabled),true);
    if(['bare','partial'].includes(process.argv[2])){
      const partial=process.argv[2]==='partial';
      assert.equal(await page.$eval('select[name=look]',el=>el.value),partial?'educational':'auto');
      assert.equal(await page.$eval('input[name=shape]:checked',el=>el.value),partial?'portrait':'landscape');
      assert.equal(await page.$eval('input[name=approval]:checked',el=>el.value),'preview');
      if(partial){
        assert.equal(await page.$eval('select[name=audioFx]',el=>el.value),'none');
        await choose('channel','course');
        await submit();
        await check('#plan #apply[hidden]:enabled');
        assert.match(await page.$eval('#status',el=>el.textContent),/طرح و تنظیمات/);
      }else{
        await page.click('#cancel');
        await check('#plan[open] #apply[hidden]:enabled');
        assert.match(await page.$eval('#status',el=>el.textContent),/خروجی نهایی ساخته نشد/);
      }
      assert.deepEqual(errors,[]);
      return;
    }
    if(process.argv[2]==='questions'){
      await require('./lesson_browser.cjs').author(page,{choose,clickRadio,submit,check});
      assert.deepEqual(errors,[]);
      return;
    }
    if(process.argv[2]==='resume'){
      assert.equal(await page.$eval('select[name=ratio]',el=>el.value),'60');
      assert.equal(await page.$eval('input[name=noZoom]',el=>el.checked),true);
      assert.equal(await page.$eval('#rangeList',el=>el.childElementCount),1);
      await page.click('#rangeList li button:last-child');
      await page.$eval('input[name=groupPanels]',el=>el.click());
      await clickRadio('shape','portrait');await choose('side','top');await choose('ratio','40');
      await clickRadio('approval','auto');
      await choose('lengthMode','target');
      await page.type('input[name=target]','۲');
      await submit();
      await page.waitForSelector('#status.error',{timeout:15000});
      assert.match(await page.$eval('#status',el=>el.textContent),/سکوت/);
      await page.click('#close');
      await choose('lengthMode','preserve');
      await submit();
      await check('#plan #apply[hidden]:enabled');
      assert.match(await page.$eval('#status',el=>el.textContent),/ذخیره شد/);
      assert.deepEqual(errors,[]);
      return;
    }
    for(const width of [320,390,960,1320]){
      await page.setViewport({width,height:940});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1), 'Overflow at '+width);
    }
    await clickRadio('shape','landscape');
    await choose('side','bottom');await choose('ratio','57');
    await page.click('input[name=groupPanels]');
    await choose('channel','web');await choose('look','workshop');
    await choose('audioFx','none');await choose('cc','sidecar');
    await page.$eval('input[name=noZoom]',el=>el.click());
    await page.type('#message','بداند چطور یک پرونده را باز کند.');
    await page.$eval('textarea[name=notes]',el=>{el.value='این یک یادداشت است.'});
    if(process.env.PVE_INTAKE_SHOT){
      await page.evaluate(async()=>{
        document.activeElement.blur();window.scrollTo({top:0,behavior:'instant'});
        await document.fonts.ready;
        await Promise.all(document.getAnimations().map(anim=>anim.finished.catch(()=>{})));
      });
      await page.screenshot({path:process.env.PVE_INTAKE_SHOT,fullPage:true});
    }
    await page.$eval('#message',el=>{el.value='درس <b>یک</b>'});
    await submit();
    await check('#approve:not([hidden]):enabled');
    assert.deepEqual(await page.$eval('#video',v=>[v.videoWidth,v.videoHeight,v.readyState>=2]),[960,540,true]);
    await check('#wordReview:not([hidden])');
    assert.equal(await page.$eval('#focusWord',el=>el.options.length),6);
    await page.type('#findWord','غایب');
    assert.equal(await page.$eval('#playWindow',el=>el.disabled),true);
    await page.$eval('#findWord',el=>{el.value='فايل';el.dispatchEvent(new Event('input'))});
    assert.equal(await page.$eval('#focusWord',el=>el.value),'w3');
    await page.$eval('#findWord',el=>{el.value='w۳';el.dispatchEvent(new Event('input'))});
    assert.equal(await page.$eval('#focusWord',el=>el.value),'w3');
    await page.setViewport({width:360,height:740});
    assert.ok(await page.$eval('#plan',el=>el.scrollWidth<=el.clientWidth+1),'Modal overflow');
    await page.setViewport({width:1320,height:940});
    await page.$eval('#video',v=>{v.muted=true});
    await page.click('#playWindow');
    await page.waitForFunction(()=>document.querySelector('#video').currentTime>.08);
    await page.$eval('#video',v=>v.pause());
    await page.click('#playAll');
    await page.waitForFunction(()=>!document.querySelector('#video').paused);
    await page.$eval('#video',v=>v.pause());
    await page.click('#revise');await check('#plan:not([open])');
    assert.equal(await page.$eval('input[name=groupPanels]',el=>el.checked),true);
    assert.equal(await page.$eval('select[name=ratio]',el=>el.value),'57');
    assert.equal(await page.$eval('select[name=side]',el=>el.value),'bottom');
    await choose('ratio','60');
    await page.click('#rangeEditor summary');
    await page.select('#rangeRatio','60');await page.select('#rangeSide','bottom');
    await page.select('#rangeStart','w5');await page.select('#rangeEnd','w1');
    await page.click('#saveRange');
    assert.equal(await page.$eval('#rangeList',el=>el.childElementCount),0);
    await page.select('#rangeStart','w1');await page.select('#rangeEnd','w6');
    await page.click('#saveRange');
    await page.click('#saveRange');
    assert.equal(await page.$eval('#rangeList',el=>el.childElementCount),1);
    assert.equal(await page.$eval('#rangeStatus',el=>el.dataset.error),'true');
    await page.click('#rangeList li button:first-of-type');
    await page.select('#rangeFade','10');await page.click('#saveRange');
    assert.equal(await page.$eval('input[name=groupPanels]',el=>el.disabled),true);
    if(process.env.PVE_RANGE_SHOT){
      await page.$eval('#rangeEditor',el=>el.scrollIntoView({block:'center',behavior:'instant'}));
      await page.screenshot({path:process.env.PVE_RANGE_SHOT});
    }
    await submit();
    await check('#approve:not([hidden]):enabled');
    await page.click('#approve');
    await check('#plan #approve[hidden]:enabled');
    assert.match(await page.$eval('#status',el=>el.textContent),/ذخیره شد/);
    assert.deepEqual(errors,[]);
  } finally {await browser.close()}
})().catch(err=>{console.error(err.message);process.exitCode=1});
