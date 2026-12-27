# Catalog and evidence

```mermaid
flowchart TD
  JSON[Bundled synthetic JSON] --> Validate[Validate count, types and uniqueness]
  Validate --> Seed[Batch lookup and insert]
  Seed --> Demo[Demo dishes]
  Upload[Menu proposals] --> Review{Approved?}
  Review -->|Yes| Evidence[Menu evidence]
  Review -->|No| Hold[Exclude]
  Evidence --> Fresh{Fresh and conflict free?}
  Fresh -->|Yes| Retrieve[Eligible for retrieval]
  Fresh -->|No| Hold
```

The demo provider rejects malformed input. Partial ingredients and unknown allergen coverage are explicitly marked. Seeding updates attributes on matching fictional rows. It is not a full catalog synchronization mechanism. Use a fresh SQLite database to reproduce the benchmark.
