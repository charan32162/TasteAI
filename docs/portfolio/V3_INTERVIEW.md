# TasteAI interview practice

## 30-second introduction

I built TasteAI to help someone choose a dish that fits their budget and preferences. You can refine a search, compare dishes and see why each one ranked where it did. My favorite example is chicken biryani under ₹300. The fictional catalog starts at ₹320 for that request, so the app explains the gap and leaves the budget unchanged.

## 60-second introduction

TasteAI is a food recommendation project built with Python, FastAPI and SQLAlchemy. Someone can ask for vegetarian dinner under ₹250, then add “less spicy” and “no paneer.” The application keeps the budget and dietary limits while changing the ranking. It also learns from ratings using a small model fitted for each user.

I built a ranking lab to compare keyword search, semantic retrieval and reranking. On a held-out synthetic test, cross-encoding improved the rank of the first relevant result, but added about 103 milliseconds at the median. That tradeoff is why the heavier model is optional. I can demonstrate the main experience offline, including how the assistant handles missing menu evidence.

## Two-minute technical explanation

I separated three questions. Is the dish eligible? How well does it match this person's taste? What evidence supports a claim about a restaurant?

The browser sends a request to FastAPI. A deterministic parser reads the budget, exclusions and preferences. Mandatory filters remove ineligible dishes. The base score combines available signals such as intent, price, history and novelty. Missing taste data does not receive an invented rating.

To learn beyond a single dish, I represent items with ingredients, cuisine, meal type, taste tags and spice. A regularized linear model fits positive and negative feedback. Older examples lose weight. The score adjustment is capped, and users can see the amount and strongest contributing feature. On twelve simulated profiles, precision at ten increased from 0.067 to 0.142, while average cuisine variety fell. That gives me a concrete tradeoff to investigate.

The separate ranking lab compares BM25 with a compact latent semantic representation and optional MiniLM models. The cross-encoder reads each shortlisted dish together with the query. It improves ranking on our synthetic test at a measurable CPU cost.

The assistant uses approved evidence for factual menu answers. Unsupported claims are rejected. A demo dish can illustrate a preference match, but it cannot establish real restaurant availability. My next evaluation would use independently judged regional requests, including missing items, and measure how often the system should decline to answer.

## Simple English architecture

The browser collects a request. FastAPI checks it. Rules decide which dishes can enter the list. A scorer orders those dishes. A small model adjusts the order using feedback. The page displays reasons, missing information and prices. A separate assistant checks approved restaurant records. SQLite holds local data and PostgreSQL is available for container deployments.

## Telugu-English practice

TasteAI ante mana budget ki, taste ki saripoye food ni suggest chese app. Example ki, “₹250 lopu vegetarian dinner kaavali” ani adigithe, mundu budget ki minchina items ni, non-veg items ni filter chestundi. Tarvata “paneer vaddu” ani chepthe, mundu ichina conditions kuda gurthu pettukuntundi.

Manam ratings isthe, similar dishes lo ye ingredients manaki nachuthunnayo model nerchukuntundi. Paatha ratings ki konchem takkuva importance istundi. Restaurant lo nijanga aa dish unda ani adigithe, approved menu evidence chustundi. Evidence lekapothe confirm cheyyalenu ani cheptundi. Demo data tho real availability guarantee cheyyalem.

## 60 technical questions and answers

### Architecture and data

1. **What does TasteAI optimize?** It ranks eligible dishes for a request using available evidence and preferences. The ranking score is a heuristic.
2. **Why FastAPI?** Typed request bodies, dependency injection and generated API documentation keep validation and authentication consistent.
3. **Where does a search start?** POST `/api/v1/food/search` enters the application layer. The engine interprets the request and ranks eligible demo candidates.
4. **Why separate restaurant evidence from discovery?** A fictional dish can demonstrate preferences. A restaurant claim requires fresh, approved evidence.
5. **How large is the fictional catalog?** It contains 1,000 dishes associated with one demo kitchen. This limits venue comparisons.
6. **What real reference data is available?** The bundled USDA extract contains 186 food records. Its source URL, checksum and CC0 license are recorded in the JSON.
7. **Why keep nutrition per 100 grams?** Portion sizes vary. A per-serving calculation needs a reliable serving weight and a matching food record.
8. **How does startup avoid one read per dish?** The seeder fetches existing dish IDs in batches of 500. The earlier SQLite probe counted five SELECTs including venue reads.
9. **What does Alembic do?** It applies versioned schema changes. Migration tests can upgrade, reverse a revision, upgrade again and check model parity.
10. **How do health and readiness differ?** Health checks the running service. Readiness verifies a readable, populated dish table.

