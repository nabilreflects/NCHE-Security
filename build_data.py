"""Build disjoint development and evaluation corpora from an explicit local snapshot."""
import csv
import hashlib
import random
import re
import sys
from pathlib import Path

rng = random.Random(34891)
source = Path(sys.argv[1])
assert hashlib.sha256(source.read_bytes()).hexdigest() == "45bde5f156a1a42698bab209e32bcd41b3639013d772f644cc3208ed39fb61e2"
groups: dict[int,list[list[str | int]]] = {0:[],1:[]}
seen: set[str] = set()
with source.open(encoding="utf8") as f:
    for r in csv.DictReader(f):
        text = re.sub(r"(?i)(?:https?://|www\.)\S+|\b\S+\.[a-z]{2,}(?:/\S*)?", "LINK", r["text"])
        text = re.sub(r"\d+", "NUM", text)
        key = re.sub(r"\W+", "", text.casefold())
        if not key or key in seen:
            continue
        seen.add(key)
        y = int(r["label"]=="scam")
        groups[y].append(["Ridham115",r["audit_action"],y,"",text])

dev, final = [], []
for y,rows in groups.items():
    rng.shuffle(rows)
    assert len(rows)>=700, len(rows)
    dev.extend(rows[:600])
    final.extend(rows[600:700])

# Independent synthetic notification traffic. Vary purpose, context, time and channel.
topics = ["Utility bill","Water service","Bank statement","Delivery","Package pickup",
          "Rent receipt","Subscription","Store credit","Prescription pickup","Card payment",
          "Bus pass","Invoice","Refund","Membership","Tuition","Order","Parking permit",
          "Electricity account","Phone plan","Transfer"]
actions = ["confirmation received","reminder available","summary updated","notice posted",
           "records updated","details ready","schedule changed","review completed",
           "request processed","change recorded"]
endings = ["No action needed.","Check the official app.","See your statement.",
           "Contact support with questions.","Thank you.","Keep for your records."]
pool = [(a,b,c,d) for a in topics for b in actions for c in endings
        for d in ("Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday")]
rng.shuffle(pool)
for i,(topic,action,end,day) in enumerate(pool[:4800]):
    host = rng.choice(["accounts.example.invalid","pay-center.invalid","www.example.invalid",
                       "a.b.c.d.example.invalid","bit.ly"])
    url = f"https://{host}/receipt/{i}" if i%3==0 else ""
    final.append(["local","generated",0,url,f"{topic} {action} on {day}. {end}"])
for name,items in (("development",dev),("holdout",final)):
    rng.shuffle(items)
    with Path("data",name+".csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f)
        w.writerow(["source","audit","label","url","text"])
        w.writerows(items)
    print(name,len(items),sum(int(row[2]) for row in items))
