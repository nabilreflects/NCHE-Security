"use strict";
const $=id=>document.getElementById(id);
function element(tag,text,cls=""){
  const n=document.createElement(tag);n.textContent=text;n.className=cls;return n;
}
const panel=$("analysis");
const note=$("notice");
const local=typeof chrome!=="undefined" && chrome.runtime?.id && location.protocol==="chrome-extension:" && location.pathname.endsWith("popup.html");
let ticket=0;
function clearPanel(){
  ticket++;panel.replaceChildren();panel.hidden=true;note.textContent="";
}
function changeMode(mode){
  clearPanel();
  for(const k of ["page","message"]){
    $(k+"Tab").setAttribute("aria-pressed",String(mode===k));
    $(k+"Pane").hidden=k!==mode;
  }
}
$("pageTab").onclick=()=>changeMode("page");
$("messageTab").onclick=()=>changeMode("message");
async function active(fn){
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
  if(tab?.url===chrome.runtime.getURL("demo.html")){
    const answer=await chrome.runtime.sendMessage({demo:tab.id,mode:fn===readStore?"reviews":"selection"});
    if(answer!==undefined)return answer;
  }
  if(!tab?.id||!/^https?:/.test(tab.url||""))throw Error("Open an ordinary website in Chrome first.");
  const [response]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:fn});
  if(response?.result===undefined)throw Error("Page access unavailable.");
  if(fn===readStore&&!response.result.context)response.result.context=Community.listing(tab.url);
  return response.result;
}
function add(tag,text,cls){const n=element(tag,text,cls);panel.append(n);return n;}
function showReviews(data){
  const r=Shield.reviews(data);
  panel.hidden=false;
  add("h3",r.level,r.high||r.complaints?"risk":"");
  const box=add("div","");
  Community.mount(box,data.context);
  add("p",r.n?r.complaints+" of "+r.n+" distinct reviews mention a problem without a clear resolution.":"No readable customer reviews found.");
  if(data.ad.rating || data.ad.sold)add("p","Advertised • "+[data.ad.rating?data.ad.rating+" / 5":"",data.ad.sold].filter(Boolean).join(" · "),"caption");
  if(r.rated)add("p","Visible sample • "+r.average.toFixed(1)+" / 5 across "+r.rated+" rated "+(r.rated===1?"review":"reviews")+". This sample may be selective.","caption");
  for(const {id,label} of r.types){
    if(!r.counts[id])continue;
    const row=add("div","","signal");
    row.append(element("span",label),element("b",String(r.counts[id])));
  }
  const list=add("ul","");
  for(const why of r.reasons)list.append(element("li",why));
  add("p",r.high?"Pause before paying. Check the seller elsewhere and verify refund terms.":"Check independent sources before paying.","next");
  add("p","Visible reviews only. One review can mention several issues. This is a warning, not a fraud probability.","caption");
}
$("readPage").onclick=async()=>{
  clearPanel();const id=ticket;
  try{
    note.textContent="Reading visible reviews…";
    const data=local?await active(readStore):readStore();
    if(ticket!==id)return;
    note.textContent="";showReviews(data);
  }catch{note.textContent="Can’t read this page. Open a product page, expand its reviews and try again.";}
};
$("selection").hidden=!local;
$("selection").onclick=async()=>{
  clearPanel();
  try{
    const text=await active(selectedText);
    if(!text||text.length>5000){note.textContent="Select 1–5,000 characters on a web page first.";return;}
    $("excerpt").value=text;
  }catch{note.textContent="Selection unavailable. Paste a message instead.";}
};
$("excerpt").oninput=clearPanel;
$("erase").onclick=()=>{$("excerpt").value="";clearPanel();};
$("readMessage").onclick=async()=>{
  clearPanel();const id=ticket;
  const text=$("excerpt").value;
  if(!text.trim()){note.textContent="Paste or select a message first.";return;}
  try{
    const model=await (await fetch(new URL("model.json",document.baseURI))).json();
    if(ticket!==id)return;
    const r=Shield.message(text,model);
    panel.hidden=false;
    const pct=r.p*100;
    add("h3",(pct>99.9?">99.9":pct<.1?"<0.1":pct.toFixed(1))+"% estimated risk",pct>=70?"risk":"");
    add("p","Experimental message estimate. Only one engine responded, so the overall verdict is inconclusive.");
    for(const d of r.drivers){
      const row=add("div","",d.up?"signal":"signal lower");
      const value=Math.abs(d.delta);
      row.append(element("span",d.label),element("b",(d.up?"↑ ":"↓ ")+(value<.1?"<0.1":value.toFixed(1))+" pp"));
    }
    add("p","Each change is in percentage points versus removing that factor alone. Changes don’t add up. Trained on synthetic examples.","caption");
    Community.message(add("div",""),text);
    add("p","Verify the sender separately. Don’t share verification codes.","next");
  }catch{note.textContent="Couldn’t load the local model. Check your installation.";}
};
if(local)$("openDemo").onclick=()=>chrome.tabs.create({url:chrome.runtime.getURL("demo.html")});
