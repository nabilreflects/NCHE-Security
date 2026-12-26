# Engineering guide

## Python 3.12 and PowerShell

Run from the extracted project root. The source bundle includes the builder and the frozen policy. Both generated datasets are included. To rebuild from the digest-checked source, use fetch_data.py. If offline with an existing matching work/public.csv, use python build_data.py work/public.csv instead of fetch_data.py.

~~~powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python -m pytest -q -W error
& $python challenge.py challenge-current.json
& $python benchmark.py
& $python -m uvicorn shield.api:app --host 127.0.0.1 --port 8765 --no-access-log --no-proxy-headers
~~~

Linux equivalents use python3.12 -m venv .venv and .venv/bin/python. Open http://127.0.0.1:8765/ for the anonymous scanner, /assets/member.html for authenticated tools, /assets/contact.html for consent and decisions and /docs for API schemas. The portable text model uses the standard library. FastAPI still uses Pydantic and its compiled core. Optional scikit-learn support uses requirements-ml.txt and SHIELD_MODEL=sklearn. Use separate databases and recalibrate when changing model.

## Evaluation

Run python evaluate.py for stratified development, calibration and cost selection. It writes CV.md and replaces data/policy.json. Avoid rerunning selection on a final evaluation branch. The supplied policy is frozen. Run python evaluate.py --final once against it. FINAL.md is written even when the statistical gate fails. Never tune on this split. Subsequent CI runs are regression checks only. See DATA.md for sampling and SCALE.md for policy.

The loopback benchmark runs a real asyncio HTTP server with slow, failed, redirected, oversized and normal responses. Its restricted test-only client redirects fixed synthetic hosts to the ephemeral server. Production DNS filtering is separately tested. Tier 1 is the maximum per-engine elapsed time. Combined is end-to-end scanner time including SQLite and scheduling, excluding browser transport and background completion. HTTP runs exercise redirect and registration checks. TLS and reputation are not timed live. TIMING.md includes nearest-rank percentiles. CI checks Windows and Linux. To explicitly opt into real provider checks set LIVE_SMOKE=1 and run python smoke.py. It uses a fixed example domain only. The optional feed refresh replaces the local snapshot.

## Local credentials and consent

SHIELD_KEYS is a JSON object mapping randomly generated bearer keys to distinct non-identifying aliases. Set separate persistent secrets in a private environment. Never commit secrets or reuse them. Use a dedicated test database. These PowerShell commands create ephemeral test credentials. Preserve the generated secrets securely before restarting if retaining reports. Losing them prevents matching previous reports or completing outstanding challenges.

~~~powershell
$env:INDICATOR_SECRET = & $python -c "import secrets; print(secrets.token_hex(32))"
$env:ALERT_SECRET = & $python -c "import secrets; print(secrets.token_hex(32))"
$memberKey = & $python -c "import secrets; print(secrets.token_hex(32))"
$env:SHIELD_KEYS = @{ $memberKey = "Member-A" } | ConvertTo-Json -Compress
$env:SCAN_DB = "demo.sqlite3"
$env:SHIELD_SHADOW = "1"
~~~

Use the generated member key in the member form. The default provider is an in-memory mock intended for synthetic tests. It has no public inbox. To exercise real consent, configure DELIVERY=email, SMTP_HOST, SMTP_PORT, SMTP_FROM, SMTP_USER and SMTP_PASSWORD for an authorized TLS SMTP account and consenting recipients. Give the trusted contact the page address via a separate trusted channel. A loopback site is reachable only on the host. A remote page would require a secured HTTPS deployment. Never expose this development server to the internet.

SHIELD_SHADOW=0 explicitly enables local case actions after restart. It does not activate a banking integration. POST /contacts sends an invitation even when shadow mode is enabled. Delivery of payment alerts is disabled in shadow mode. In active mode missing delivery never releases a hold. Reply STOP by configuring an authenticated inbound email gateway to verify the sender and forward JSON with email and body STOP to /inbound using INBOUND_SECRET as a bearer key. SMTP alone cannot receive replies. Alternatively use the contact page STOP action or member removal. Set REVIEW_SECRET separately for appeal review. No inbound gateway is shipped.

