// Transparent, deterministic overlay. The page has no network access or file URL.
import {spawn} from "node:child_process";
import {existsSync, readFileSync} from "node:fs";
import {once} from "node:events";
import puppeteer from "puppeteer-core";

const [input, output] = process.argv.slice(2);

const chrome = [
  process.env.PVE_CHROME, process.env.CHROME_PATH,
  ...[process.env.PROGRAMFILES, process.env["PROGRAMFILES(X86)"], process.env.LOCALAPPDATA]
     .filter(Boolean).flatMap(root => [root+"/Google/Chrome/Application/chrome.exe",root+"/Microsoft/Edge/Application/msedge.exe"]),
  "/usr/bin/google-chrome","/usr/bin/chromium","/usr/bin/chromium-browser",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
].find(x => x && existsSync(x));
if (!chrome) throw Error("Set PVE_CHROME to the full path of Chrome or Edge");
if (input === "--doctor") { console.log(chrome); process.exit(0); }
const plan = JSON.parse(readFileSync(input, "utf8"));
const font = readFileSync(new URL("../assets/Vazirmatn-VF.woff2",import.meta.url)).toString("base64");
const css = readFileSync(new URL("overlay.css",import.meta.url),"utf8");
const browser = await puppeteer.launch({executablePath:chrome, headless:true, pipe:true,
  args:["--disable-background-networking","--disable-sync","--disable-default-apps"]});

async function setup(p, face) {
  const font = new FontFace("Vazir","url(data:font/woff2;base64,"+face+")", {weight:"100 900"});
  await font.load();
  document.fonts.add(font);
  await document.fonts.ready;
  document.body.className = p.style+" "+p.position;
  document.querySelector("main").style.transform = "scale("+(p.width/1080)+")";
  const captions = document.querySelector("#caption"), visual = document.querySelector("#visual");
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
  function build(event) {
    visual.replaceChildren();
    if (!event) return;
    if (["inset","focus"].includes(event.kind)) {
      if(event.kind==="focus") {
        const ring=el(visual,"span","ring");
        ring.style.left=(108+864*(event.x??.5))+"px";
        ring.style.top=(499.2*(event.y??.5))+"px";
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
  let prevGroup, prevEvent, prevKey;
  window.draw = frame => {
    const t=frame/p.fps;
    const group=p.captions.find(c=>c.start<=t && t<c.end);
    const active=group?.words.findIndex(w=>w.start<=t && t<w.end);
    const event=p.events.find(e=>e.kind!=="zoom" && e.start<=t && t<e.end);
    const phase=event?Math.min(1,(t-event.start)*7):0;
    const key=[group?.start,active,event?.start,phase].join("/");
    if (key===prevKey) return false;
    prevKey=key;
    if(group!==prevGroup) {
      captions.replaceChildren();
      captions.hidden=!group;
      if(group) {
        for(const word of group.words){
          const wordBox=el(captions,"bdi","word",word.text);
          wordBox.dir=/[a-z]/i.test(word.text)&&!/[\u0600-\u06ff]/.test(word.text)?"ltr":"auto";
        }
        captions.style.fontSize="";
        fit(captions,280);
      }
      prevGroup=group;
    }
    Array.from(captions.children).forEach((w,i)=>w.classList.toggle("on",i===active));
    if(prevEvent!==event) { build(event); prevEvent=event; }
    if(event) {
      const ease=1-(1-phase)**3;
      visual.style.opacity=.65+.35*ease;
      visual.style.transform="translateY("+((1-ease)*16)+"px)";
    }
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
  encoder=spawn("ffmpeg",["-nostdin","-v","error","-f","image2pipe","-c:v","png",
    "-r",String(plan.fps),"-i","pipe:0","-c:v","qtrle","-pix_fmt","argb",output],
    {stdio:["pipe","ignore","inherit"],windowsHide:true});
  const done=once(encoder,"close");
  let png;
  for(let i=0;i<plan.frames;i++){
    const changed=await page.evaluate(frame=>window.draw(frame),i);
    if(changed || !png) png=await page.screenshot({omitBackground:true,type:"png"});
    if(!encoder.stdin.write(png)) await once(encoder.stdin,"drain");
  }
  encoder.stdin.end();
  const [code]=await done;
  if(code!==0) throw Error("Overlay encoder failed: "+code);
} finally {
  if(encoder && encoder.exitCode===null) encoder.kill();
  await browser.close();
}
