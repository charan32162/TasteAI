# API changes

All paths below follow /api/v1. See [existing API](../API.md) and the local /docs schema. GET /ready checks for a readable dish row and returns 503 when unavailable. GET /health remains a process probe.

Authenticated deletion returns 204. DELETE `/food/saved/{dish_id}` removes the caller’s bookmarks for one demo dish.

POST /food/search accepts query, budget_max, mode, exploration and limit. If an otherwise qualifying demo item exceeds the budget, clarification can report the minimum qualifying price while recommendations remains empty.

## Discovery and account extensions

POST /food/search accepts pantry (up to 30 ingredient tags), cuisine, meal and similar_to (a bundled dish ID). GET /food/facets lists available cuisine and ingredient spellings. These filters target fictional dishes only. The eligibility rules apply before similarity scoring. An example request is `{"query":"vegetarian under 250","pantry":["rice","ginger"],"meal":"main_course"}`.

POST /users/me/password requires current_password and new_password. POST /users/me/sign-out-all invalidates sessions. POST /users/me/close requires current_password. Successful operations return 204. The session version changes atomically, invalidating existing tokens on their next authenticated request. Closure disables the numeric ID, replaces login details and removes profile, events and memory.

See [Ranking lab](LAB.md) for POST /lab/compare and [Operations](OPERATIONS.md) for restricted GET /ops/metrics.

## Discovery constraints

POST `/api/v1/food/search` accepts a natural-language `query` and an optional numeric `budget_max`. The response keeps the query, separates `reference_dish` from `target_dish`, and exposes ingredients, dietary rules, preparation restrictions and budget scope. A reference alone does not require its ingredients.

Use whole rupees from 1 to 100,000. “Under”, “below” and “less than” set `budget_max_inclusive` to false. “Within”, “up to”, “maximum” and a structured maximum include the boundary. Ranges include both ends unless another stricter limit applies. The tightest ceiling wins. A compatible “around” price is a soft `budget_target`. A hard budget requires a known INR price or an entire qualifying range. Group totals require clarification. The server never divides them automatically.

Try `{"query":"non-veg dinner from ₹150 to ₹1,000, no fish","budget_max":350}`. Saved dietary restrictions still apply. Unsupported or conflicting constraints can return no candidates. Ingredient labels cannot establish allergen safety.

The `price_source` field distinguishes synthetic catalog prices, user-provided menu photos, verified observations, other menu observations and unknown or unverified prices. Approval of a source alone does not verify every observation. No guessed price fills a missing value. Legacy `match_percent` is a ranking score. The Friend Taste Match endpoint retains its existing path, POST `/food/taste-transfer`.

## Feedback and memory

POST `/food/feedback` accepts one of `dish_id` or `evidence_id`. Clients may send a unique `request_key` per submission. An identical retry for the same account returns the original event. Conflicting reuse returns 409. GET `/food/history` accepts `offset` and `limit` (1–100).

| Authenticated request | Effect |
| --- | --- |
| PATCH `/food/history/{event_id}` with `{"rating":2}` | Correct an existing rating from 1 to 5 and recompute the profile. |
| DELETE `/food/history/{event_id}` | Remove one event and recompute from remaining feedback. |
| DELETE `/food/history` | Clear meals and feedback. Bookmarks remain. |
| PATCH `/users/me/taste-profile` with `{"learning_enabled":false}` | Keep current preferences active. Activity recorded while paused stays out of future learning. |
| DELETE `/users/me/taste-profile` | Reset levels, cuisines and likes. Preserve dietary rules, exclusions, memories and activity. Disable learning from existing events. |
| DELETE `/agent/history` | Clear conversation memories. Entries from the memory form remain. |
| DELETE `/food-memory/{memory_id}` | Forget one memory belonging to the caller. |

POST `/food-memory` and POST `/agent/chat` accept an optional IANA `time_zone` such as `Asia/Kolkata`. The browser supplies its zone. “Today” expires at the next midnight in that zone, stored and returned as UTC. Older clients that omit the field use server-local midnight. Unknown zones return 422. Temporary and permanent entries can be removed independently. Repeating an inference cannot downgrade an explicit preference.

In signed-in agent chat, “This meal” applies only to the current request. “Forget my previous preference” removes the most recent conversation memory. Use the password-confirmed account closure operation described above to remove the profile and all personal activity. See [preference ranking](PERSONALIZATION.md) for migration limits.
