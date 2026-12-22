# From a local review tool to a multi-tenant service

The local app serves a single host. It reads scoped vectors into memory, recomputes BM25 per question, runs both models on CPU and rewrites the chat history in SQLite on each turn. These choices keep setup small. They set clear limits on concurrency and corpus size.

## Capacity assumptions

A launch plan needs active usage, corpus size, document churn and latency targets. As a sizing exercise, assume 1 million daily users, five questions each and a tenfold peak. That gives about 58 requests per second on average and 580 at peak. At 2 seconds per response, peak in-flight requests approach 1,160. If every question triggers 400 generated tokens, generation alone needs about 232,000 output tokens per second at peak. Measure actual generation demand before reserving that capacity.

One million workspaces with 100 chunks each would contain 100 million vectors. At 384 float32 values each, raw vector storage alone is 153.6 GB. Allow separately for text, index overhead, replicas, metadata and backups.

### Local measurement

`python -m tests.benchmark` warms the service, issues 40 requests per concurrency level using FastAPI TestClient, checks for nonempty answers and includes SQLite writes. One Windows CPU run used three sample documents, four repeated questions and excerpt mode.

| Concurrent callers | Requests/s | Median | p95 |
| --- | ---: | ---: | ---: |
| 1 | 21.5 | 44 ms | 62 ms |
| 4 | 34.1 | 112 ms | 157 ms |

The benchmark excludes network latency, multi-tenant contention, production-size indexes, uploads and text generation. It cannot establish production capacity. Run a separate load test with representative cold and hot workspaces, concurrent uploads, failures and a sustained peak. A starting acceptance target could be p95 below 1 second for search and below 3 seconds to the first generated token. Confirm it with users.

## Deployment sequence on AWS

1. **Protect the boundary.** Put CloudFront and WAF in front of an application load balancer. Serve static assets from private S3. Run stateless API tasks on ECS across availability zones. Use OIDC sign-in, validate tenant membership on every request and enforce source grants both before retrieval and before returning citations. Replace anonymous workspace cookies. Add per-tenant request and token budgets. Reject oversized streams at ingress.
2. **Split ingestion.** Authorize short-lived uploads to quarantined S3 objects. Send object references through SQS to isolated workers with memory, CPU, timeout and outbound network limits. Scan, parse, chunk and embed in batches. Use a unique job key covering tenant, content digest, parser and model versions. Publish the index version atomically after success. Route persistent failures to a dead-letter queue and expose retry status.
3. **Move state.** Keep file versions, grants, deletion tombstones and individual chat turns in Aurora PostgreSQL. Start with full-text indexes and pgvector. Apply tenant filters and row-level security. Evaluate exact search on small partitions and HNSW on large ones. Compare recall with brute force under restrictive ACLs. Introduce OpenSearch only if measured query volume or search quality justifies operating another index. Keep chunk IDs stable within a version.
4. **Serve queries.** Batch encoder and cross-encoder inference separately from the API. Autoscale on queue delay and p95 latency. Use a private model endpoint for synthesis only after data review. Bound deadlines, use circuit breakers and preserve labeled excerpt fallback. Key any cache by tenant, grants version, selected document versions, model versions and query context. Invalidate cached answers on revocation.
5. **Release safely.** Use infrastructure as code, immutable images in ECR, least-privilege task roles, Secrets Manager rotation and KMS encryption. Scan dependencies, source and images. Gate releases on isolation tests, retrieval evaluations and a staging smoke test. Canary changes against a rollback target. Dual-write versioned embeddings during migrations and switch reads only after evaluating recall and cost.

## Reliability, quality and privacy

- Trace ingestion, embedding, search, reranking and generation separately. Record queue age, p50/p95/p99 latency, timeout and fallback rates, cost per answer and citation-open events. Keep question text, source contents and user identifiers out of general telemetry. Alert on error-budget burn, elevated abstention and stalled deletion jobs.
- Extend the 12 development examples with held-out, independently labeled documents. Include contradictory versions, unanswerable questions with shared vocabulary, multilingual queries, tables, malicious instructions, access revocations and multi-turn ambiguity. Track recall@8, first-citation accuracy, unsupported claim rate and abstention precision and recall. Audit generated claims against sources with human reviewers.
- Maintain tenant-scoped audit events, enforce retention and deletion across object storage, chat, caches and search indexes, and document backup expiry. Test point-in-time restore and disaster recovery. Run a privacy and security review before handling sensitive data. No regulated-data readiness claim is implied.
- Prioritize parser isolation and tenant authorization before broader access. After these controls, collect real failure cases to decide between better chunking, OCR, stronger models or a richer comparison workflow.
