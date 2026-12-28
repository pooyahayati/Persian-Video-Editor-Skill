// Transparent, deterministic overlay. The page has no network access or file URL.
import {spawn} from "node:child_process";
import {existsSync, readFileSync, writeFileSync} from "node:fs";
import {dirname,join,isAbsolute} from "node:path";
import {once} from "node:events";
import puppeteer from "puppeteer-core";

const [input, output] = process.argv.slice(2);

const chrome = process.env.PVE_CHROME || process.env.CHROME_PATH || [
  ...[process.env.PROGRAMFILES, process.env["PROGRAMFILES(X86)"], process.env.LOCALAPPDATA]
     .filter(Boolean).flatMap(root => [root+"/Google/Chrome/Application/chrome.exe",root+"/Microsoft/Edge/Application/msedge.exe"]),
  "/usr/bin/google-chrome","/usr/bin/chromium","/usr/bin/chromium-browser",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
].find(x => x && existsSync(x));
if (!chrome || !isAbsolute(chrome) || !existsSync(chrome) ||
    (process.platform==="win32" && !/\.exe$/i.test(chrome)))
  throw Error("Set PVE_CHROME to a valid Chrome or Edge executable");
const diagnostic=input==="--doctor";
const plan = diagnostic ? {
  width:360,height:640,frames:6,fps:30,events:[],style:"educational",position:"bottom",
  layout:"classic",motion:"color",captions:[{start:0,end:.2,words:[{text:"آزمون فارسی",start:0,end:.2}]}]
} : JSON.parse(readFileSync(input, "utf8"));
const font = readFileSync(new URL("../assets/Vazirmatn-VF.woff2",import.meta.url)).toString("base64");
const css = readFileSync(new URL("overlay.css",import.meta.url),"utf8");
const browser = await puppeteer.launch({executablePath:chrome, headless:true, pipe:true,
  args:["--disable-background-networking","--disable-sync","--disable-default-apps"]});

