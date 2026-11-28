# Company Comparison: Charta Health, Martlet AI, Persistent Systems (and RAAPID)

**Research date:** 2026-11-28
**Method:** Official company websites and vendor press releases were read on the research date. Trade press was used only for funding/background. Every capability claim below is **vendor-stated marketing** unless marked otherwise; none of the accuracy figures has been independently verified, and no vendor publishes its evaluation methodology on the pages read.

**Legend**
- **[V]** = verified as *publicly stated* on the cited page (not verified as true in practice)
- **[I]** = my technical interpretation / inference
- **[N/S]** = not stated on any page read

---

## 1. Charta Health

**Sources read**
- Homepage: https://www.chartahealth.com/
- Risk adjustment solution: https://www.chartahealth.com/solutions/risk-adjustment
- Autonomous coding solution: https://www.chartahealth.com/solutions/autonomous-coding
- Funding news: https://www.mobihealthnews.com/news/charta-health-raises-55m-launches-new-ai-coding-tools
- Funding news (Series A): https://www.fiercehealthcare.com/health-tech/charta-health-picks-22m-automated-chart-review

Not read (linked from the site, listed for Phase 2 follow-up): `/products/smart-coding-platform`, `/products/retrospective-risk-adjustment`, `/products/automated-second-pass-qa`, `/products/radv-audit-management`, `/ai-chart-review`.

### 1.1 What problem does it solve?
- **[V]** Positions itself as "the AI chart review platform" that scales pre-billing chart review "across 100% of patient encounters" (homepage).
- **[V]** Problem framing: extending pre-billing chart review to every encounter "was historically too costly and time-consuming" (autonomous coding page).
- **[V]** Serves both providers (autonomous coding, revenue discovery, payer compliance, clinical quality, risk adjustment, provider feedback, CDI) and payers (retrospective and prospective risk adjustment, automated second-pass & QA, Smart Coding Platform, RADV & audit management, HEDIS, clinical chart intelligence) per site navigation.

### 1.2 User workflow (as published)
1. **[V]** *Automated chart pull* — "connects to your EHR to pull charts directly – no manual uploads or exports required."
2. **[V]** *Automated pre-billing chart audits* — when a provider closes a note, Charta "identifies the encounter type and runs the analysis modules designed for that type of note."
3. **[V]** *Action on findings* — "choose from direct autocorrect in your EHR, send automated notes to providers, or queue charts for human intervention."
4. **[V]** *Reporting* — dashboards for revenue capture, clinical quality, documentation compliance.

### 1.3 Major capabilities
- **[V]** "Smart Scan technology for HCC evidence detection" (risk adjustment page).
- **[V]** "AI-powered HCC coding software identifies every diagnosis supported by clinical documentation."
- **[V]** Smart Coding Platform tagline: "Give your coders AI that puts the strongest evidence first."
- **[V]** Autocorrect of E/M levels (example 99212 → 99213 based on documented MDM).
- **[V]** Company-stated outcomes: "11% revenue uplift", "98% RAF accuracy" (payer nav), "10.6x the chart coverage per FTE and a 72% improvement in accuracy over internal teams" (Fierce, "according to the company").

### 1.4 How diagnoses connect to evidence
- **[V]** Gives "reviewers with direct citations to accelerate validation" (risk adjustment page).
- **[N/S]** Citation granularity (sentence, page, character span), UI, or method.
- **[I]** "Strongest evidence first" implies evidence *ranking* per suggested code, i.e., more than one candidate evidence span is scored and ordered. This maps directly to our design: return multiple evidence chunks per suggestion, ordered by support strength.

### 1.5 Lessons for RAAPID's assignment
- **[I]** *Evidence-first reviewer UX*: the output's job is to let a coder verify fast. Our JSON should put `citations[]` (chunk id + quoted text) next to each claim, not at the end.
- **[I]** *Encounter-type-aware processing*: Charta routes by note type. For us, store `doc_type` metadata (progress note / coding guideline / payer policy) and filter retrieval by it.
- **[I]** *Three-way action routing* (autocorrect / notify / human queue) maps to our `status` field: `answered`, `needs_review`, `refused`.
- **[V→I]** Charta employs CPC/CRC-certified engineers (homepage; Fierce). Lesson: coding-domain knowledge is part of the product. Our eval set should be written with ICD-10-CM guideline rules in mind (e.g., uncertain diagnoses).

