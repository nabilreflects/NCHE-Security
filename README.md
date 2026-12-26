# NCHE Security

**Nche** is Igbo for protection or guarding.

**A scam-checking website and Chrome extension by [Nabil Abdulsalam](https://github.com/nabilreflects).** Built with Python, FastAPI and JavaScript through iterative AI-assisted development.

A store advertises 4.9 stars and 12,480 sales. What happens when buyers say their orders never arrived? I built NCHE Security to help shoppers, especially older adults, check the evidence before paying. The same project helps people check unexpected messages, links and screenshots.

[Try the shopping demo](#try-the-shopping-demo) · [Run the website](#run-the-website) · [How I used AI](#how-i-used-ai) · [Evaluation](#evaluation)

## Try the shopping demo

Download the repository using **Code → Download ZIP**, extract it and open [demo/index.html](demo/index.html) in a browser. This standalone practice store includes the product image, scanner and synthetic reviews. Checkout is disabled.

1. Choose **Risky seller** and click **Scan this page**. Compare the advertised rating with the visible sample.
2. Switch to **Resolved issues** and scan again. Notice how a completed refund changes the assessment.
3. Try **Limited reviews** to see what happens when the sample is too small.

| Fictional listing | What the scanner finds |
| --- | --- |
| 4.9 stars advertised | The eight visible reviews average 2.1 stars |
| 12,480 pairs sold | A seller claim that the scanner cannot verify |
| Six unresolved reviews | Three describe a missing shipment or delivery |
| AI-generated product image | The listing discloses it. The scanner cannot authenticate an image. |

I chose to distinguish a sizing mistake from a pattern of missing orders. Review warnings are qualitative. The sample may be selective, and complaints alone cannot establish fraud.

## Run the website

Use Python 3.12 in the extracted project folder. The main website runs on your computer. GitHub hosts the source. The standalone shopping demo works without Python.

**Windows PowerShell**

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe launch_chrome.py
~~~

After setup, double-click **Open NCHE.cmd** to open Google Chrome. Pass --shop to launch_chrome.py to open the practice store.

**macOS or Linux**

~~~sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python launch_chrome.py
~~~

Open [the scanner](http://127.0.0.1:8765/) or [the practice store](http://127.0.0.1:8765/practice/demo.html). Paste the synthetic message “Send your code immediately” to see the **STOP** response. Open **Why?** for the reasoning and **Details** for the individual checks.

The local launcher blocks outside network requests. A link can return **BE CAREFUL** when evidence is limited. Screenshot reading uses supported browser recognition, Windows OCR or an installed Tesseract executable. Use only synthetic or consented material.

**Chrome extension** — Open `chrome://extensions`, enable Developer mode, select **Load unpacked** and choose the [extension](extension/) folder. Click the extension to check the visible reviews on an authorized page or select a message for analysis. It does not monitor calls or private inboxes. [Extension notes](extension/NOTICE.txt)

## How I used AI

I directed development with ChatGPT and Codex. I defined the problem, supplied examples of overlooked complaints, set the interaction and privacy requirements, and asked for implementation changes and test evidence. AI assisted with code, tests, documentation and the fictional product image.

| My prompting decision | How it shaped the product |
| --- | --- |
| “One input, one answer, one next action.” | The main screen gives one verdict and one recommendation. Technical details are available on demand. |
| I supplied examples of damage, wrong sizes, incorrect orders and missing shipments. | The review analyzer separates complaint types, counts repeated wording once and checks for reported remedies. |
| I asked what should happen when an alert fails. | The prototype keeps the hold in place. A contact response alone cannot move money. |
| “Do not tune against the final hold-out set.” | The evaluation keeps a frozen threshold and reports missed targets alongside successful tests. |

The most useful part of prompting was turning a broad concern into a testable question. For example, if a shopper receives a replacement, should that review count as an unresolved complaint? The practice store lets anyone compare the two outcomes.

## Tools and architecture

| Tool | Role |
| --- | --- |
| Python 3.12, FastAPI and Pydantic | Validate inputs and serve the website and API |
| asyncio and HTTPX | Run checks concurrently with time limits and isolate failures |
| TF-IDF, logistic regression and calibration | Estimate message risk with a portable model. Scikit-learn is optional. |
| SQLite | Cache results by hash and store structured reports and prototype cases |
| HTML, CSS, JavaScript and Chrome Manifest V3 | Build the accessible check screen, practice store and extension |
| pytest, Hypothesis, Node.js and GitHub Actions | Test input handling, network restrictions, alert controls and browser logic |

[Architecture and setup](ENGINEERING.md) · [Data attribution](DATA.md) · [Risk levels](SCALE.md) · [UX specification](UX.md) · [Usability drill](USABILITY.md)

## Evaluation

The [Windows Python run](TESTS.txt) passed 42 tests and the [JavaScript run](BROWSER_TESTS.txt) passed 17. These checks cover implementation behavior. Classification performance comes from a separate synthetic evaluation.

| Measure | Recorded result | Target |
| --- | --- | --- |
| Recall on 100 synthetic scam cases | 92% with a 95% interval of 85.00–95.89% | At least 90% · passed |
| False holds per 10,000 payments | 8 with a 95% interval of 3.11–20.55 | At most 100 |
| Initial scanner p95 | 1.53 seconds on local HTTP test servers | Under 2 seconds |

The scanner now distinguishes protective advice from demands such as “pay now to avoid disconnection.” The cost analysis selected 0.51 on [development folds](CV.md) before the regression run. Both point estimates passed the original gates. The reused synthetic set cannot establish real-world performance. [Holdout results](FINAL.md) · [Benchmark](TIMING.md) · [Limitations](CHECK.md)

Run the following with the virtual environment active and Node.js installed.

~~~sh
python -m pytest -q -W error
node --test tests/browser.test.cjs tests/history.test.cjs tests/check.test.cjs
python benchmark.py
python evaluate.py --final
~~~

## Scope and privacy

This is a local defensive prototype. It cannot transfer money, guarantee detection or file an external complaint. Reports match by hashed indicators and are advisory. The online server configuration can contact websites and reputation services. Keep secrets, contact data and runtime databases private. The published dataset is synthetic.

Real-world accuracy, live provider reliability, the native share sheet, end-to-end screenshot selection and participant usability scores remain unverified.
