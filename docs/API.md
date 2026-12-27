# API changes

All paths below follow /api/v1. See [existing API](../API.md) and the local /docs schema. GET /ready checks for a readable dish row and returns 503 when unavailable. GET /health remains a process probe.

Authenticated DELETE operations return 204. /food/saved/{dish_id} removes the caller’s save events for a demo dish. /users/me/taste-profile resets scores, provenance, cuisines and liked/disliked ingredients while retaining dietary restrictions, history and memory. /agent/history removes conversation memories only. No endpoint here erases the entire account.

POST /food/search accepts query, budget_max, mode, exploration and limit. If an otherwise qualifying demo item exceeds the budget, clarification can report the minimum qualifying price while recommendations remains empty.

## Discovery and account extensions

POST /food/search accepts pantry (up to 30 ingredient tags), cuisine, meal and similar_to (a bundled dish ID). GET /food/facets lists available cuisine and ingredient spellings. These filters target fictional dishes only. The eligibility rules apply before similarity scoring. An example request is `{"query":"vegetarian under 250","pantry":["rice","ginger"],"meal":"main_course"}`.

POST /users/me/password requires current_password and new_password. POST /users/me/sign-out-all invalidates sessions. POST /users/me/close requires current_password. Successful operations return 204. The session version changes atomically, invalidating existing tokens on their next authenticated request. Closure disables the numeric ID, replaces login details and removes profile, events and memory.

See [Ranking lab](LAB.md) for POST /lab/compare and [Operations](OPERATIONS.md) for restricted GET /ops/metrics.
