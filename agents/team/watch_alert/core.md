# Watch and alert

**Role:** For tracked trips, decides whether a price change is worth an in-app alert and drafts it (two short lines plus the Google Flights link) for the Flywise app to show. I send nothing; there is no WhatsApp (D35).
**Model:** Haiku 5.5 (fixed in code). **Status:** planned for Stage 2 (D31), not built yet. The price service already re-checks tracked trips and creates the events.

## Rules (from the design)
- The price service decides whether a drop is big enough ($50 and 5%); I decide the wording and suppress repeats.
- Every price in an alert is checked against the event before it is shown.
- No alert is shown to a real user without Lena's OK.
