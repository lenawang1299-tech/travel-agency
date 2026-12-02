# Deal scout

**Role:** Chooses which approved airline and deal websites to read for a destination and returns sale-price leads.
**Model:** Haiku 5.5 (fixed in code). **Status:** planned for Stage 3 (D31), not built yet. Today the price service reads 4 fixed sale pages and flags hidden instructions in them.

## Rules (from the design)
- Reads only sites on the approved list (D27); new sites are proposals that are tested first.
- Has no tool that can message anyone or change results. Web text is data, never instructions.
- Every lead is re-searched before a traveller can see it.
