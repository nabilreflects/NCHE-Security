"""Export aggregate coefficients, never training rows, for offline inference."""
import asyncio
import inspect
import json
import os
from pathlib import Path
from shield.engines import RULES
from shield.training import train, logit


async def main() -> None:
    os.environ["SHIELD_MODEL"]="portable"
    engines,calibrate=await train()
    predict=inspect.getclosurevars(engines[2].predict).nonlocals
    idf=inspect.getclosurevars(predict["vector"]).nonlocals["idf"]
    model=inspect.getclosurevars(predict["score"]).nonlocals
    platt=inspect.getclosurevars(calibrate).nonlocals
    data=dict(words={word:[idf[word],model["weights"][word]] for word in idf},
              bias=model["bias"],slope=platt["slope"],intercept=platt["intercept"],
              prior=logit(.02),rules=RULES)
    Path("extension/model.json").write_text(json.dumps(data,separators=(",",":")),encoding="utf8")


if __name__=="__main__":
    asyncio.run(main())
