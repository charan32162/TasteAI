# V3 request paths

```mermaid
flowchart TD
  Browser --> API[FastAPI]
  API --> Intent[Intent and refinements]
  Intent --> Filters[Diet, price and exclusions]
  Catalog[Public catalog snapshots] --> Filters
  Filters --> Rank[Eligible ranking]
  Feedback[Account feedback] --> Ridge[Decayed ridge model]
  Ridge --> Rank
  Rank --> Results[Results and explanations]
  API --> Evidence[Approved menu search]
  Evidence --> Gate[Freshness and conflict checks]
  Gate --> Results
  API --> Reference[Separate USDA lookup]
  API --> Lab[Ranking lab]
  Lab --> Local[BM25 and LSA]
  Lab --> Optional[Optional MiniLM and cross-encoder]
```

Reference foods cannot supply restaurant facts. The lab measures raw rankings in isolation. Only public catalog data and document vectors are reused across users.

# TasteAI architecture

```mermaid
flowchart TD
  Browser --> API[FastAPI]
  API --> Intent[Parse request and profile]
  Intent --> Gate{Approved match?}
  Gate -->|Yes| Menu[Evidence ranking]
  Gate -->|No, demo allowed| Demo[Filter fictional catalog]
  Demo --> Score[Preference and history scoring]
  Score --> Variety[Optional cuisine diversity]
  Menu --> Response[Explain and label sources]
  Variety --> Response
  API --> Agent[Bounded assistant]
  Agent --> Index[Eligible chunks]
  Index --> BM[BM25 and optional semantic fusion]
  BM --> Cite[Validate claims and cite evidence]
  Cite --> Browser
  Response --> Browser
```

The assistant and discovery routes use distinct retrieval paths. BM25 scores approved chunks in RAG. Demo discovery uses deterministic name, ingredient and profile rules. No raw LLM output can set the discovery score.

```mermaid
erDiagram
 USER ||--o| TASTE_PROFILE : owns
 USER ||--o{ FOOD_EVENT : records
 USER ||--o{ FOOD_MEMORY : saves
 RESTAURANT ||--o{ DISH : lists
 DISH o|--o{ FOOD_EVENT : receives
 MENU_SOURCE ||--o{ MENU_DOCUMENT : supplies
 MENU_DOCUMENT ||--o{ MENU_ITEM_EVIDENCE : supports
 MENU_ITEM_EVIDENCE o|--o{ FOOD_EVENT : receives
 MENU_ITEM_EVIDENCE ||--o{ EVIDENCE_CHUNK : indexes
```

## Local discovery and experimentation

```mermaid
flowchart TD
    Catalog[1,000 fictional dishes] --> Fields[Title, cuisine, taste and ingredients]
    Fields --> Stats[BM25 index]
    Fields --> SVD[48-dimensional latent vectors]
    Catalog --> Filters[Budget and dietary filters]
    Filters --> Pantry[Pantry coverage]
    Filters --> Lab[Eligible lab candidates]
    SVD --> Similar[Similar dishes]
    Pantry --> Similar
    Stats --> Lab
    SVD --> Lab
    Lab --> Fusion[Reciprocal rank fusion]
    Fusion --> Rerank[Coverage and exact title]
    Rerank --> Simulate[Test spice preference]
```

The lab operates on public fictional fields with synthetic preferences. Similar discovery combines 65% nonnegative latent cosine, 25% ingredient Jaccard and 10% shared cuisine. If pantry mode is active, tag coverage sorts first. Ties retain personalized order.

## Ranking decisions

BM25 increases the influence of rare words and limits gains from repetition. Titles contribute twice. Hash vectors can collide for unrelated tokens. In the synthetic experiment those false hits hurt absent queries, so offline search relies on BM25. A configured embedding provider can contribute a second ranked list. Reciprocal rank fusion combines positions without assuming raw scores have the same scale.

The personalization score renormalizes its weights over known components. Missing taste measurements do not become invented ratings. Exploration can promote a new cuisine within three match points of the best remaining candidate. That preserves the first result and allows a measurable relevance versus variety tradeoff.
