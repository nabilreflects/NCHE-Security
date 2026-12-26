"use strict";
const el=id=>document.getElementById(id);
const input=el("message"),card=el("results");
const device=["localhost","127.0.0.1","[::1]"].includes(location.hostname);
let current=null, payload=null, screenshot=false;
const descriptions={
  lexical_url:"The link has unusual spelling or structure.",
  brand_impersonation:"The site name resembles a brand on a different domain.",
  message_text:"The wording resembles requests used in scams.",
  domain_age_rdap:"The site was registered recently.",
  tls_cert:"The site's certificate needs a closer look.",
  reputation_feeds:"A warning list includes this link.",
  redirect_chain:"This link leads to a different website.",
  page_signals:"The page has a form or hidden content worth checking."
};
function node(tag,text){
  const n=document.createElement(tag);n.textContent=text;return n;
}
function reset(){
  current?.abort();current=null;payload=null;screenshot=false;
  window.speechSynthesis?.cancel();
  card.hidden=true;
  el("why").open=el("technical").open=false;
  el("history").replaceChildren();
  el("thanks").textContent=el("error").textContent=el("status").textContent="";
  el("annoyance").value="";
  el("yes").disabled=el("no").disabled=false;
}
function start(){
  reset();current=new AbortController();return current.signal;
}
function show(report,pending=false,failed=false){
  const {label,reason,action}=Check.decide(report,pending,failed);
  if(el("verdict").textContent!==label){
    el("thanks").textContent="";el("yes").disabled=el("no").disabled=false;el("annoyance").value="";
  }
  window.speechSynthesis?.cancel();
  const first=card.hidden;
  card.hidden=false;card.toggleAttribute("data-risk",label!=="LOOKS OK");
  el("status").textContent="";
  el("verdict").textContent=label;el("reason").textContent=reason;el("action").textContent=action;
  const evidence=el("evidence"),list=el("list");evidence.replaceChildren();list.replaceChildren();
  for(const engine of report?.engines||[]){
    if(["MALICIOUS","SUSPICIOUS"].includes(engine.verdict)){
      evidence.append(node("li",engine.reasons.includes("Code request")?
        "The message asks you to share a code that should stay private.":descriptions[engine.name]));
    }
    const row=node("div","");row.className="engine";
    row.append(node("b",engine.name.replaceAll("_"," ")+" · "+engine.verdict+" · "+engine.latency_ms+" ms"));
    if(engine.reasons.length)row.append(node("small",engine.reasons.join(" · ")));
    list.append(row);
  }
  if(!report)evidence.append(node("li","The check could not finish. A failed check cannot clear a payment."));
  else if(report.verdict==="UNKNOWN")evidence.append(node("li","Too few checks answered to rule out a scam."));
  if(!evidence.children.length)evidence.append(node("li","The checks that ran found no warning signs. Some scams can still slip through."));
  if(screenshot)evidence.append(node("li","Text from a screenshot can contain mistakes. Compare it with the original."));
  const pct=(report?.scam_probability||0)*100;
  const estimate=pct>99.9?">99.9":pct<0.1?"<0.1":pct.toFixed(1);
  el("stats").textContent=report?report.engines_flagged+" of "+report.engines_total+" flagged · "+estimate+"% model estimate · Level "+report.scam_scale+"/5. Trained on synthetic examples.":"No result available.";
  el("phase").textContent=failed?"Some checks were unavailable.":pending?"The page check is still running.":"Check complete.";
  if(first){card.focus({preventScroll:true});card.scrollIntoView({block:"nearest"});}
}
el("why").ontoggle=()=>{
  if(!el("why").open||!payload||el("history").childElementCount)return;
  if(payload.url)Community.mount(el("history"),Community.listing(payload.url));
  else Community.message(el("history"),payload.text);
};
async function check(value,fromImage=false){
  const signal=start();
  try{payload=Check.parse(value);}catch(e){el("error").textContent=e.message;input.focus();return;}
  screenshot=fromImage;
  input.value=value.trim();el("status").textContent="Checking…";
  let report;
  try{
    if(!device)throw Error("device");
    const response=await fetch("/scan",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify(payload),signal:AbortSignal.any([signal,AbortSignal.timeout(1950)])});
    if(!response.ok)throw Error(String(response.status));
    report=await response.json();
    if(signal.aborted)return;
    const job=report.tier2_job_id;
    show(report,Boolean(job));
    if(!job)return;
    for(let i=0;i<9;i++){
      await new Promise(resolve=>setTimeout(resolve,450));
      if(signal.aborted)return;
      const next=await fetch("/scan/"+encodeURIComponent(job),{signal:AbortSignal.any([signal,AbortSignal.timeout(1800)])});
      if(next.status===202)continue;
      if(!next.ok)break;
      const final=await next.json();
      if(!signal.aborted)show(final,false);
      return;
    }
    if(!signal.aborted)show(report,false,true);
  }catch(e){
    if(signal.aborted)return;
    show(report,false,true);
    if(e.message==="device")el("error").textContent="Open the scanner on this device using localhost.";
    if(e.message==="422")el("error").textContent="Check the link format or paste the message instead.";
    if(e.message==="429")el("error").textContent="Too many checks. Please try again later.";
  }
}
async function imageCheck(file){
  const signal=start();input.value="";
  el("status").textContent="Reading the screenshot on this device…";
  try{
    if(!file||file.size>12582912||!["image/png","image/jpeg","image/webp"].includes(file.type))throw Error();
    const bitmap=await createImageBitmap(file);
    const canvas=document.createElement("canvas");
    const ratio=Math.min(1,2400/Math.max(bitmap.width,bitmap.height));
    canvas.width=Math.round(bitmap.width*ratio);canvas.height=Math.round(bitmap.height*ratio);
    canvas.getContext("2d").drawImage(bitmap,0,0,canvas.width,canvas.height);bitmap.close();
    let value="";
    if("TextDetector" in window){
      try{value=(await new TextDetector().detect(canvas)).map(x=>x.rawValue).join("\n").trim();}catch{}
    }
    if(!value&&device&&!signal.aborted){
      const png=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
      if(!png||png.size>4000000)throw Error();
      const response=await fetch("/read-screen",{method:"POST",body:png,redirect:"error",
        headers:{"X-NCHE":"local-ocr"},signal:AbortSignal.any([signal,AbortSignal.timeout(14000)])});
      if(!response.ok)throw Error();
      value=(await response.json()).text;
    }
    if(!value)throw Error();
    if(!signal.aborted)await check(value,true);
  }catch{
    if(!signal.aborted){show(null,false,true);el("error").textContent="I could not read this image. Crop it or paste the text.";}
  }
}
el("scanner").onsubmit=e=>{e.preventDefault();check(input.value);};
input.oninput=reset;
el("again").onclick=()=>{reset();input.value="";input.focus();};
el("large").onclick=()=>el("large").setAttribute("aria-pressed",String(document.documentElement.classList.toggle("large")));
el("screen").onclick=()=>el("picture").click();
el("picture").onchange=e=>{const file=e.target.files[0];e.target.value="";if(file)imageCheck(file);};
input.onpaste=e=>{
  if(!e.clipboardData)return;
  e.preventDefault();
  const file=e.clipboardData.files[0];
  if(file)imageCheck(file);else check(e.clipboardData.getData("text/plain"));
};
el("paste").onclick=async()=>{
  const signal=start();
  try{
    const text=await navigator.clipboard.readText();
    if(!signal.aborted)check(text);
  }catch{if(!signal.aborted){input.focus();el("status").textContent="Paste into the message box using your device's paste command.";}}
};
el("voice").onclick=()=>{
  const speech=window.speechSynthesis;
  const voice=speech?.getVoices().find(v=>v.localService&&v.lang.startsWith("en"));
  if(!voice){el("error").textContent="No local English voice is available.";return;}
  speech.cancel();
  const line=new SpeechSynthesisUtterance(["verdict","reason","action"].map(k=>el(k).textContent).join(". "));
  line.voice=voice;speech.speak(line);
};
window.speechSynthesis?.getVoices();
for(const key of ["yes","no"])el(key).onclick=async()=>{
  const verdict=el("verdict").textContent,signal=current?.signal;
  el("yes").disabled=el("no").disabled=true;
  try{
    const r=await fetch("/feedback",{method:"POST",headers:{"Content-Type":"application/json"},signal,
      body:JSON.stringify({verdict,helpful:key==="yes",annoyance:Number(el("annoyance").value)||null})});
    if(!r.ok)throw Error();
    if(!signal?.aborted&&verdict===el("verdict").textContent)el("thanks").textContent="Thank you. Only the ratings were saved.";
  }catch{if(!signal?.aborted){el("thanks").textContent="Rating unavailable.";el("yes").disabled=el("no").disabled=false;}}
};
if(device&&"serviceWorker" in navigator){
  navigator.serviceWorker.register("/share-worker.js").catch(()=>{});
  if(location.hash.startsWith("#receive=")){
    const receive=location.hash.slice(9);
    history.replaceState(null,"","/");
    const channel=new MessageChannel();
    channel.port1.onmessage=({data})=>{
      if(!data)el("error").textContent="Share unavailable. Paste the text or choose the image.";
      else if(data.file)imageCheck(data.file);
      else check(data.text);
    };
    if(navigator.serviceWorker.controller)navigator.serviceWorker.controller.postMessage({receive},[channel.port2]);
    else el("error").textContent="Share unavailable. Paste the text or choose the image.";
  }
}
window.addEventListener("pagehide",()=>{reset();input.value="";});
