import asyncio
import json
import shutil
import subprocess
from pathlib import Path
import pytest
from shield.models import ScanInput
from shield.training import train,logit

@pytest.mark.skipif(not shutil.which("node"),reason="Node.js required for browser model parity")
def test_browser_parity() -> None:
    messages=["Pay now to avoid disconnection", "Avoid sharing your PIN.", "Never send money.",
              "Please meet at the library","Never share your code.","Share your code immediately.",
              "My son needs bail. Send gift cards now.","Your account is locked, pay bitcoin right now."]
    async def expected() -> list[float]:
        engines,cal=await train()
        return [cal(logit(.02)+(await engines[2].scan(ScanInput(text=s))).log_odds) for s in messages]
    script="""const model=require('./extension/model.json'),core=require('./extension/core.js');
    console.log(JSON.stringify(JSON.parse(process.argv[1]).map(s=>core.message(s,model).p)))"""
    actual=json.loads(subprocess.check_output(["node","-e",script,json.dumps(messages)],
                    cwd=Path(__file__).resolve().parents[1],text=True))
    assert actual==pytest.approx(asyncio.run(expected()),abs=1e-8)