### 1.6 Relevant capabilities for the assignment
Evidence citation, unsupported-diagnosis flagging (implied by "every diagnosis supported by clinical documentation"), human-in-the-loop queue. **Not relevant:** EHR autocorrect, revenue dashboards, provider feedback.

**Security/compliance:** **[N/S]** No HIPAA, SOC 2 or HITRUST claim on the pages read (privacy policy not read).

---

## 2. Martlet AI (John Snow Labs spinout)

**Sources read**
- Homepage: https://martlet.ai/
- RADV solution: https://martlet.ai/solutions/radv
- Trust page: https://martlet.ai/trust
- Launch release (2025-07-01): https://www.johnsnowlabs.com/john-snow-labs-launches-martlet-ai-setting-new-standards-for-risk-adjustment-with-healthcare-large-language-models/
- RADV release (2025-10-21): https://www.johnsnowlabs.com/martlet-ai-launches-radv-audit-readiness-platform-to-help-health-plans-prepare-for-cms-audit-expansion/

### 2.1 Product offering
- **[V]** HCC coding platform covering "RADV, retrospective, and prospective" workflows (homepage).
- **[V]** "Modular HCC Engine" for "suspecting, retrospective coding, and audit readiness" (RADV release).
- **[V]** Annual license, "no per-token fees, no per-chart fees, no success commission" (trust page).

### 2.2 Problem solved
- **[V]** HCC coding "directly influencing reimbursement"; payers want to "bring these capabilities in-house" (launch release).
- **[V]** "CMS is now auditing every eligible Medicare Advantage contract, every year" (RADV page) → audit defensibility is a year-round need.

### 2.3 Workflow
- **[V]** Retrospective: **Ingest → Prioritize → Validate → Review → Submit** (homepage). Prioritize = charts "ranked by expected RAF impact and documentation strength."
- **[V]** RADV review levels: Level 01 automated validation → Level 02 certified coder (exceptions) → Level 03 QA/audit lead (sample) → Level 04 compliance sign-off (RADV page).
- **[V]** Each code ends as "supported with evidence, flagged for deletion, or routed to your team as an exception" (RADV page).
- **[V]** Ingestion: FHIR R4, HL7, CCDs, claims extracts, scanned PDFs with OCR (homepage / RADV page).

### 2.4 Evidence and auditability
- **[V]** "Every HCC links to MEAT evidence at the chart-sentence level" (homepage).
- **[V]** Evidence packet per HCC: "evidence sentence, source page, date of service, provider, signature, MEAT signals" (RADV page).
- **[V]** "Every AI decision recorded: who acted, what changed, when, with which model version" (trust page); "Once recorded, a decision cannot be altered or removed" (RADV page); trail built for CMS's 10-year look-back (trust page).
- **[V]** "Calibrated confidence score"; "You set the confidence thresholds"; exceptions "ranked so the highest-value and weakest-evidence ones surface first."
- **[N/S]** How confidence is computed or calibrated; scale; defaults.

### 2.5 Production architecture lessons
- **[V]** Deployment: "On-premises, private cloud (AWS, Azure, GCP), or air-gapped"; "no vendor cloud, no external AI API calls"; "PHI never leaves your network." Runs "as a container within the client's secure environment" (RADV release).
- **[V]** Uses proprietary healthcare-specific LLMs/NLP from John Snow Labs, not third-party APIs.
- **[V]** HIPAA: "we sign a BAA"; "HIPAA-aligned by deployment model." SOC 2: **not claimed** — policies "map to the requirements of HITRUST CSF, NIST 800-53, SOC 2, and ISO 27001" (trust page). This is a mapping statement, not a certification.
- **[I]** Lessons: (a) log `model_version` and `prompt_version` on every output; (b) append-only audit log; (c) threshold-driven routing to humans; (d) design so the LLM provider is swappable for a self-hosted model because some payers will not allow PHI to leave their VPC.

### 2.6 Relevant features for the assignment
Sentence-level evidence, confidence score + threshold routing, append-only audit record with model version, MEAT-style support check, "supported / delete / exception" tri-state. **Not relevant:** RADV sampling methodology, mock audits, payment-year discipline, OCR.

---

## 3. Persistent Systems — Agentic AI for Risk Adjustment

