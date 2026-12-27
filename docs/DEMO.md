# Five-minute walkthrough

Use the [local setup](LOCAL_SETUP.md) and a disposable account. No external key is required.

1. **0–1 min** Show the fictional menu label. Search “spicy chicken biryani under ₹300”. Point to the ₹320 floor. Change the query to ₹400 yourself and compare two dishes.
2. **1–2 min** Search “vegetarian dinner under ₹250”. Refine with “less spicy” and “no paneer”. Open Why this pick and inspect ingredients.
3. **2–3 min** Ask the assistant to check the search. Explain why a fictional dish cannot prove a restaurant serves it. Try “peanut allergy” and show the abstention.
4. **3–4 min** Use a disposable demo account. Save a dish, remove it, update Taste DNA, then review what reset preserves.
5. **4–5 min** Open [retrieval.csv](evaluation/retrieval.csv) and the precision tradeoff. Explain the small synthetic labels and how you would gather independent judgments.

## Alternate technical demonstration

Open What can I cook? and enter rice, coconut and ginger. Search for vegetarian dinner under ₹250. Identify the missing tags and explain the coverage denominator. Choose Find similar dishes. Show the shared ingredient facts and the retained price ceiling. In Ranking lab, compare coconut rice across five columns. Move the test spice slider and explain why only the final ranking changes. Report the MRR tradeoff and the limited synthetic labels.
