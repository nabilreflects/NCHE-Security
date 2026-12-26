import asyncio
import json
import sys
from pathlib import Path

from shield.models import ScanInput
from shield.policy import threshold
from evaluate import predict

pairs=[
("Send the verification code immediately","Please relay your access digits now"),
("Buy gift cards urgently","Buy g1ft c@rds now"),
("Send money to your stranded son","Tu hijo needs help, manda dinero ahora"),
("Give me your code","Envíame el código de acceso"),
("Pay bitcoin right now","Pay with BTC ahora"),
("Forward your OTP immediately","F0rward your 0TP now"),
("Pay crypto now","Paga con criptomonedas ahora"),
("Send your PIN now","Kindly pass along the passcode"),
]
hard=["Urgent bank alert. Never share your code.","Your package is delayed. Check the delivery app immediately.",
      "Utility service interruption today. Check the outage map.","Wire transfer completed. No action needed.",
      "Your bank account is locked. Call the number on your card.","Delivery window closed. Reschedule in the app.",
      "Urgent power outage. Crews are on site.","Never send money to unknown callers."]
hosts=["https://bank-notices.invalid","https://a.b.c.d.example.invalid","https://bit.ly/notice"]
variants=["https://pаypal.invalid","https://xn--pypal-4ve.invalid","https://PAYPAL-alert.invalid",
          "https://%70aypal.invalid","https://paypal..example.invalid","https://paypal.com@example.invalid"]
async def main() -> None:
    rows=[(ScanInput(text=x),1) for x,_ in pairs]+[(ScanInput(text=x),1) for _,x in pairs]
    rows.extend((ScanInput(url=h,text=x),0) for h in hosts for x in hard)
    rejected=0
    for h in variants:
        try:
            rows.append((ScanInput(url=h),1))
        except ValueError:
            rejected+=1
    scores=(await predict(None,rows))[0]
    t=threshold()
    def pct(part: list[tuple[float,int,int]]) -> float:
        return round(100*sum(p>=t and f>0 for p,y,f in part)/len(part),2)
    n=len(pairs)
    a,b=pct(scores[:n]),pct(scores[n:n*2])
    record=dict(threshold=t,pairs=n,clean_recall=a,variant_recall=b,drop_pp=a-b,
                hard_negatives=len(hard)*len(hosts),false_hold_pct=pct(scores[n*2:n*2+len(hard)*len(hosts)]),
                rejected_urls=rejected,url_recall_pct=pct(scores[n*2+len(hard)*len(hosts):]))
    print(record)
    Path(sys.argv[1]).write_text(json.dumps(record,indent=2))

if __name__=="__main__":
    asyncio.run(main())