**Sources read**
- Risk adjustment page: https://www.persistent.com/industries/healthcare/agentic-ai-for-healthcare/risk-adjustment-agentic-ai/
- Agentic AI for Healthcare hub: https://www.persistent.com/industries/healthcare/agentic-ai-for-healthcare/

### 3.1 What does the solution do?
- **[V]** "Risk Adjustment solutions, powered by our ProcessIntel Agentic AI accelerator," using Persistent IP "ProcessIntel (agentic process automation) and DocIntel (document intelligence)."
- **[V]** "We deploy collaborating AI agents across the entire retrospective lifecycle: automatically retrieving medical records, extracting diagnoses from unstructured charts, mapping ICD-10 codes to HCCs, validating documentation and compliance and assembling audit-ready evidence, while routing only the most complex exceptions to human coders."
- **[V]** "Every AI recommendation is traceable to clinical evidence, supporting CMS RADV audits."
- **[V]** Outcome claims: "40–50% reduction in operating costs", "improve RAF accuracy" (no number).

### 3.2 Workflow stages (as published)
Chart retrieval → diagnosis extraction → ICD-10→HCC mapping → documentation/compliance validation → evidence packaging → human review of exceptions. **[V]** ("multiagent orchestration across chart retrieval, coding, compliance checks, evidence packaging and human review").

### 3.3 Agent roles
- **[N/S]** No named agents, framework, LLM, or cloud on these pages.
- **[I]** A plausible role decomposition consistent with the published stages:

| Stage | Plausible agent/component | Tool it would call |
|---|---|---|
| Retrieval | Record retrieval agent | EHR/HIE/document store API |
| Extraction | Diagnosis extraction agent | LLM + document parser (DocIntel) |
| Mapping | Coding agent | ICD-10-CM lookup, ICD→HCC crosswalk |
| Validation | Compliance agent | MEAT checker, rules engine, provider-type/encounter-type check |
| Packaging | Evidence agent | Citation assembler, PDF/report generator |
| Orchestration | Supervisor | Routes by confidence/exception to human queue |

### 3.4 How tool calling fits
- **[I]** Deterministic steps (code lookup, HCC crosswalk, date/provider validation) should be **tools**, not LLM reasoning. The LLM proposes; the tool verifies. This is exactly the assignment's "mock ICD-10 lookup."

### 3.5 Agent orchestration vs simple RAG
| Aspect | Simple RAG (our Task 1) | Agentic orchestration (Persistent-style) |
|---|---|---|
| Control flow | Fixed: retrieve → generate → validate | Dynamic: agents decide next step, loop, hand off |
| Steps | 1–2 LLM calls | Many LLM calls across agents |
| Tools | 1 tool (ICD lookup) | Many tools per agent |
| State | Stateless per query | Shared state across stages, case-level |
| Failure surface | Small, testable | Larger: loops, error propagation between agents |
| Cost/latency | Low, predictable | Higher, variable |
| When justified | Q&A over a small corpus | End-to-end chart lifecycle at enterprise scale |

### 3.6 Ideas to adapt
- **[I]** Keep a *workflow* (code-controlled steps) with one bounded tool loop. Name the stages in code (`retrieve`, `generate`, `verify_codes`, `validate`, `route`) so they read like Persistent's stages without the overhead of multiple autonomous agents.
- **[I]** "Route only exceptions to humans" → our `needs_review` path.

---

## 4. RAAPID (context: the hiring company)

**Sources read**
- Microsoft blog (2026-07-22): https://blogs.microsoft.com/bayarea/2026/07/22/from-black-box-to-glass-box-how-raapid-is-bringing-explainable-ai-to-healthcare-risk-adjustment/
- Business Wire release (2025-09-03): https://www.businesswire.com/news/home/20250903249544/en/RAAPID-Launches-the-First-Autonomous-Novel-Clinical-AI-Platform-to-Power-Risk-Adjustment-and-Value-Based-Care

**[V]** "Neuro-symbolic AI" combining neural AI with symbolic reasoning; describes itself as a "glass box"; "Each diagnosis surfaced by the platform links directly to supporting clinical documentation, down to the specific encounter and evidence used"; CEO: "Hallucination is not allowed in healthcare. Period."; "MEAT-based evidence for every code"; HITRUST-certified; deployable in clients' Azure environments so "PHI never leaves the organization's control"; claims 92%+ out-of-the-box accuracy rising to 98%+ "with final coder validation."

