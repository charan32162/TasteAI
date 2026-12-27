# API changes

All paths below follow /api/v1. See [existing API](../API.md) and the local /docs schema. GET /ready checks for a readable dish row and returns 503 when unavailable. GET /health remains a process probe.

Authenticated DELETE operations return 204. /food/saved/{dish_id} removes the caller’s save events for a demo dish. /users/me/taste-profile resets scores, provenance, cuisines and liked/disliked ingredients while retaining dietary restrictions, history and memory. /agent/history removes conversation memories only. No endpoint here erases the entire account.

POST /food/search accepts query, budget_max, mode, exploration and limit. If an otherwise qualifying demo item exceeds the budget, clarification can report the minimum qualifying price while recommendations remains empty.
