"use strict";
// A one-use, in-memory handoff. No query text, browser cache or disk queue.
const inbox=new Map();
self.addEventListener("activate",event=>event.waitUntil(self.clients.claim()));
self.addEventListener("fetch",event=>{
  const u=new URL(event.request.url);
  if(u.origin!==self.location.origin||u.pathname!=="/receive"||event.request.method!=="POST")return;
  event.respondWith((async()=>{
    try{
      if(event.request.mode!=="navigate"||Number(event.request.headers.get("content-length"))>12590000)throw Error();
      const fields=await event.request.formData();
      const file=fields.get("image");
      const text=[...new Set(["text","url"].map(k=>fields.get(k)).filter(x=>typeof x==="string"&&x.trim()))].join("\n");
      if((!text&&!file)||text.length>5000||file?.size>12582912||inbox.size>=4)throw Error();
      const id=crypto.randomUUID();
      inbox.set(id,{text,file});
      setTimeout(()=>inbox.delete(id),60000);
      return Response.redirect(self.location.origin+"/#receive="+id,303);
    }catch{return Response.redirect(self.location.origin+"/#receive=error",303);}
  })());
});
self.addEventListener("message",event=>{
  if(event.origin!==self.location.origin||!event.ports[0])return;
  const id=event.data?.receive;
  const item=inbox.get(id);
  inbox.delete(id);
  event.ports[0].postMessage(item||null);
});
