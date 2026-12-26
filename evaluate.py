"""Run development first. --final never searches thresholds."""
import argparse
import asyncio
import itertools
import json
import math
import os
from pathlib import Path
from statistics import mean

from shield.policy import POLICY, hold, threshold, strong
from shield.training import Row, dataset, logit, train

Scores = list[tuple[float,int,int]]


def wilson(k: int,n: int, scale: int=100) -> str:
    if not n:
        return "undefined"
    z=1.959963985
    p=k/n
    center=p+z*z/(2*n)
    half=z*math.sqrt((p*(1-p)+z*z/(4*n))/n)
    d=1+z*z/n
    return f"{p*scale:.2f} [{max(0,center-half)*scale/d:.2f}, {min(1,(center+half)/d)*scale:.2f}]"


def counts(s: Scores,t: float) -> tuple[int,int,int]:
    hits=[y for p,y,f in s if hold(p,f,t)]
    return sum(hits),len(hits)-sum(hits),sum(y for _,y,_ in s)


def metrics(s: Scores,t: float) -> str:
    tp,fp,pos=counts(s,t)
    a=b=0
    ap=0.
    for _,grp in itertools.groupby(sorted(s,reverse=True),lambda x:x[0]):
        group=list(grp)
        k=sum(y for _,y,_ in group)
        a+=k
        b+=len(group)
        ap+=a/b*k/pos
    return (f"{len(s)} | {tp}/{fp}/{pos-tp} | {wilson(tp,tp+fp)} | {wilson(tp,pos)} | "
            f"{2*tp/(tp+fp+pos):.4f} | {ap:.4f} | {mean((p-y)**2 for p,y,_ in s):.5f} | "
            f"{wilson(fp,len(s),10000)}")


async def predict(training: list[Row] | None, test: list[Row]) -> list[Scores]:
    engines,cal=await train(rows=training)
    out: list[Scores]=[[] for _ in range(4)]
    for x,y in test:
        results=[await e.scan(x) for e in engines]
        for j in range(4):
            included=[(e,r) for i,(e,r) in enumerate(zip(engines,results)) if i!=j-1]
            p=cal(logit(.02)+sum(e.weight*r.log_odds for e,r in included))
            flags=sum(strong(r.reasons) and r.verdict in ("SUSPICIOUS","MALICIOUS") for _,r in included)
            out[j].append((p,y,flags))
    return out


async def main(final: bool) -> None:
    header=["Set | N | TP/FP/FN | Precision % [95%] | Recall % [95%] | F1 | PR-AUC (AP) | Brier | False holds/10k [95%]",
            "---|---|---|---|---|---|---|---|---"]
    if final:
        t=threshold()
        samples=(await predict(None,dataset("holdout")))[0]
        tables=["Locked hold-out | "+metrics(samples,t)]
    else:
        rows=dataset()
        folds=[[] for _ in range(5)]
        for y in (0,1):
            for i,row in enumerate(r for r in rows if r[1]==y):
                folds[i%5].append(row)
        allscores: list[Scores]=[[] for _ in range(4)]
        splits=[]
        for i,test in enumerate(folds):
            predictions=await predict([r for j,fold in enumerate(folds) if i!=j for r in fold],test)
            splits.append(predictions[0])
            for dest,src in zip(allscores,predictions):
                dest.extend(src)
        samples=allscores[0]
        miss=float(os.getenv("MISS_COST","50"))
        false=float(os.getenv("FALSE_HOLD_COST","1"))
        assert min(miss,false)>0 and math.isfinite(miss+false)
        def loss(t: float) -> float:
            tp,fp,pos=counts(samples,t)
            return .02*miss*(1-tp/pos)+.98*false*fp/(len(samples)-pos)
        t=min([i/100 for i in range(1,101)],key=loss)
        POLICY.write_text(json.dumps(dict(threshold=t,miss=miss,false_hold=false,expected_cost=loss(t))))
        tables=[f"Fold {i+1} | "+metrics(s,t) for i,s in enumerate(splits)]
        tables += [label+" | "+metrics(s,t) for label,s in zip(
            ["Pooled development","Without lexical","Without brand","Without message"],allscores)]
        tables += [f"Without {name} | Unavailable on offline text rows | — | — | — | — | — | — | —"
                   for name in ("RDAP","TLS","reputation","redirect","page")]
    report=["# "+("Final hold-out" if final else "Stratified development"),"",
            "Model "+os.getenv("SHIELD_MODEL","portable")+". Frozen cost settings and threshold", "",
            POLICY.read_text(),"",*header,*tables,"","## Calibration curve","","Interval | Count | Mean score | Observed % [95%]","---|---|---|---"]
    for k in range(10):
        group=[(p,y) for p,y,_ in samples if min(9,int(p*10))==k]
        stats=f"{mean(p for p,_ in group):.4f} | {wilson(sum(y for _,y in group),len(group))}" if group else "— | —"
        report.append(f"{k/10:.1f}–{(k+1)/10:.1f} | {len(group)} | {stats}")
    tp,fp,n=counts(samples,t)
    passed=tp/n>=.9 and fp/len(samples)<=.01
    if final:
        report+=["","Acceptance gate "+("PASS" if passed else "FAIL")]
    print(tables[0] if final else tables[5],t)
    Path("FINAL.md" if final else "CV.md").write_text("\n".join(report)+"\n",encoding="utf8")
    if final and not passed:
        raise SystemExit("Acceptance gate failed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--final",action="store_true")
    asyncio.run(main(parser.parse_args().final))
