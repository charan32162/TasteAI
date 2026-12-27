# Scope and limits

## Demo data

The catalog maps 1,000 fictional dishes to one kitchen. Prices, ingredient tags and dietary labels are illustrative. A coverage score of 100% means all listed tags are present. Recipes, quantities, preparation times, nutrition and cross-contact are unknown. This demo cannot establish allergy safety or real restaurant availability.

## Ranking

The parser supports common English requests and a small alias list. Compound negations, regional names and multilingual queries need broader evaluation. Lunch and dinner map to main courses. The pantry matches complete ingredient tags. The quick ingredient filter narrows only visible results. Similar dishes preserve active query constraints, which can leave no alternatives for a narrow query.

The ranking lab uses local latent semantic analysis trained on the bundled catalog. It ignores stored profiles and cannot verify dietary safety. Name-heavy synthetic evaluations cannot establish real user satisfaction. The optional cross-encoder improved synthetic MRR but failed to abstain on all eight negative cases. Real user evaluation and temporal feedback experiments remain open.

## Operations

Browser tests cover Chromium. Additional screen reader, Safari, Firefox and accessibility testing remain. Metrics reset per process. Four concurrent requests raised p95 latency in the in-process SQLite experiment. Live PostgreSQL throughput, data retention and backup restoration need staging tests before hosting. Sign-in uses browser session storage. Account closure retains a disabled ID and does not remove contributed menu records or uploaded images. There is no email-based password recovery.

The optional meal planner, sourced food photography, verified live menus and public deployment are outside the shipped offline demonstration.
