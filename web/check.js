"use strict";
const Check=(()=>{
  function parse(value){
    const s=value.trim();
    if(!s||s.length>5000)throw Error("Enter a message or link up to 5,000 characters.");
    const alone=!/\s/.test(s);
    const bare=alone&&/^(?:[\p{L}\p{N}-]+\.)+[\p{L}]{2,}(?:[/?#].*)?$/u.test(s);
    if(alone&&(/^[a-z][\w+.-]*:\/\//i.test(s)||bare)){
      const url=bare?"https://"+s:s;
      let u;
      try{u=new URL(url);}catch{}
      if(!u||!/^https?:$/.test(u.protocol)||u.username||u.password||u.port||url.length>2048||url.includes("\\"))
        throw Error("Use a web link up to 2,048 characters without a login or custom port.");
      return {url};
    }
    return {text:s};
  }
  function decide(report,pending=false,failed=false){
    const engines=report?.engines||[];
    const flags=engines.filter(e=>["SUSPICIOUS","MALICIOUS"].includes(e.verdict));
    const reasons=flags.flatMap(e=>e.reasons);
    const stop=report?.scam_scale>=3||report?.verdict==="LIKELY_SCAM";
    const thin=!report||report.verdict==="UNKNOWN"||failed||engines.filter(e=>e.verdict!=="ABSTAIN").length<3;
    const risk=stop||flags.length||report?.verdict==="SUSPICIOUS"||report?.scam_scale>0;
    const code=reasons.includes("Code request");
    const label=stop?"STOP":thin||risk||pending?"BE CAREFUL":"LOOKS OK";
    const reason=code?"Someone is asking for a private code.":reasons.includes("Protected brand on unofficial host")?
      "This link uses a familiar name on a different site.":stop?"This request has strong signs of a scam.":
      risk?"Something about this request needs a second look.":thin?"I am not sure because there is too little evidence.":
      pending?"I am still checking this page.":"No red flags found in the checks that ran.";
    const action=code?"Keep the code to yourself.":stop?"Call your bank using the number on your card.":
      label==="BE CAREFUL"?"Check with the sender using a number you know.":"Use the official app to continue.";
    return {label,reason,action};
  }
  return {parse,decide};
})();
if(typeof module!=="undefined")module.exports=Check;
