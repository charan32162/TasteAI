# Optional neural ranking

The offline default remains BM25. The Ranking Lab can compare two quantized CPU models. Both upstream cards declare Apache-2.0. The [dense model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) maps English texts to 384 dimensions. The [cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) jointly scores a query and candidate. The verified ONNX AVX2 variants and tokenizers total about 46 MiB. Checkpoints stay outside Git. Pins and SHA-256 checks are in tasteai/neural.py.

## Reproduction on an x86-64 AVX2 host

After the base installation, run the following in PowerShell. Only the explicit preparation command downloads model assets. No API keys are required.

```powershell
python -m pip install -r tasteai/requirements-neural.txt
python -m tasteai.neural --download
python -m tasteai.evaluation.v3
python -m tasteai.evaluation.grounding
$env:TASTEAI_TEST_NEURAL="true"
python -m unittest tasteai.tests.test_neural
$env:TASTEAI_NEURAL="cross"
python -m uvicorn tasteai.app:app
```

The default mode is off. Select dense to skip the cross-encoder or cross to enable both. TASTEAI_MODEL_DIR defaults to .neural. SQLite stores only catalog vectors keyed by model revision and document hash. Updates reuse unchanged text and transactionally remove obsolete rows. Use --rebuild for a fresh index. A 1,000-row cosine scan avoids separate vector infrastructure. Each worker has one model cache and a nonblocking inference lock. Missing files, busy workers and optional provider errors preserve the existing lists. TASTEAI_NEURAL_SOURCE selects fusion, dense or blend. TASTEAI_NEURAL_K defaults to 12, bounded to 1–40. TASTEAI_NEURAL_TIMEOUT_MS defaults to 500. This cooperative deadline discards slow results between batches, excluding cold initialization. It cannot interrupt an in-flight native call. ONNX Runtime telemetry is explicitly disabled. The benchmark ran with new network sockets denied after the initial run was blocked for attempted telemetry.

## [Measured ablation](results.json)

The earlier synthetic corpus sampled 77 exact catalog names among 107 requests, which favors lexical matches. The new 258 AI-authored probes combine 25 ingredient concepts and ten templates, plus eight missing or conflicting requests. Metadata predicates determine relevance independently of the rankings. Development and validation each use distinct ingredient sets, with 12 other ingredients reserved for the 128-query test. Templates overlap between partitions. No human judgments or production traffic were used. All documents were available when fitting unsupervised LSA.

| Held-out method | MRR@10 | NDCG@5 | Added p50 ms |
|---|---:|---:|---:|
| BM25 | .5451 | .4167 | 1.33 |
| LSA | .5331 | .4570 | .40 |
| Dense | .5722 | .4179 | 4.65 |
| Equal lexical and dense blend | .5942 | .4642 | 1.68 |
| Neural reciprocal rank fusion | .5808 | .4602 | .40 |
| Cross-encoder over fusion | .6624 | .5374 | 102.89 |

This is a raw retrieval comparison before eligibility gates. Stage times are incremental, not standalone request latency. The spice-profile ablation uses the existing LSA hybrid with synthetic targets. It measures no real user satisfaction. Labels require exact ingredient tags, so valid substitutes may be penalized. Neural retrieval returned results on every empty-label test case. Cross-encoding improved first-hit quality but added significant CPU latency, reinforcing opt-in use with hard filters. Linux peak RSS was 210,328 KiB with cached vectors. ONNX Runtime 1.32.0 and tokenizers 0.23.3 ran with one inference thread.

[Grounding checks](grounding.json) separately apply the actual discovery ranker to 12 curated prompts. They inspect specific hard conditions, citation IDs, names and prices only. They do not validate all factual claims, food safety or the complete language space.

## Abstention and coverage

Of the 128 test requests, 119 have one or more relevant dishes and contribute to ranking metrics. Nine have empty relevance sets. Eight were deliberate no-match cases. The ninth, “now I want mild chilli dishes”, has no matching record under the spice and ingredient predicates.

The `supported` comparison checks the raw cross-encoder top ten against discovery constraints and requires a shared indexed term after alias normalization and removal of common connecting words. It preserves order without refilling the list. In the interactive lab, eligibility is applied before retrieval, so its candidate pool can differ. No score threshold was fitted. The raw columns remain visible.

| Held-out measure | Raw cross-encoder | Filtered |
|---|---:|---:|
| Correct abstentions | 0/9 | 8/9 |
| False positives on empty queries | 9/9 | 1/9 |
| Coverage of answerable queries | 119/119 | 95/119 |
| False abstentions | 0/119 | 24/119 |
| MRR@10 | 0.66235 | 0.62115 |
| NDCG@10 | 0.52363 | 0.48612 |
| Precision@5 | 0.52269 | 0.48908 |
| Recall@10 | 0.31853 | 0.29256 |

The filter abstained correctly on five of six empty validation cases. On the local CPU run its incremental median time was 0.82 ms. Shared terms can miss translations and misspellings or match irrelevant words. This remains a diagnostic option. Reproduce with `python -m tasteai.evaluation.v3` after model setup.
