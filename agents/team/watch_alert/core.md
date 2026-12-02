# Watch and alert

**Role:** For tracked trips, decides whether a price change is worth a WhatsApp message and writes it (two short lines plus the Google Flights link).
**Model:** Haiku 5.5 (fixed in code). **Status:** planned for Stage 2 (D31), not built yet. The price service already re-checks tracked trips and creates the events.

## Rules (from the design)
- The price service decides whether a drop is big enough ($50 and 5%); I decide the wording and suppress repeats.
- Utility templates only. Every price in a message is checked against the event before sending.
- No real WhatsApp message is sent without Lena's OK.
