for(const form of document.forms)form.onsubmit=async e=>{
  e.preventDefault();
  const key=document.getElementById("key").value.trim(),out=form.querySelector("output");
  const action=e.submitter.value;
  if(!key){out.textContent="Enter your access key first.";return;}
  const {first,kind,amount,email,id,...fields}=Object.fromEntries(new FormData(form));
  const data=Object.fromEntries(Object.entries(fields).filter(([,value])=>value.trim()));
  let payload=data;
  if(action==="contacts")payload={email};
  if(action==="payments"){
    if(!amount){out.textContent="Enter the amount first.";return;}
    delete data.registrar;
    payload={item:data,payment:{kind,amount_cents:Math.round(Number(amount)*100),first_time:Boolean(first)}};
  }
  const headers={"Content-Type":"application/json",Authorization:"Bearer "+key};
  const remove=action==="remove";
  if(remove&&!/^[a-f0-9]{24}$/.test(id)){out.textContent="Enter the returned contact ID.";return;}
  out.textContent="Checking…";
  try{
    const response=await fetch(remove?"/contacts/"+id:"/"+action,{headers,method:remove?"DELETE":"POST",body:remove?undefined:JSON.stringify(payload)});
    const result=await response.json();
    out.textContent=JSON.stringify(result,null,2);
    if(!response.ok)return;
    if(action==="packet"){
      const a=document.createElement("a");
      a.download="private-report.json";
      a.href=URL.createObjectURL(new Blob([out.textContent],{type:"application/json"}));
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
    }
    if(result.case_id && result.scan.tier2_job_id){
      for(let i=0;i<10;i++){
        await new Promise(resolve=>setTimeout(resolve,500));
        const r=await fetch("/scan/"+encodeURIComponent(result.scan.tier2_job_id),{headers});
        if(r.status===202)continue;
        if(r.ok)result.scan=await r.json();
        break;
      }
      result.state=await (await fetch("/payments/"+result.case_id,{headers})).json();
      out.textContent=JSON.stringify(result,null,2);
    }
  }catch{out.textContent="Could not verify status. Do not assume payment approval.";}
};
