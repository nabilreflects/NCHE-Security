"use strict";
const Community=(()=>{
  const labels={missing:"Order never arrived",refund:"Refund trouble",wrong:"Wrong order",size:"Wrong size",damage:"Damaged product",misleading:"Misleading advertising",payment:"Suspicious payment request",code:"Request for a private code",impersonation:"Impersonation"};
  const server="http://127.0.0.1:8765";
  const extension=typeof location!=="undefined"&&location.protocol==="chrome-extension:";
  const tag=(name,text="",cls="")=>{
    const e=document.createElement(name);e.textContent=text;e.className=cls;return e;
  };
  function listing(raw){
    const u=new URL(raw);
    const params=[...u.searchParams].filter(([k])=>!/^(utm_.*|fbclid|gclid|ref|ref_|tag|session|token|email|signature|auth)$/i.test(k)).sort();
    return {key:JSON.stringify(["listing",u.host,u.pathname.replace(/\/+$/,""),params]),label:u.host+" · Same listing"};
  }
  function messageKey(text,platform){
    return JSON.stringify(["message",platform,text.normalize("NFKC").toLowerCase().trim().replace(/\s+/g," ")]);
  }
  async function hash(value){
    const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
    return Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
  }
  function offline(scope,issue,outcome){
    const key="lh.review."+scope;
    let rows=JSON.parse(localStorage.getItem(key)||"[]").filter(x=>Date.now()-x.created<2592000000);
    if(issue){
      rows=rows.filter(x=>x.issue!==issue);
      rows.unshift({issue,outcome,created:Date.now(),day:new Date().toISOString().slice(0,10),mine:true});
    }
    localStorage.setItem(key,JSON.stringify(rows));return rows;
  }
  function mount(root,context){
    const title=tag("div","","lh-head"),body=tag("div"),status=tag("div","","lh-status");
    status.setAttribute("role","status");
    const file=tag("button","File a report","lh-file");file.type="button";
    title.append(tag("strong","Past reports"),file);
    const info=tag("small",context.label),form=tag("div","","lh-form");
    const issue=tag("select"),outcome=tag("select");
    issue.setAttribute("aria-label","Problem");outcome.setAttribute("aria-label","Outcome");
    issue.add(new Option("Choose a problem",""));
    for(const [k,label] of Object.entries(labels))issue.add(new Option(label,k));
    outcome.add(new Option("Still unresolved","open"));outcome.add(new Option("Resolved","resolved"));
    const save=tag("button","Submit report","lh-file"),cancel=tag("button","Cancel");
    save.type=cancel.type="button";
    form.hidden=true;
    form.append(issue,outcome,tag("small","Only report your own experience. Submitting the same issue updates your previous review."),save,cancel);
    file.onclick=()=>{form.hidden=false;issue.focus();};
    cancel.onclick=()=>{form.hidden=true;status.textContent="";};
    root.className="lh-history";root.replaceChildren(title,info,form,status,body);
    const connect=tag("button","Connect to local report service","lh-connect");
    connect.type="button";
    const permission={origins:["http://127.0.0.1/*"]};
    let shared=location.protocol.startsWith("http"),seq=0;
    const privacy=tag("small");
    root.append(privacy);
    async function refresh(write=false){
      const version=++seq;
      save.disabled=true;file.disabled=true;
      status.textContent=write?"Saving…":"Looking for matches…";
      try{
        if(extension)shared=await chrome.permissions.contains(permission);
        privacy.textContent=shared?"Connected to this server · Last 30 days. Only a match hash, browser ID and report choices are shared. Reports are unverified.":"This browser only · Last 30 days. Reports stay on this device.";
        if(extension&&!shared)root.append(connect);else connect.remove();
        const scope=await hash(context.key);
        const fields=write?{issue:issue.value,outcome:outcome.value}:{};
        let rows;
        if(shared){
          let browser=localStorage.getItem("lh.browser");
          if(!browser){browser=crypto.randomUUID().replaceAll("-","");localStorage.setItem("lh.browser",browser);}
          const response=await fetch((extension?server:"")+"/community",{method:"POST",headers:{"Content-Type":"application/json","X-NCHE":"reviews"},
            body:JSON.stringify({scope,browser,...fields}),credentials:"omit",redirect:"error",referrerPolicy:"no-referrer",signal:AbortSignal.timeout(4000)});
          if(response.status===429)throw Error("limit");
          if(!response.ok)throw Error();
          rows=(await response.json()).reviews;
        }else rows=offline(scope,fields.issue,fields.outcome);
        if(version!==seq)return;
        if(write){form.hidden=true;issue.value="";status.textContent="Report saved. Thank you.";}else status.textContent="";
        body.replaceChildren();
        const sample=context.sample?[{issue:"missing",outcome:"open"},{issue:"refund",outcome:"open"},{issue:"missing",outcome:"open"}]:[];
        const all=rows.concat(sample);
        const open=all.filter(x=>x.outcome==="open");
        body.append(tag("div",rows.length+" saved"+(sample.length?" · "+sample.length+" demo examples":"")+(all.length?" · "+open.length+" unresolved":"")));
        if(!all.length)body.append(tag("p","No matching reports yet."));
        const counts={};
        for(const row of open)counts[row.issue]=(counts[row.issue]||0)+1;
        for(const [key,n] of Object.entries(counts))if(n>1)body.append(tag("div","Repeated issue · "+labels[key]+" × "+n,"lh-alert"));
        const details=tag("details");details.append(tag("summary","View all past reviews"));
        all.forEach((row,i)=>{
          const entry=tag("div","","lh-entry");
          entry.append(tag("strong",labels[row.issue]),tag("small",(row.day?(row.mine?"Your report":"Community")+" · "+row.day:"Demo example")+" · "+(row.outcome==="open"?"Unresolved":"Resolved")));
          if(row.outcome==="open")entry.classList.add("lh-bad");
          (i<2?body:details).append(entry);
        });
        if(all.length>2)body.append(details);
      }catch(e){
        status.textContent=e.message==="limit"?"Report limit reached. Try again later.":"Report service unavailable. "+(write?"Could not confirm submission. ":"")+"Try again.";
      }finally{if(version===seq){save.disabled=false;file.disabled=false;}}
    }
    connect.onclick=async()=>{if(await chrome.permissions.request(permission))refresh();};
    save.onclick=()=>{if(!issue.value){status.textContent="Choose a problem first.";return;}refresh(true);};
    refresh();
  }
  function message(root,text){
    const platform=tag("select"),box=tag("div");
    platform.setAttribute("aria-label","Message platform");
    for(const name of ["Unspecified","WhatsApp","iMessage","Instagram","Facebook","SMS","Phone call","Email"])platform.add(new Option(name==="Unspecified"?"Choose platform (optional)":name,name));
    platform.onchange=()=>mount(box,{key:messageKey(text,platform.value),label:platform.value+" · Matching wording"});
    root.replaceChildren(platform,box);platform.onchange();
  }
  return {mount,message,listing,messageKey};
})();
if(typeof module!=="undefined")module.exports=Community;
