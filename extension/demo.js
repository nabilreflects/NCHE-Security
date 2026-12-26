const sets={
problem:[
[1,"My order was never shipped. Tracking still says label created."],
[2,"The product I ordered came damaged. The sole was coming apart."],
[5,"Comfortable on my first walk. The green matches the picture."],
[1,"They completely sent me the wrong order. Support stopped replying."],
[2,"My order came in the wrong size."],
[1,"The package never arrived and the seller refused a refund."],
[4,"Delivery took nine days. Happy with the fit."],
[1,"I never received my shoes. No refund after three requests."]],
resolved:[
[4,"My order came in the wrong size, but the replacement arrived on Friday."],
[5,"Arrived on time. The sole is soft."],
[4,"The box was damaged. I got a full refund."],
[5,"A comfortable fit and the color is as expected."],
[4,"The pair arrived in good condition. No damage."],
[5,"Good communication and clear tracking."]],
sparse:[[5,"Looks good so far."]]};
function render(){
  const choice=document.getElementById("scenario").value;
  const area=document.getElementById("comments");
  area.replaceChildren();
  document.getElementById("pitch").textContent=choice==="problem"?"TODAY ONLY":"SPRING COLLECTION";
  for(const [stars,body] of sets[choice]){
    const article=document.createElement("article");
    const score=document.createElement("span");
    score.setAttribute("aria-label",stars+" stars");
    score.textContent="★".repeat(stars)+"☆".repeat(5-stars);
    const p=document.createElement("p");
    p.setAttribute("data-review-body","");
    p.textContent=body;
    article.append(score,p);area.append(article);
  }
  clearPanel();
}
document.getElementById("scenario").onchange=()=>{render();changeMode("page");document.getElementById("readPage").focus();};
render();
if(location.protocol==="chrome-extension:"){
  chrome.tabs.getCurrent().then(tab=>{
    chrome.runtime.onMessage.addListener((msg,sender,respond)=>{
      if(sender.id===chrome.runtime.id&&msg.demo===tab.id)
        respond(msg.mode==="reviews"?readStore():selectedText());
    });
  });
}
