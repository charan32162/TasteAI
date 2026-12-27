# Two decisions worth explaining

BM25 increases the influence of rare words and limits gains from repetition. Titles contribute twice. Hash vectors can collide for unrelated tokens. In the synthetic experiment those false hits hurt absent queries, so offline search relies on BM25. A configured embedding provider can contribute a second ranked list. Reciprocal rank fusion combines positions without assuming raw scores have the same scale.

The personalization score renormalizes its weights over known components. Missing taste measurements do not become invented ratings. Exploration can promote a new cuisine within three match points of the best remaining candidate. That preserves the first result and allows a measurable relevance versus variety tradeoff.
