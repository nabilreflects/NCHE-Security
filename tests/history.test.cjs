const test=require("node:test");
const assert=require("node:assert/strict");
const {listing,messageKey}=require("../extension/history.js");
test("tracking parameters do not mask repeat reports",()=>{
 const key=u=>listing("https://"+u).key;
 assert.equal(key("test.invalid/shoe?utm_source=feed#x"),key("test.invalid/shoe/"));
 assert.notEqual(key("test.invalid/shoe"),key("other.invalid/shoe"));
 assert.notEqual(key("test.invalid/?seller=1"),key("test.invalid/?seller=2"));
});
test("match wording only on the selected platform",()=>{
 assert.equal(messageKey("Hello   there","SMS"),messageKey("HELLO there","SMS"));
 assert.notEqual(messageKey("hello","SMS"),messageKey("hello","WhatsApp"));
});