SMS remains an unimplemented adapter. Before use select a messaging provider, verify the sender and inbound signatures, document opt-in, implement carrier STOP/HELP handling and suppression, and complete applicable carrier registration. For US A2P 10DLC see [Twilio brand and campaign guidance](https://www.twilio.com/docs/trust-hub/registrations/a2p-10dlc-campaign). Other countries and number types have different requirements.

## Architecture

~~~mermaid
flowchart TD
  Form[Scanner or member form] --> API[FastAPI validation and rate limits]
  API --> Cache{Hash cache}
  Cache -->|Miss| Local[Portable classifier and local checks]
  Cache -->|Miss| Net[Guarded network engines]
  Net --> Gate[Weighted evidence and calibration]
  Local --> Gate
  Gate --> Scale[Scale and corroboration]
  Cache -->|Hit| Scale
  API --> Index[Hashed reports and appeal review]
  Index --> Scale
  Index --> Packet[Private draft packet]
  Gate --> Job[Background page check]
  Job --> Scale
  Scale --> Log[Shadow decisions]
  Scale -->|Active member| Hold[Persistent case]
  Hold --> Contacts[Consented contacts]
  Contacts --> Notify[Provider and escalation]
  Notify --> Vote[Single use contact decision]
  Vote -->|Record only| Hold
~~~

## Known limitations

Single-worker SQLite, process-local rate limits, mock delivery and operator-provisioned identities are prototype choices. Different aliases cannot guarantee human independence. Contact addresses are required for delivery and need restricted storage. Mock delivery retains a bounded in-memory inbox, including synthetic codes. Production challenge records contain keyed digests only. Configure retention for cases, contacts and reports before deployment. Old sightings cease contributing after the window but remain on disk. No customer data, live feed accuracy, multi-process consistency, active payment integration or production capacity has been validated.

The server can reveal the submitted host to DNS and registration services and visit the URL twice. GSB_KEY opts in to full URL lookup excluding fragments. URLHAUS_TEXT_URL must be an authorized small direct plain-text export. Large or compressed snapshots are rejected. Default-deny egress controls and an independent review are needed for deployment. Do not log request bodies or headers. Calibrated probabilities learned from a balanced synthetic mix must not be read as production odds.

## Chrome and offline demonstration

See extension/NOTICE.txt for practice steps, scoring and licensing. Open /practice/demo.html on the local service. To reproduce the browser checks and rebuild the bundles from the project root with Node.js and Python available, run

~~~sh
python export_browser.py
node --test tests/browser.test.cjs tests/history.test.cjs tests/check.test.cjs
python -m pytest -q -W error
python package_demo.py
~~~

The packaging command writes to ../outputs. TESTS.txt and BROWSER_TESTS.txt cover the browser update. Historical evaluation reports concern the backend only. The toolbar has not been validated on external marketplaces.


## Report history

After installing requirements, run python local_demo.py from the source directory to start the offline practice service at http://127.0.0.1:8765/practice/demo.html. This mode disables external lookups. Open Scan this page, then File a report. Choose a category and outcome. Submit again to update the same category on the same browser. The sample store isolates each scenario and shows clearly marked examples. It cannot take payments.

The website uses POST /community for the last 30 days (up to 100 recent records). The extension and downloaded HTML default to browser-local history. To share the website database, start that local service and choose Connect to local report service in the extension. Chrome permission covers loopback HTTP, with extension connection policy limited to port 8765. Connecting switches history sources without migrating offline entries. Different servers have separate databases. There is no public deployment.

Listings match by host, path and nontracking query parameters. The same domain can have unrelated sellers. Different URLs may miss a match and a reused listing can conflate sellers. Select a message platform to match normalized wording within that platform. The community endpoint receives SHA-256 match hashes, a random browser identifier and structured choices. It stores a salted identifier, match hash, category, status and timestamp. Low-entropy hashes may be guessable. The main scanner separately receives the submitted contents to run its existing checks.

Community reports are unverified observations. The same browser can submit different issues. A browser ID is not a verified identity. Clearing storage can reset it. These reports never raise the automated scam probability, activate campaign status, send alerts or release funds. The authenticated reporting and appeal APIs remain separate. Do not expose the demo publicly without authentication, moderation, retention controls and abuse testing.


