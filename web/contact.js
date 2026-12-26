for(const form of document.forms) form.onsubmit=async e=>{
  e.preventDefault();
  const choice=e.submitter.value;
  const output=form.querySelector("output"), data=Object.fromEntries(new FormData(form));
  if(form.id==="consent") data.accept=choice==="yes";
  else{
    data.decision=choice;
    data.spoke=Boolean(data.spoke);
    if(!data.spoke && choice!=="STOP"){output.textContent="Speak to the member first.";return;}
  }
  try{
    const res=await fetch("/"+form.id,{method:"POST",body:JSON.stringify(data),headers:{"Content-Type":"application/json"}});
    const ok=res.ok && (await res.json()).recorded;
    output.textContent=ok?"Response recorded. Held funds remain held.":"Invalid or expired information. Check your invitation or alert.";
    if(ok)form.reset();
  }catch{output.textContent="Unavailable. No payment was released.";}
};
