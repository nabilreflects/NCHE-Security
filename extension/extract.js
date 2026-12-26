"use strict";
// Functions are self-contained so Chrome can inject them into an isolated world.
function readStore(){
  const sanitize=t=>String(t||"").replace(/\s+/g," ").trim();
  const visible=el=>el.getClientRects().length>0 && getComputedStyle(el).visibility==="visible" &&
    !el.closest('[hidden],[aria-hidden="true"],[contenteditable="true"],textarea,input,script,style,[data-shield-ui]');
  const selectors=[
    '[itemprop="reviewBody"],[data-hook="review-body"],[data-review-body],[data-testid="review-text"],.review-text,.review-body,.review-content,.spr-review-content-body,.jdgm-rev__body',
    '[itemprop="review"],[data-review-id],[data-hook="review"],[data-testid="review"],.review,.customer-review,article[class*="review" i]',
    '[class*="review" i] p,[id*="reviews" i] blockquote,[aria-label*="review" i] p'
  ];
  const reviews=[],ratings=[];
  for(const selector of selectors){
    let checked=0;
    for(const el of document.querySelectorAll(selector)){
      if(++checked>350||reviews.length===100)break;
      if(!visible(el))continue;
      const text=sanitize(el.innerText).slice(0,1200);
      if(text.length<4)continue;
      reviews.push(text);
      const box=el.closest('article,[data-review-id],[itemprop="review"],.review,.customer-review,[data-hook="review"]');
      const star=box?.querySelector('[aria-label*="star" i],[itemprop="ratingValue"],[data-hook="review-star-rating"]');
      const label=star&&visible(star)?star.getAttribute("aria-label")||star.innerText:"";
      ratings.push(Number(label.match(/^\s*([1-5](?:[.,]\d+)?)\s*(?:stars?|out of 5|\/5|$)/i)?.[1]?.replace(",","."))||null);
    }
    if(reviews.length)break;
  }
  const sample=[];
  for(const el of document.querySelectorAll('h1,h2,[itemprop="ratingValue"],[aria-label*="out of 5" i],[class*="rating" i],[data-ad],.sales,.price,.promotion,[class*="sold" i],figcaption,[class*="promo" i],[data-sales]')){
    if(sample.length>=80)break;
    if(visible(el)&&!el.closest('[data-review-id],[itemprop="review"],.review,[data-hook="review"]'))sample.push(sanitize(el.getAttribute("aria-label")||el.innerText).slice(0,260));
  }
  const claims=sample.join(" ").toLowerCase();
  const rating=claims.match(/\b([0-5](?:[.,]\d{1,2})?)\s*(?:\/\s*5|stars?|out of 5|★)/)?.[1];
  const sold=claims.match(/\b[\d,.]+\s*[km]?\+?\s*(?:(?:items?|pairs?|units?)\s+)?(?:sold|purchased)\b/i)?.[0];
  const demo=typeof location!=="undefined" && (location.protocol==="chrome-extension:"||location.protocol==="file:"||
    (location.pathname==="/practice/demo.html"&&["127.0.0.1","localhost"].includes(location.hostname)));
  const scenario=demo&&document.getElementById("scenario")?.value;
  const context=scenario?{key:"practice:fieldway:"+scenario,label:"Fieldway · Practice listing",sample:scenario==="problem"}:null;
  return {context,reviews,ratings,ad:{rating:rating?Number(rating.replace(",",".")):null,sold:sold||null,
    synthetic:/\bai[- ](?:generated|created|enhanced|rendered)|generated (?:with|by) ai\b/.test(claims),
    pressure:/\b(?:today only|ends (?:in|tonight|today)|limited time|only \d+ left|last chance)\b/.test(claims)}};
}
function selectedText(){
  return String(window.getSelection()||"").trim().slice(0,5001);
}
if(typeof module!=="undefined")module.exports={readStore,selectedText};