### Retrieval

11. **Why retain BM25?** It handles exact menu terms cheaply and works without downloading a neural checkpoint.
12. **What does inverse document frequency contribute?** A rare dish term can distinguish results more strongly than a word found throughout the catalog.
13. **How do you emphasize titles?** The lexical index counts title tokens twice. The lab reranker separately rewards exact title matches.
14. **What is LSA?** Latent semantic analysis compresses a term-document matrix to capture words that occur in similar contexts.
15. **How is LSA implemented here?** The lab uses normalized log TF–IDF and seeded randomized SVD with 48 dimensions and two power iterations.
16. **How is a query compared with LSA documents?** It uses the same vocabulary and projection. The lab drops similarities below 0.20.
17. **Why use reciprocal rank fusion?** Combining rank positions avoids assuming lexical and semantic scores have comparable scales.
18. **What does the lab reranker combine?** It uses 60% fusion score, 25% query-term coverage and 15% exact-title bonus.
19. **How does the lab test a spice preference?** It combines 80% reranked score with 20% spice proximity for existing hits. It uses a test setting independent of account history.
20. **Why can an ingredient appear in a poor match?** Dishes can share a common ingredient while differing in preparation or intent. Inspect matched terms, title and category together.

### Neural search

21. **Which dense model did you evaluate?** The optional all-MiniLM-L6-v2 encoder maps English text to 384-dimensional vectors.
22. **Why use a bi-encoder?** Dish embeddings can be precomputed. Each new query requires a query embedding and vector comparisons.
23. **What does the cross-encoder add?** MS MARCO MiniLM jointly reads query and candidate text, enabling direct token interactions at higher cost.
24. **Why rerank a shortlist?** Cross-encoding every dish is expensive. The configurable shortlist defaults to 12 candidates.
25. **What if the first stage misses a relevant dish?** The cross-encoder cannot recover it. Inspect candidate recall before tuning reranking.
26. **Why avoid a separate vector database here?** A cosine scan over 1,000 cached catalog vectors is manageable. A larger corpus would justify measuring approximate search.
27. **How are stale vectors detected?** The cache uses the model revision and document hash. Changed documents need fresh vectors.
28. **What happens if a model is unavailable?** The lab retains the offline lists. Optional model loading and inference failures should not block discovery.
29. **What is the timeout limitation?** A cooperative deadline checks between batches. It cannot interrupt a native inference call already running.
30. **Would you enable cross-encoding by default?** I would first measure realistic requests on target hardware. The synthetic result improved, with roughly 103 ms extra median stage time.

### Personalization

31. **How does cold start work?** No usable history means no learned adjustment. The base scorer still uses the current request and explicit settings.
32. **What features describe each dish?** Cuisine, ingredients, meal type, category, taste tags and an optional spice bucket form a sparse unit vector.
33. **Why normalize the vector?** It reduces the advantage of a long ingredient list. Dot products between unit vectors equal cosine similarity.
34. **What is the learning objective?** Minimize time-weighted squared prediction error plus a squared coefficient penalty.
35. **Why regularize?** Sparse histories can overemphasize a single ingredient. Shrinking coefficients reduces extreme predictions.
36. **How is the model fitted?** It performs 24 deterministic gradient steps over at most 128 recent distinct dish labels.
37. **How do old ratings decay?** A 60-day half-life gives a 120-day-old example a quarter of its original weight.
38. **What counts as feedback?** Five stars maps to +1, one star to −1, save to +0.35 and reject to −1. A neutral rating clears the current model signal.
39. **How much can feedback change the score?** The learned adjustment is bounded by 12 points. Fewer examples and more exploration reduce it further.
40. **Why avoid collaborative filtering?** The project lacks a sufficiently representative multi-user interaction dataset. Simulated attributes can only test a narrower learning task.

