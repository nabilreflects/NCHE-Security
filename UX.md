# NCHE Security · One-tap Check

The main screen answers one question before someone responds to a request. The person can type and press Check, paste for an automatic check, select a screenshot or share to an installed app on a supported device.

~~~mermaid
flowchart TD
  A["Message or website · Paste · Screenshot · Check"] --> B{Input}
  B -->|Screenshot| C[Read text locally]
  B -->|Text or link| D[Check on this computer]
  C -->|Readable| D
  C -->|Unreadable| E[BE CAREFUL]
  D -->|Strong warning| F[STOP]
  D -->|Thin, pending or failed| E
  D -->|Enough evidence and no flags| G[LOOKS OK]
  F --> H["One explanation · One action"]
  E --> H
  G --> H
  H --> I["Why? · Read aloud · New check"]
  I -->|Why?| J["Reasons · Reports · Feedback"]
  J --> K[Details with check results]
~~~

**Interaction budget.** From the open page, Paste runs immediately. Screenshot opens the system picker and selecting an image starts the check. Share targets hand off automatically. Clipboard permissions, installation, file navigation and OS confirmation can exceed the tap budget. The user can correct OCR and rerun. Never navigate to pasted destinations.

**Card.** The answer uses a label, sentence and action. Green indicates no flags in completed checks. Burgundy means verify or stop. If evidence is thin the card says “I am not sure.” A pending page check updates in place. Earlier results cannot replace a newer check. A STOP warning does not itself move or hold funds.

**Access.** Large text, visible keyboard focus, screen-reader labels and local English speech on request. Native disclosure preserves keyboard behavior. No countdown, auto-dismissal or audio by default. Aim for WCAG 2.2 AA. Full conformance remains unverified.

**Privacy.** Use the device-local server. The browser reads text if supported, otherwise the local OS reads a memory-only image. Only open Why? to query history. Feedback totals have no input, time, identifier or free text.