**[I]** Why this matters for the take-home: RAAPID's public message is *explainability + no hallucination + coder validation*. The take-home's emphasis on grounding, refusal, citations and human-in-the-loop mirrors that. Framing the submission as "LLM proposes, deterministic tools and rules verify, coder decides" aligns with the neuro-symbolic positioning (neural extraction + symbolic validation).

---

## 5. Comparative table

| Capability | Charta Health | Martlet AI | Persistent Systems |
|---|---|---|---|
| Clinical document analysis | [V] AI chart review of every encounter after note close | [V] Ingests FHIR R4, HL7, CCD, claims, scanned PDFs (OCR) | [V] "extracting diagnoses from unstructured charts"; DocIntel |
| HCC coding | [V] HCC evidence detection ("Smart Scan"); payer Smart Coding Platform | [V] Core product; v24/v28 dual mapping | [V] "mapping ICD-10 codes to HCCs" |
| Evidence extraction | [V] "direct citations"; "strongest evidence first" | [V] Sentence-level MEAT evidence; evidence packet per HCC | [V] "assembling audit-ready evidence" |
| Source traceability | [V] Citations for reviewers; granularity [N/S] | [V] Evidence sentence + source page + DOS + provider + signature | [V] "Every AI recommendation is traceable to clinical evidence"; granularity [N/S] |
| ICD-10 mapping | [I] Implied by coding products; method [N/S] | [V] ICD→HCC v24/v28; method [N/S] | [V] Stated; method [N/S] |
| AI automation | [V] Autonomous coding; autocorrect in EHR | [V] "95% of cases closed automatically" (vendor claim) | [V] "up to 80% process automation" (hub, vendor claim) |
| Agentic workflows | [N/S] Not described as agentic | [N/S] Workflow described; not called agentic on pages read | [V] "collaborating AI agents"; "multiagent orchestration" |
| Human review | [V] Queue for "human-in-the-loop intervention" | [V] 4-level review: auto → coder → QA → compliance sign-off | [V] "routing only the most complex exceptions to human coders" |
| Security and compliance | [N/S] on pages read | [V] BAA; "HIPAA-aligned"; maps to HITRUST/NIST/SOC 2/ISO (no certification claimed); Pacific AI certified | [V] "Responsible AI by Design"; specific regulations [N/S] |
| Auditability | [V] Reporting dashboards; audit management product (not read) | [V] Immutable decision log with model version; 10-year trail | [V] Supports "CMS RADV audits" |
| Production deployment | [V] EHR integration; athenahealth Marketplace (news); custom builds with dedicated engineer | [V] On-prem, private cloud, air-gapped; container in client environment | [N/S] Cloud/LLM not named; built on Persistent IP |

---

## 6. Analysis

**Most relevant to Task 1 (build):** **Martlet AI.** Its published evidence model (sentence-level evidence + source page + confidence score + threshold routing + tri-state outcome + model-version logging) is the closest public description of what our JSON output should contain. Charta's "strongest evidence first" adds the idea of ranking citations.

**Most relevant to Task 2 (production reasoning):** **Martlet AI** for deployment/security/audit (private deployment, BAA, immutable audit trail, human review levels) and **Persistent** for the architecture question (agentic vs workflow, and where human checkpoints sit in a multi-stage pipeline).

**Features that should inspire our architecture**
1. Per-claim citations with quoted source text (all three; Martlet most specific).
2. Confidence score + missing-information list + threshold-driven `needs_review` (Martlet).
3. Deterministic verification of codes by a tool, separate from LLM generation (Persistent stages; RAAPID neuro-symbolic framing).
4. Audit record per request: prompt version, model id, retrieved chunk ids, tool calls, validation outcome (Martlet).
5. Tri-state outcome: supported / unsupported-flag / exception (Martlet, Charta routing).

**Unnecessary overengineering for a take-home**
- Multi-agent orchestration with a supervisor (Persistent-style). One bounded tool loop is enough and is easier to evaluate.
- OCR, FHIR/HL7 ingestion, EHR write-back (Charta/Martlet).
- RADV sampling, payment-year logic, v24/v28 dual mapping (Martlet).
- Hosted vector DB, Kubernetes, dashboards.
- Fine-tuned or self-hosted clinical LLMs. Mention as a production path only.
