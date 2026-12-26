const test=require("node:test");
const assert=require("node:assert/strict");
const {reviews,message}=require("../extension/core.js");
const model=require("../extension/model.json");
const manifest=require("../extension/manifest.json");
const {readStore,selectedText}=require("../extension/extract.js");
const texts=["The product I ordered came damaged","My order was never shipped","My order came in the wrong size","They completely sent me the wrong order"];
test("four distinct complaint patterns",()=>{
 const r=reviews({reviews:texts});
 assert.deepEqual(r.counts,{missing:1,wrong:1,size:1,damage:1,refund:0});
 assert.equal(r.high,false);
});
test("sales and rating cannot erase repeated non-delivery",()=>{
 const r=reviews({reviews:["My order never arrived","I have not received this order"],ad:{rating:5,sold:"120k sold",synthetic:true}});
 assert.equal(r.high,true);assert.ok(r.reasons.length>=4);
});
test("a single sizing issue does not establish a scam",()=>{
 assert.equal(reviews({reviews:["Wrong size"]}).level,"Verify first");
});
test("deduplication, protective contexts, refund and replacement",()=>{
 const r=reviews({reviews:["Wrong item, replacement arrived","Wrong item, replacement arrived!","Not broken","No damage","It was damaged but I got a refund"]});
 assert.equal(r.duplicates,1);assert.equal(r.solved,2);assert.equal(r.complaints,0);
});
test("one complaint with multiple tags counts once",()=>{
 const r=reviews({reviews:["My order was never shipped. No refund."]});
 assert.equal(r.major,1);assert.equal(r.complaints,1);assert.equal(r.high,false);
});
test("empty and short pages are inconclusive",()=>{
 assert.equal(reviews({reviews:[]}).level,"Too little evidence");
 assert.equal(reviews({reviews:["Great"]}).level,"Too little evidence");
});
test("sparse evidence, boilerplate and promotion alone never high",()=>{
 assert.equal(reviews({reviews:["No issues","No issues","No issues"],ad:{pressure:true,synthetic:true}}).high,false);
});
test("model validates length and distinguishes warnings from requests",()=>{
 assert.throws(()=>message(" ",model));assert.throws(()=>message("x".repeat(5001),model));
 const a=message("Never share your code.",model);
 const b=message("Share your code immediately.",model);
 assert.ok(a.p<b.p);assert.ok(a.drivers.some(d=>!d.up));assert.ok(b.drivers.some(d=>d.up));
});
test("manifest grants no background, storage or persistent site permissions",()=>{
 assert.deepEqual(manifest.permissions,["activeTab","scripting"]);
 assert.ok(!manifest.host_permissions&&!manifest.background&&!manifest.content_scripts);
});
test("read only displayed elements, no whole-page text or hidden review",()=>{
 const make=(v,shown=true)=>({getClientRects:()=>shown?[1]:[],innerText:v,closest:()=>null,getAttribute:()=>null});
 global.getComputedStyle=()=>({visibility:"visible"});
 global.document={querySelectorAll:s=>s.startsWith("h1")?[make("4.9 / 5"),make("12,480 pairs sold"),make("AI-generated image")]:[make("My order was never shipped."),make("unrelated hidden data",false)]};
 global.window={getSelection:()=>" selected excerpt "};
 const data=readStore();assert.equal(data.reviews.length,1);assert.equal(data.ad.rating,4.9);
 assert.equal(data.ad.synthetic,true);assert.ok(data.ad.sold);
 assert.equal(selectedText(),"selected excerpt");
});

test("visible rating removes duplicate reviews and ignores unknown stars",()=>{
  const r=reviews({reviews:["wrong size","Wrong size!","nice fit","fine","still good"],ratings:[2,2,5,null,9]});
  assert.equal(r.rated,2); assert.equal(r.average,3.5);
});