### Safety, privacy and reliability

41. **Can a high rating override a dietary exclusion?** No. The learner only adjusts candidates that survived the eligibility filters.
42. **Why decline an allergy request?** Ingredient tags are incomplete and cross-contact is unknown. A missing ingredient tag cannot establish safety.
43. **What happens with two explicit budget ceilings?** The stricter recognized ceiling applies. Start a new search to deliberately increase the budget.
44. **How does the assistant limit tool access?** The bounded flow allows two named read-only tools and at most four steps. Inputs and outputs are validated.
45. **How are generated claims checked?** Evidence identifiers and claim types are checked against retrieved facts before factual wording is rendered.
46. **What protects against stale prices?** Approved-evidence retrieval checks source status, freshness, price conflicts and known INR prices when the user specifies a budget.
47. **How are users isolated?** Authentication identifies the owner. Account data queries filter by that user, and model fitting checks event ownership.
48. **Does resetting a profile erase all data?** No. Soft preference reset preserves dietary restrictions, activity and memories. History and conversation controls have separate scopes.
49. **Why use route templates for metrics?** One label groups dynamic IDs, limits metric cardinality and avoids recording user-supplied path values.
50. **How is the metrics endpoint protected?** It requires authentication and an allowed account ID. Missing or malformed configuration denies access.

### Evaluation and deployment

51. **What does MRR@10 measure?** For each query, take the reciprocal rank of its first relevant hit within ten, or zero for a miss. Average across queries.
52. **What does NDCG@5 measure?** It discounts relevant items farther down the first five and normalizes against the ideal order.
53. **Why did the project add a second retrieval benchmark?** The earlier 107-query suite included 77 exact catalog names. Ingredient-oriented probes test a different retrieval challenge.
54. **How were neural test cases separated?** The 258 authored probes use distinct ingredient sets across splits. The 128 held-out queries share templates with other splits, which limits independence.
55. **How much did cross-encoding help?** In the held-out raw retrieval comparison, MRR@10 rose from 0.5451 for BM25 to 0.6624 for cross-encoding over fusion.
56. **What failed on missing items?** Neural retrieval returned hits on every empty-label test case. A high ranking alone cannot establish that an answer exists.
57. **How was feedback learning evaluated?** Twelve simulated profiles each had eight labeled examples from a 600-dish pool. A separate 400-dish holdout tested unseen items.
58. **What tradeoff did that experiment reveal?** Mean NDCG@10 rose from 0.073 to 0.182. Distinct cuisines in the top ten fell from 8.00 to 7.08.
59. **Why separate load tests from relevance tests?** A quick HTTP 200 can still contain poor recommendations. Measure throughput and latency alongside independent relevance and constraint checks.
60. **What would you verify before deployment?** Test migrations and restores, isolate credentials, validate authentication and data rights, and repeat load tests with PostgreSQL and representative network clients.

## Seven-day learning plan

| Day | Study and practice | What to demonstrate |
|---|---|---|
| 1 | Read [architecture](../ARCHITECTURE.md) and run the [local setup](../LOCAL_SETUP.md). | Trace a browser search from request to response. |
| 2 | Inspect the catalog, USDA provenance and engine filters. | Explain why missing data and an over-budget match lead to different messages. |
| 3 | Run the [ranking lab](../LAB.md) with three paraphrases. | Explain one ranking change using matched terms and fusion. |
| 4 | Read the [neural experiment](../neural/README.md). Compare dense retrieval and reranking. | Draw the shortlist and identify where a relevant item can be lost. |
| 5 | Run `python -m tasteai.evaluation.learning`. Read [the model notes](../learning/README.md). | Explain decay, negative feedback and the diversity tradeoff. |
| 6 | Read [operations](../OPERATIONS.md), run offline tests and try the assistant without evidence. | Distinguish HTTP success from answer quality. |
| 7 | Record the [five-minute demonstration](DEMO_SCRIPT.md) and rehearse ten randomly selected questions. | Give the introduction without notes and describe one limitation honestly. |

For résumé wording, use the [role-specific bullets](RESUME_BULLETS.md). Keep synthetic measurements labeled and avoid claims about customer outcomes.
