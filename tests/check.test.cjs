const test=require("node:test"),assert=require("node:assert/strict");
const {parse,decide}=require("../web/check.js");
test("one field preserves message content and recognizes links",()=>{
 assert.deepEqual(parse("example.invalid/shop"),{url:"https://example.invalid/shop"});
 assert.deepEqual(parse("HTTPS://EXAMPLE.invalid"),{url:"HTTPS://EXAMPLE.invalid"});
 assert.deepEqual(parse("read https://example.invalid now"),{text:"read https://example.invalid now"});
 for(const raw of [" ","x".repeat(5001),"https://example.invalid/"+"a".repeat(2048),"file:///local","http://user@example.invalid"])assert.throws(()=>parse(raw));
});
test("the card never treats missing or pending evidence as complete",()=>{
 const clear={engines:Array(3).fill({verdict:"CLEAN"}),verdict:"NO_RED_FLAGS",scam_scale:0};
 assert.equal(decide(clear).label,"LOOKS OK");
 for(const x of [decide(null),decide(clear,true),decide(clear,false,true),decide({...clear,engines:[]})])
   assert.equal(x.label,"BE CAREFUL");
 const stop=decide({...clear,scam_scale:3,verdict:"UNKNOWN",engines:[{verdict:"MALICIOUS",reasons:["Code request"]}]});
 assert.equal(stop.label,"STOP");assert.match(stop.action,/code/);
});
test("contrast checks on the answer, primary button, hint and danger card",()=>{
 const lum=hex=>hex.match(/../g).map(c=>parseInt(c,16)/255).map(v=>v<.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((t,v,i)=>t+[.2126,.7152,.0722][i]*v,0);
 for(const [light,dark] of [["ffffff","701632"],["ffffff","125034"],["92e9b4","052418"],["b4cdbc","0d3224"],["f2faf4","11291d"]])
   assert.ok((lum(light)+.05)/(lum(dark)+.05)>=4.5);
});

test("share handoff consumes once and keeps text out of URLs",async()=>{
 const hooks={}, origin="http://127.0.0.1:8765";
 const self={location:{origin},addEventListener:(k,f)=>hooks[k]=f};
 require("node:vm").runInNewContext(require("node:fs").readFileSync("web/share-worker.js","utf8"),
   {self,URL,Response,crypto:require("node:crypto").webcrypto,setTimeout:()=>{}});
 const form=new FormData();form.set("text","synthetic drill");
 let result;
 hooks.fetch({request:{url:origin+"/receive",mode:"navigate",method:"POST",headers:new Headers(),formData:async()=>form},
   respondWith:r=>{result=r;}});
 const url=(await result).headers.get("location");
 assert.ok(!url.includes("synthetic"));
 const receive=url.split("#receive=")[1];
 assert.ok(receive);
 let item;
 const event={origin,data:{receive},ports:[{postMessage:r=>item=r}]};
 hooks.message(event);assert.equal(item.text,"synthetic drill");
 hooks.message(event);assert.equal(item,null);
});
