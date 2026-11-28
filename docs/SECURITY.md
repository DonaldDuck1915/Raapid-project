# Security, PHI and human oversight

## Status of this prototype
- **All data is synthetic.** The seven documents in `data/raw/` describe fictional patients (P-001 to P-005) with invented names, and each document says so. There is no real PHI anywhere in the repo, the tests or the logs.
- **This prototype is not HIPAA-compliant and makes no compliance claim.** Using TLS, Pydantic or a reputable model provider does not make a system compliant. Compliance is an organisational programme: risk analysis, policies, Business Associate Agreements, safeguards, training and audits.
- The NVIDIA API catalog's free developer tier is for prototyping. Prompts leave the machine, so it must never receive real patient data.

## What the prototype already does
| Control | Implementation |
|---|---|
| Secrets out of git | Keys only from env vars or `.env`; `.env` is in `.gitignore`; `.env.example` holds no secrets |
| Clear failure on a missing key | `ConfigError` with a fix-it message (exit code 2) |
| Log minimisation | The audit log stores ids, scores, codes, statuses, tokens and latency, but **not chunk text** |
| Redaction safety net | `logging_utils.redact` masks SSN, MRN, phone, email and DOB patterns in logged strings. It is not a de-identification method. |
| Patient isolation | Patient-scoped queries never retrieve another patient's chart. The verifier also rejects cross-patient evidence. |
| Untrusted document text | Chunks are wrapped as data, instruction-like text is flagged at ingest, and injected instructions can't produce codes |
| Human approval | `requires_human_review=true` for every code suggestion |

## What real clinical data would require (before any PHI touches it)
1. **Contracts:** a BAA with the LLM provider, the hosting provider and any logging or monitoring vendor, covering the exact API features used. Otherwise, run the model inside RAAPID's or the client's own environment.
2. **Encryption:** TLS 1.2+ in transit, and encryption at rest for documents, **embeddings** (they are derived from PHI), indexes, logs and backups, with managed keys.
3. **Access control:** SSO, role-based access on the minimum-necessary principle, patient- and tenant-scoped retrieval filters enforced server-side, and service-to-service authentication.
4. **Audit controls:** an immutable record of who viewed or approved which chart and code, and when, with model and prompt versions, retained for the CMS look-back period.
5. **Retention and deletion:** defined lifetimes for prompts, outputs, caches and logs. Zero or limited data retention on the provider side.
6. **De-identified dev and test data:** HIPAA Safe Harbor or Expert Determination (45 CFR §164.514) for anything used outside production.
7. **Security testing:** prompt-injection red-teaming, a penetration test, and dependency and container scanning.
8. **Clinical validation and change control:** precision and recall measured on a coder-labelled set, sign-off from coding compliance, and versioned rollout with rollback.

## Where a human stays in the loop, and why
- **Every suggested code is reviewed before it reaches a chart, a worklist or a payer submission.** Coding requires judgment (MEAT, specificity, encounter validity), liability for submitted codes sits with the organisation, model confidence is uncalibrated, and RADV audits need a defensible human decision.
- **Every `needs_review`, `refused` and `error` response goes to a reviewer queue.** No silent drops.
- **Prompt, model or code-table changes need sign-off**, gated by the eval suite.