async function setup(p, face) {
  const font = new FontFace("Vazir","url(data:font/woff2;base64,"+face+")", {weight:"100 900"});
  await font.load();
  document.fonts.add(font);
  await document.fonts.ready;
  if (font.status!=="loaded" || !document.fonts.check("750 56px Vazir","آزمون فارسی"))
    throw Error("Vazirmatn failed to load");
  document.body.className = [p.style,p.position,p.layout,p.motion].join(" ");
  if(p.accent) document.querySelector("main").style.setProperty("--color",p.accent);
  const wide=p.orientation==="landscape";
  const W=wide?1920:1080, H=wide?1080:1920;
  document.body.classList.toggle("wide",wide);
  const main=document.querySelector("main");
  main.style.transform="scale("+(p.width/W)+")";
  const divider=document.createElement("div");
  divider.className="divider";
  main.prepend(divider);
  const captions = document.querySelector("#caption"), visual = document.querySelector("#visual");
  const aux=document.createElement("div");
  aux.id="aux";
  visual.after(aux);
  function el(parent, tag, klass, text) {
    const n = document.createElement(tag);
    n.className=klass;
    if (text !== undefined) n.textContent = text;
    parent.append(n);
    return n;
  }
  function fit(node, max) {
    let size = parseFloat(getComputedStyle(node).fontSize);
    while ((node.scrollWidth>node.clientWidth+1 || node.scrollHeight>max) && size>36) {
      size -= 2;
      node.style.fontSize=size+"px";
    }
    if (node.scrollHeight>max || node.scrollWidth>node.clientWidth+1)
      throw Error("Text too long: shorten a caption or graphic");
  }
  function number(n) { return n.toLocaleString("fa-IR",{maximumFractionDigits:4}); }
  function illustration(event,visual) {
    const paths={
      clock:"M32 6a26 26 0 1 1 0 52a26 26 0 1 1 0-52 M32 16v17l11 6",
      search:"M27 7a20 20 0 1 1 0 40a20 20 0 1 1 0-40 M42 42l15 15 M17 30l7 6 13-16",
      bolt:"M37 4L11 37h19l-3 23 27-35H34z",
      steps:"M6 52h18V38h15V24h17 M10 28L32 6 M16 6h16v16",
      note:"M13 6h26l12 12v40H13z M38 6v14h13 M22 31h20 M22 42h15",
      mail:"M6 14h52v36H6z M6 16l26 20 26-20 M7 49l16-17 M57 49L41 32",
      tools:"M53 8l-11 11 4 7 11-11a16 16 0 0 1-20 21L17 56a7 7 0 0 1-10-10l20-20A17 17 0 0 1 53 8z M13 50l2-2",
      compare:"M6 19h49L43 7 M55 19L43 31 M58 45H9l12 12 M9 45l12-12"
    };
    const panel=el(visual,"div","panel illustration");
    const holder=el(panel,"div","icon");
    const ns="http://www.w3.org/2000/svg";
    const svg=document.createElementNS(ns,"svg"), path=document.createElementNS(ns,"path");
    svg.setAttribute("viewBox","0 0 64 64");
    path.setAttribute("d",paths[event.icon]);
    svg.append(path);
    holder.append(svg);
    const copy=el(panel,"div","copy");
    fit(el(copy,"div","label",event.title),110);
    if(event.detail) fit(el(copy,"div","detail",event.detail),130);
    if(panel.scrollWidth>panel.clientWidth+1) throw Error("Illustration exceeds safe width");
  }
  function build(event,visual) {
    visual.replaceChildren();
    visual.className="";
    visual.style.removeProperty("top");
    if (!event) return;
    if(event.kind==="backdrop") {
      visual.className="behind";
      el(visual,"div","orbit");
      fit(el(visual,"div","backtitle",event.title),240);
      return;
    }
    if(event.kind==="illustration") return illustration(event,visual);
    if (["inset","focus","board"].includes(event.kind)) {
      const {x=(W-event.box.w)/2,y,w,h}=event.box;
      visual.style.top=y+"px";
      if(event.label){
        visual.className="labeled";
        const box=el(visual,"div","insertFrame");
        box.style.cssText="left:"+x+"px;width:"+w+"px;height:"+(h+92)+"px";
        const label=el(box,"div","insertLabel",event.label);
        label.style.top=(h-2)+"px";
        fit(label,98);
      }
      if(event.kind==="focus") {
        const ring=el(visual,"span","ring");
        ring.style.left=(x+w*(event.x??.5))+"px";
        ring.style.top=(h*(event.y??.5))+"px";
      }
      return;
    }
    const panel=el(visual,"div","panel "+event.kind);
    const label=el(panel,"div","label",event.title);
    fit(label,155);
    if(event.kind==="stat") el(panel,"bdi","statnum",number(event.value));
    if(event.kind==="step") el(panel,"div","index",event.index??"");
    if(event.kind==="compare"){
      const row=el(panel,"div","vs");
      for(const side of ["right","left"]) fit(el(row,"div",side,event[side]),200);
    }
    if(event.kind==="chart"){
      el(panel,"span","unit",event.unit);
      const values = event.items.map(v=>v.value);
      const lo = Math.min(0,...values), hi=Math.max(0,...values);
      const range=hi-lo || 1, baseline=-lo/range;
      for(const item of event.items) {
        const row=el(panel,"div","row");
        fit(el(row,"div","term",item.label),76);
        const track=el(row,"div","track");
        const zero=el(track,"i","zero");
        zero.style.left=(100*baseline)+"%";
        const bar=el(track,"i",item.value<0?"negative":"positive");
        bar.style.left=(100*(Math.min(item.value,0)-lo)/range)+"%";
        bar.style.width=100*Math.abs(item.value)/range+"%";
        el(row,"bdi","num",number(item.value));
      }
    }
    if(panel.scrollWidth>panel.clientWidth+1 || panel.offsetHeight>540)
      throw Error("Graphic exceeds safe area: shorten text");
  }
  function arrange(event,second,scene) {
    const panel=scene?.panel??event?.panel;
    document.body.classList.toggle("lower",!panel && p.layout==="lower");
    main.classList.toggle("duo",!!panel);
    for(const node of [captions,visual,aux]) {
      for(const key of ["left","right","top","bottom","width","maxWidth","scale","transformOrigin"])
        node.style[key]="";
    }
    divider.hidden=!panel;
    if(panel) {
      const {x,y,w,h}=panel;
      const compact=h<=650;
      const horizontal=w===W;
      divider.style.cssText=horizontal?
        "width:100%;height:5px;left:0;top:"+(y?y:h-5)+"px":
        "height:100%;width:5px;top:0;left:"+(x?x:w-5)+"px";
      Object.assign(captions.style,{top:"auto",left:x+"px",right:(W-x-w)+"px",maxWidth:(scene?Math.min(w*.87,w-.09*W):w*.87)+"px",
        bottom:(H-y-h+(compact?24:56))+"px"});
      if(scene?.caption_position==="top"){
        captions.style.bottom="auto";
        captions.style.top=(y+(compact?24:56))+"px";
      }
    }
    place(visual,event,panel);
    place(aux,second,panel);
  }
  function place(visual,event,panel){
    build(event,visual);
    const card=visual.firstElementChild;
    if(panel && card && !event.box) {
      if(event.content_box&&["keyword","step","stat"].includes(event.kind)){
        card.style.width="fit-content";
        card.style.maxWidth="800px";
      }
      const {x,y,w,h}=event.content_box??panel;
      const reserve=event.content_box?0:h<=650?164:265;
      const available=h-reserve;
      const scale=Math.min(1.13,(w-90)/card.offsetWidth,(available-42)/card.offsetHeight);
      Object.assign(visual.style,{left:(x+(w-W)/2)+"px",right:"auto",width:W+"px",
        top:(y+(available-card.offsetHeight*scale)/2)+"px",scale:String(scale),transformOrigin:"50% 0"});
    }
  }
  const burned=!["sidecar","none"].includes(p.caption_mode), sync=p.caption_mode!=="simple";
  const stats={width:W/3,height:H/3,captions:0,ltr_runs:0,min_font_px:null,peak_chars_per_sec:0,flags:[]};
  const seen=new Set();
  window.phoneReport=()=>stats;
  function assess(group, event, frame) {
    if(!group) return;
    const px=+((parseFloat(getComputedStyle(captions).fontSize))/3).toFixed(1);
    const count=Array.from(group.words.map(w=>w.text).join(" ")).length;
    const rate=+(count/(group.end-group.start)).toFixed(1);
    const flag=reason=>{
      const key=group.start+"/"+reason;
      if(seen.has(key)) return;
      seen.add(key);
      stats.flags.push({frame,anchor:group.words[0].ids[0],reason,font_px:px,chars_per_sec:rate});
    };
    if(group!==prevGroup || event!==prevEvent) {
      if(group!==prevGroup) stats.captions++;
      const boxes=[...captions.querySelectorAll(".word")];
      if(boxes.length!==group.words.length || boxes.some((box,i)=>box.textContent!==group.words[i].text))
        flag("caption content");
      let previous;
      for(const [i,box] of boxes.entries()) {
        if(!group.words[i].ltr) { previous=null; continue; }
        if(!previous && group!==prevGroup) stats.ltr_runs++;
        const rect=box.getBoundingClientRect();
        if(getComputedStyle(box).direction!=="ltr" ||
           (previous && Math.abs(rect.top-previous.top)<1 && rect.left<previous.right-1))
          flag("technical token order");
        previous=rect;
      }
      stats.min_font_px=Math.min(stats.min_font_px??px,px);
      stats.peak_chars_per_sec=Math.max(stats.peak_chars_per_sec,rate);
      if(px<14) flag("small text");
      if(rate>20) flag("fast caption");
    }
    const rect=captions.getBoundingClientRect();
    if(rect.x<.04*p.width || rect.right>.96*p.width || rect.top<0 || rect.bottom>p.height)
      flag("edge clearance");
    assessCollision(rect,event,visual,flag);
  }
  function assessCollision(rect,event,visual,flag) {
    if(event && event.kind!=="backdrop" && visual.style.opacity!=="0") {
      const area=visual.firstElementChild?.getBoundingClientRect();
      let top=area?.top, bottom=area?.bottom;
      if(["inset","focus","board"].includes(event.kind)) {
        top=event.box.y*p.height/H;
        bottom=top+(event.box.h+(event.label?92:0))*p.height/H;
      }
      if(top<rect.bottom && bottom>rect.top) flag("graphic overlap");
    }
  }
  let prevGroup,prevEvent,prevSecond,prevScene,prevKey;
  function animate(node,event,t,opacity) {
    if(!event)return;
    const phase=Math.min(1,Math.max(0,(t-(event.phase_start??event.start))*7));
    const ease=1-(1-phase)**3;
    node.style.opacity=(.65+.35*ease)*opacity;
    node.style.setProperty("--enter",String(.86+.14*ease));
    node.style.transform="translateY("+((1-ease)*16)+"px)";
  }
  window.draw = (frame,mask) => {
    const t=frame/p.fps;
    const group=burned?p.captions.find(c=>c.start<=t && t<c.end):undefined;
    const active=sync?group?.words.findIndex(w=>w.start<=t && t<w.end):-1;
    const scene=p.panels?.find(r=>r.start_frame<=frame&&frame<r.stop_frame);
    const [event,second]=p.events.filter(e=>!["zoom","subject"].includes(e.kind)
      && e.start<=t+1e-9 && t+1e-9<e.end);
    const entering=[event,second].some(e=>e&&t-(e.phase_start??e.start)<1/7);
    const ramp=scene?Math.min(1,(frame-scene.start_frame+1)/scene.transition_frames,
       (scene.stop_frame-frame)/scene.transition_frames):1;
    const opacity=scene?Math.max(0,Math.min(1,3*ramp-2)):1;
    const word=group?.words[active];
    const progress=word && p.motion!=="color" ? Math.min(1,(t-(word.phase_start??word.start))*9) : 1;
    const key=[group?.start,active,event?.start,event?.slot,second?.start,scene?.start_frame,
      ramp,progress,mask||entering?frame:null].join("/");
    if (key===prevKey) return false;
    prevKey=key;
    const changed=prevEvent!==event||prevScene!==scene||second!==prevSecond;
    if(changed) arrange(event,second,scene);
    divider.style.opacity=opacity;
    if(group!==prevGroup || changed) {
      captions.replaceChildren();
      captions.hidden=!group;
      if(group) {
        const latin=w=>w.ltr===true;
        const english=group.words.every(latin);
        captions.style.direction=english?"ltr":"rtl";
        let run;
        for(const w of group.words){
          if (!english && latin(w)) run ??= el(captions,"span","latin");
          else run=null;
          const wordBox=el(run||captions,"bdi","word",w.text);
          wordBox.dir=latin(w)?"ltr":"auto";
        }
        captions.style.fontSize="";
        const panel=scene?.panel??event?.panel;
        fit(captions,panel?(panel.h<=650?130:192):p.layout==="lower"?218:280);
      }
    }
    if(scene && group && scene.panel.w===W) {
      // Keep text on the exposed teaching surface as it opens and closes.
      const {y,h}=scene.panel;
      const exposed=h*(1-Math.cos(Math.PI*ramp))/2;
      const margin=h<=650?24:56;
      const height=captions.offsetHeight;
      const origin=y?H-exposed:0;
      const pos=scene.caption_position==="top"?origin+margin:origin+exposed-margin-height;
      const fallback=p.position==="top" ? .09*H : .78*H-height;
      captions.style.bottom="auto";
      captions.style.top=(exposed<height+margin+10?fallback:pos)+"px";
    }
    captions.style.setProperty("--rise",(-8*Math.sin(.66*Math.PI*progress))+"px");
    captions.style.setProperty("--draw",String(.15+.85*progress));
    captions.querySelectorAll(".word").forEach((w,i)=>w.classList.toggle("on",i===active));
    visual.style.maskImage=mask?"url(data:image/png;base64,"+mask+")":"none";
    animate(visual,event,t,opacity);
    animate(aux,second,t,opacity);
    if(p.phone_review) {
      assess(group,event,frame);
      if(second) assessCollision(captions.getBoundingClientRect(),second,aux,reason=>{
        if(group&&second!==prevSecond)stats.flags.push({frame,anchor:second.anchor,reason});
      });
    }
    prevScene=scene;
    prevSecond=second;
    prevEvent=event;
    prevGroup=group;
    return true;
  };
}

