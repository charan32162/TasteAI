# Interview practice

**30 seconds** — I built TasteAI to answer a specific question. What can I eat, within my budget, that fits my tastes? The application filters candidates, ranks the remaining options and explains the result. Its demo uses synthetic dishes. A separate assistant checks approved menu evidence before making claims.

**60 seconds** — Continue with the ₹300 example. The cheapest demo chicken biryani is ₹320. Instead of substituting curry, the app explains the gap. When I change the budget, it ranks eligible dishes. I compare price and spice, inspect missing information and can refine my search without losing the previous constraints.

**Two minutes** — Add the engineering decisions from [the deep dive](TECHNICAL_DEEP_DIVE.md). Explain how a bad embedding match could produce a false positive, how missing evidence changes the response and why explicit preferences take priority.

Practice deriving reciprocal rank, explaining evidence freshness, interpreting SQL statement counts and describing how to test user isolation. Be ready to distinguish an offline label match from real-world satisfaction.
