"use strict";
// Shared by the storefront demo and the extension. No network, cookies or storage.
const Shield = (() => {
  const simple = s => s.normalize("NFKC").toLowerCase().replace(/[’‘]/g,"'").replace(/\s+/g," ").trim();
  const types = [
    ["missing","Never shipped or received",/\b(?:never|not|hasn't|wasn't|didn't|haven't|has not|did not|still waiting (?:on|for))\s+(?:(?:been|even|my|the|it|got|get|actually|was)\s+){0,3}(?:ship(?:ped)?|arriv(?:e|ed)|deliver(?:ed)?|receiv(?:e|ed)|order|package|parcel)\b|\b(?:no delivery|no shipment|never showed up|never came|never got (?:it|mine)|not dispatched)\b/],
    ["refund","Refund trouble",/\b(?:no refund|refused (?:a |my |the )?refund|refund (?:denied|refused|never arrived|never came|still pending)|won't refund|never refunded|never got (?:my |a )?refund|still waiting for (?:my |a )?refund)\b/],
    ["wrong","Wrong item",/\b(?:wrong (?:order|item|product|shoes?|pair|color)|different (?:order|product|item)|not what i ordered|sent (?:me )?something else)\b/],
    ["damage","Damaged product",/\b(?:damaged|broken|cracked|torn|defective|fell apart|stopped working)\b/],
    ["size","Size problem",/\b(?:wrong size|size was wrong|too small|too big|didn't fit|doesn't fit|sizing (?:was |is )?off)\b/]
  ];
  function reviews(input){
    const rows=[],seen=new Set(),counts=Object.fromEntries(types.map(([k])=>[k,0]));
    let solved=0,duplicates=0;
    const stars=[];
    for(const [idx,raw] of input.reviews.slice(0,100).entries()){
      const text=simple(raw.slice(0,1200));
      const key=text.replace(/[^\p{L}\p{N}]/gu,"");
      if(!key)continue;
      if(seen.has(key)){duplicates++;continue;}
      seen.add(key);
      const star=input.ratings?.[idx];
      if(Number.isFinite(star)&&star>=1&&star<=5)stars.push(star);
      const clean=text.replace(/\b(?:no|not|never|wasn't|without)(?: any| at all| a)? (?:damaged?|broken|defects?|wrong size|wrong item)\b/g,"")
        .replace(/\b(?:no problem|no issues?) (?:getting|with) (?:a |my )?refund\b/g,"");
      const tags=types.filter(([,label,rule])=>rule.test(clean)).map(([k])=>k);
      const resolved=tags.length>0 && !tags.includes("refund") &&
        /\b(?:full refund received|refund came through|refunded (?:me|in full)|got (?:my |a )?(?:full )?refund|replacement arrived|issue (?:was )?resolved|sent (?:me )?the correct (?:item|size)|eventually arrived)\b/.test(clean);
      if(resolved)solved++;
      else tags.forEach(k=>counts[k]++);
      rows.push({tags,resolved});
    }
    const n=rows.length, complaints=rows.filter(r=>r.tags.length&&!r.resolved).length;
    const major=rows.filter(r=>!r.resolved&&r.tags.some(t=>t==="missing"||t==="refund")).length;
    const high=major>=2 && (major/n>=.1||major>=5);
    const ad=input.ad||{};
    const pressure=Boolean(ad.pressure||ad.synthetic);
    const ratingGap=ad.rating>=4.5 && complaints>=2 && complaints/n>=.2;
    const level=high?"High concern":complaints||pressure||duplicates>=2?"Verify first":n<3?"Too little evidence":"No clear pattern";
    const reasons=[];
    if(major)reasons.push(major+" distinct reviews describe delivery or refund trouble without a clear resolution.");
    if(complaints>major)reasons.push("Damage, sizing and mix-ups can reflect poor service. They don’t establish fraud.");
    if(solved)reasons.push(solved+" reviews mention a remedy. These are excluded from unresolved counts.");
    if(ratingGap)reasons.push("The high advertised rating contrasts with the visible complaints. The visible sample may be biased.");
    if(ad.sold)reasons.push("The sales count is a seller claim. It doesn't reduce the warning.");
    if(ad.synthetic)reasons.push("The page discloses AI imagery. Check independent product photos. Image authenticity was not verified.");
    if(ad.pressure)reasons.push("A time-limited pitch can rush a decision.");
    if(duplicates)reasons.push(duplicates+" repeated review texts counted only once.");
    if(n<3)reasons.push("Very few readable reviews. Expand the review section and scan again.");
    const average=stars.length?stars.reduce((a,b)=>a+b,0)/stars.length:null;
    return {level,n,average,rated:stars.length,complaints,major,solved,duplicates,counts,high,reasons,types:types.map(([id,label])=>({id,label}))};
  }
  function message(raw,m){
    const original=simple(raw);
    if(!original||raw.length>5000)throw Error("Enter 1–5,000 characters.");
    const words=original.match(/[\p{L}\p{N}_]{2,}/gu)||[];
    const bag=new Map();
    for(const w of words.concat(words.slice(1).map((w,i)=>words[i]+" "+w))){
      if(Object.hasOwn(m.words,w))bag.set(w,(bag.get(w)||0)+1);
    }
    let norm=0,dot=0;
    for(const [w,n] of bag){const [idf,weight]=m.words[w];norm+=(idf*n)**2;dot+=idf*n*weight;}
    const margin=Math.max(-3,Math.min(3,m.bias+dot/(Math.sqrt(norm)||1)));
    let text=original.replace(/[a-z0-9@]+/g,t=>/[a-z]/.test(t)?t.replace(/[01@]/g,c=>({"0":"o","1":"i","@":"a"})[c]):t);
    const advice=/\b(never|do not|don't) (share|send|give|tell|provide|forward|click|tap|verify|confirm)\b/g;
    const protective=Boolean(text.match(advice));
    text=text.replace(advice,"")
      .replace(/\bwire transfer (completed|received|posted)\b/g,"transaction completed");
    const factors=m.rules.filter(([pattern])=>new RegExp(pattern).test(text)).map(([,label,w])=>[label,w>=2?w:w*.18]);
    if(/\b(manda dinero|env[ií]ame el c[oó]digo|paga con (?:bitcoin|criptomonedas)|pay with btc|(?:pass along|relay).{0,26}(?:passcode|access digits))\b/.test(text))
      factors.push(["Payment or access request",2.8]);
    if(!factors.some(([,w])=>w>=2)&&(protective||/\b(no action|official app|number on your card|avoid (?:sharing|sending|giving|disclosing)|outage|delivery app|reschedule)\b/.test(text)))factors.push(["Protective wording",-1.5]);
    factors.push(["Learned wording patterns",margin]);
    const score=m.prior+factors.reduce((sum,[,w])=>sum+w,0);
    const predict=x=>1/(1+Math.exp(-(m.slope*x+m.intercept)));
    const p=predict(score);
    return {p,drivers:factors.map(([label,w])=>({label,delta:100*(p-predict(score-w)),up:w>0}))};
  }
  return {reviews,message};
})();
if(typeof module!=="undefined")module.exports=Shield;