let encoder;
try {
  const page = await browser.newPage();
  await page.setOfflineMode(true);
  await page.setViewport({width:plan.width,height:plan.height,deviceScaleFactor:1});
  await page.setContent('<!doctype html><html dir="rtl" lang="fa"><meta charset="utf-8">'+
    '<style>'+css+'</style><body><main><div id="visual"></div><div id="caption" hidden></div></main></body></html>');
  await page.evaluate(setup, plan, font);
  if (diagnostic) console.log(await browser.version(),"Vazirmatn",chrome);
  encoder=spawn("ffmpeg",["-nostdin","-v","error","-f","image2pipe","-c:v","png",
    "-r",String(plan.fps),"-i","pipe:0","-c:v","qtrle","-pix_fmt","argb",...(output?[output]:["-f","null","-"])],
    {stdio:["pipe","ignore","inherit"],windowsHide:true});
  const done=once(encoder,"close");
  let png;
  const backdrops=plan.events.filter(e=>e.kind==="backdrop");
  for(let i=0;i<plan.frames;i++){
    const masked=backdrops.some(e=>i/plan.fps+1e-9>=e.start && i/plan.fps+1e-9<e.end);
    const mask=masked?readFileSync(join(dirname(input),"mask-"+i+".png")).toString("base64"):null;
    const changed=await page.evaluate((frame,mask)=>window.draw(frame,mask),i,mask);
    if(changed || !png) png=await page.screenshot({omitBackground:true,type:"png"});
    if(!encoder.stdin.write(png)) await once(encoder.stdin,"drain");
  }
  encoder.stdin.end();
  if(plan.phone_review) {
    const report=await page.evaluate(()=>window.phoneReport());
    writeFileSync(join(dirname(input),"phone.json"),JSON.stringify(report));
  }
  const [code]=await done;
  if(code!==0) throw Error("Overlay encoder failed: "+code);
} finally {
  if(encoder && encoder.exitCode===null) encoder.kill();
  await browser.close();
}
