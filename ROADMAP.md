# AI Shopping & Deal-Finder Agent — Living Development Roadmap

**Roadmap version:** 1.1  
**Last reviewed:** 19 December 2026  
**Product focus:** Evidence-backed B2C shopping research first; retailer AI SaaS second.  
**Delivery status:** The user confirmed that the Render API and Vercel Angular frontend are deployed. KAN-2 deployment work is marked Done. KAN-3 live research validation remains In Progress after a real laptop-search test returned placeholder retailer rows with no direct product URLs or successful source-page verification. Corrective PR #5 (fail-closed research evidence) and production-deployment hardening PR #6 (main-only production releases) are open and have not been merged at the last repository status check. Do not treat either PR as released until merged, deployed and re-tested.  
**Primary market:** India  
**Frontend:** Angular 22  
**Backend:** FastAPI  
**Research engine:** Existing LangGraph / DeepAgents shopping agent

## 1. How to use this roadmap

This is the project's **authoritative delivery tracker**. Use it to decide what to implement next, understand what is already present, and record progress across development sessions.

- **ROADMAP.md:** current phase status, priorities, milestones, acceptance criteria, blockers and delivery decisions.
- **plan.md:** detailed product requirements, target user experience, data-model requirements, architecture principles, security requirements and long-term scope.
- **Repository code and tests:** the final authority for what is actually implemented. A plan item is not complete just because it appears in code; its acceptance checks must pass.

At the start of each development task, inspect this roadmap and the relevant code. Work on the highest-priority unfinished item without skipping dependencies. After implementation, update this file with the new status, test evidence, remaining work and next priority. Do not mark work complete based only on a successful-looking UI or an LLM response.

## 2. Product direction

Build an **India-first AI Shopping & Retail Intelligence Platform** around one primary promise:

> Help consumers make confident buying decisions by researching the right product, verifying the real buying cost and evaluating trustworthy places to purchase it.

This is not another marketplace and not simply a chatbot that produces comparison tables. The core product is an evidence-backed shopping research assistant that removes fragmented, repetitive manual research from the buying process.

### Primary product: B2C AI Shopping Research Assistant

Consumers should be able to describe a need in natural language, for example, "Find a reliable laptop under ₹60,000 with 16GB RAM and 512GB SSD." The platform should:

1. Understand budget, country, intended use, required specifications and location constraints.
2. Discover concrete product listings across relevant retailers.
3. match exact models and variants instead of treating similar product titles as equivalent.
4. Inspect accessible product pages and verify important fields against direct evidence.
5. Compare listed price, shipping, mandatory fees, unconditional discounts and conditional offers separately.
6. Assess seller credibility, manufacturer warranty, return policy, delivery and availability evidence.
7. Calculate standard payable price and value metrics only when their required inputs are verified.
8. Explain the best options and trade-offs, with source links and check timestamps.
9. Discover local retailers when requested, while distinguishing a store listing from confirmed local stock or a store quotation.

The first market is India, initially prioritising consumer electronics and credible Indian retailers. Keep the architecture flexible for other product categories and countries after the India workflow is reliable.

### Secondary product: B2B AI tools for retailers

After the consumer research engine is reliable, reuse the product knowledge and shopping intelligence to offer retailers:

- Business and retailer onboarding.
- Product catalogue management.
- An AI assistant that answers questions using that retailer's actual catalogue and policies.
- Product discovery and recommendations for retailer customers.
- Enquiry and lead management.
- Analytics and affordable subscription plans.

The retailer assistant must not invent stock or prices; it must use the retailer's current catalogue and clearly surface missing information.

### Customer problems to solve

- Product discovery is fragmented across retailer websites and brand stores.
- Similar product names hide important model and variant differences.
- Advertised prices and conditional offers make the true buying cost unclear.
- Seller reliability, warranty, returns and availability are difficult to compare.
- Manual research takes time and often produces incomplete or incomparable results.
- Online discovery is disconnected from local showroom enquiries.
- Smaller retailers need accessible tools to explain products and manage customer enquiries.

### Business model and product boundaries

- **B2C:** Free consumer shopping research at launch. Affiliate revenue may be added where retailer programmes permit it, with clear disclosures and no impact on organic ranking.
- **B2B:** Affordable, transparent fixed subscriptions and optional onboarding/integration services for retailers.
- Shoppers contact retailers and complete purchases directly. The platform does not hold funds, use escrow, or process shopper-to-retailer payments.
- Do not build a general marketplace or charge high transaction commissions as the core model.
- Sponsored placements, if introduced, must be labelled clearly and separated from evidence-based organic recommendations.

### Delivery sequence

1. Prove the B2C research engine: successful live discovery, exact product matching, direct product-page inspection, field-level evidence, deterministic price calculations and trustworthy recommendations.
2. Make the consumer experience useful and repeatable: result explanations, source visibility, comparison and graceful partial-result handling.
3. Add consumer retention features such as accounts, saved searches and price tracking only after result quality is dependable.
4. Build the retailer catalogue and AI assistant using the same evidence and product-identity foundations.
5. Add retailer enquiries, analytics and subscriptions.

Do not expand the B2B feature set or consumer account/price-tracking scope while core product discovery and evidence verification remain unreliable.

### Architecture foundation

1. **Angular 22 frontend** for search, progress, comparison, product details and later saved searches and price watches.
2. **FastAPI backend** for request validation, API contracts, search lifecycle, persistence and orchestration.
3. **LangGraph shopping engine** for query understanding, live source discovery, page inspection, extraction, exact-variant matching, offer validation and recommendations.
4. **Shared product and evidence layer** that can later serve both consumer comparisons and retailer catalogue/assistant workflows.

Keep the existing Python agent, Fleet export, skills and CLI. The production web application should use the independent FastAPI backend; the Fleet deployment/export remains useful for experimentation and workflow reference. Do not replace the agent or restructure the repository without a concrete technical reason.

### Product rules that must not regress

- Evidence first: never invent prices, stock, sellers, ratings, reviews, delivery, offers, showroom details or URLs.
- Never turn a retailer name, product category or the user's search prompt into a product identity. If search returns no concrete listings, return zero product rows and explain the failure.
- Match exact model, generation, storage, RAM, colour, condition and other material attributes. Keep non-identical variants separate.
- Show listed price, shipping, mandatory fees and verified unconditional discounts separately.
- Keep bank/card, coupon, cashback, exchange, wallet and EMI benefits conditional unless eligibility and terms are verified.
- Calculate the standard payable price only when the required components are known. Use Decimal/deterministic Python calculations, not LLM arithmetic.
- Attach source URLs and check timestamps to important facts. Mark missing or conflicting evidence explicitly.
- A search listing or store directory entry is not proof of local stock or a confirmed quotation.
- If search or page-reading tools fail, return a partial result with a clear warning. Never fill gaps from memory.
- Do not display demo data as live research.
- Do not place orders, handle retailer payments, bypass logins/CAPTCHAs/paywalls, or evade anti-bot controls.

## 3. Current repository baseline

The following reflects the repository after the first M1 structured-deal work and the Vercel/Render deployment split on 4 December 2026. Code was reviewed through GitHub. Backend tests, Angular build, Docker image build, Vercel local development and live retailer research have not yet been executed in a project runtime.

| Area | Current implementation | Remaining gap |
|---|---|---|
| Python agent | Root agent.py builds the Deep Agent from Fleet components, provider configuration and custom tools. CLI remains present. | Re-run CLI/provider checks and verify actual tool execution in the current environment. |
| Fleet and skills | fleet/ export, shopping-deal-finder skill files and custom_skills/ are present. | Keep these as maintained workflow references; verify each configured MCP tool can be called, not merely loaded. |
| Provider setup | model_provider.py supports NVIDIA and Groq configuration. | Recheck provider compatibility, output limits and errors through repeatable tests. |
| FastAPI application | backend/app/main.py, health and shopping routes, Pydantic request/response models and in-memory search registry exist. GitHub Actions passed the full `backend/tests` suite, including mocked agent lifecycle, structured deal extraction, API propagation and combined SPA/API route tests, on commit `ad22148d5c426b876bf15f637606f0ab2b82d8ae`. | Verify CLI/provider setup and a real live search with connected Fleet tools. |
| LangGraph integration | FastAPI lazily initializes the graph and agent_service.py invokes it, builds a dated research prompt and checks output/tool activity. Focused unit tests now cover prompt date, output extraction and evidence/tool activity checks. | Execute the tests; confirm Tavily and URL-reading calls return useful evidence. Earlier manual runs exposed truncated and weakly supported reports. |
| Research validation | The service warns about missing comparison tables, source URLs, Sources section, current research date and observed tools. A conservative parser converts supported retailer comparison rows into typed, unverified candidates. | These checks are heuristic; direct page-reader evidence is not yet mapped field-by-field to candidate deals, so verification and derived metrics remain withheld. |
| Angular application | Angular 22 app shell, search form, validation, error state, raw agent-answer display and a candidate-only retailer table are present under ai-shopping-agen/. The table clearly labels report-derived values as unverified and withholds payable-price calculations. The Angular production build passed in GitHub Actions on commit `ad22148d5c426b876bf15f637606f0ab2b82d8ae`. | Verify the built frontend against the running single-container app; verified deal comparison, field-level source indicators, sorting and real progress events remain future work. |
| Angular API connection | ShoppingApi uses the same-origin /api/v1/shopping path, and angular.json loads the existing proxy.conf.json for the development server. | Verify the proxy and frontend-to-backend request with both processes running together. |
| Search lifecycle | POST, status lookup and deals lookup routes exist. The comparison table is parsed into typed candidate deals retained by the process-local registry and returned from both search and deals responses. The POST waits for the agent response. | Candidate values remain unverified until direct page evidence is mapped to the exact fields. No durable background worker, live progress polling or persistence. |
| Repository hygiene and docs | Root .gitignore excludes environment files, Python caches and local build artifacts. Tracked root Python bytecode has been removed; README-backend.md now documents the LangGraph-backed API and its real limitations. | Confirm regenerated caches remain ignored and keep setup docs synchronized. |
| Deployment options | Root `vercel.json` defines only the Angular service rooted at `ai-shopping-agen`; the existing Vercel project serves the frontend. Render's Dockerfile and Compose configuration package only the FastAPI/LangChain backend. Angular reads the Render API origin from `AI_SHOPPING_API_URL`; Render CORS allows the production Vercel origin. | Deploy the Render Blueprint, set backend secrets, configure `AI_SHOPPING_API_URL` in Vercel, redeploy the frontend and verify a real shopping search. |
| Persistence, identity, tracking | Not implemented. | MongoDB repositories, authentication, saved products and price tracking remain later milestones. |

### Phase status

| Original plan phase | Status | Current assessment |
|---|---|---|
| 0 — Project baseline and safety | **Partially complete** | Tracked bytecode cleanup and ignore rules are addressed. CLI/provider/tool runtime verification remains outstanding. |
| 1 — Basic FastAPI backend | **Tests passing; live verification pending** | Health, shopping routes, schemas and registry exist. The full backend test suite passes in GitHub Actions; live provider and Fleet tool execution still need verification. |
| 2 — Angular 22 application shell | **Build passing; runtime integration pending** | The Angular 22 production build passes in GitHub Actions. Search UI, basic states and unverified candidate-row display exist; verified structured comparison is outstanding. |
| 3 — Angular/FastAPI connection | **Integrated; runtime verification pending** | Search submission and response rendering exist; same-origin API routing and the development proxy are configured. Async polling/progress is still future work. |
| 4 — Existing LangGraph integration | **Integrated; live verification required** | Agent is invoked by FastAPI. Tool execution and reliable completion still need repeatable evidence. |
| 5 — Reliable shopping research | **In progress** | Typed evidence/deal/offer models, source-gated deterministic calculations and conservative Markdown candidate extraction are implemented. Search-result snippets and agent-reported fields cannot support calculated metrics. Direct page-evidence mapping and exact-match guarantees remain outstanding. |
| 6 — Specialized graph and pricing engine | **Not started** | The current graph is invoked as one agent; focused typed nodes and deterministic business logic remain future work. |
| 7 — Persistence and user accounts | **Not started** | Search records are held in process memory. |
| 8 — Price tracking and notifications | **Not started** | No watchlists, history or notification workflow. |
| 9 — Production hardening and deployment | **Separate Vercel/Render configuration committed; deployment pending** | Vercel now builds only the Angular frontend, while Render builds only FastAPI. Render service creation, backend secrets, Vercel `AI_SHOPPING_API_URL`, public URL checks and a live search are still pending; durability, rate limits, auth and further hardening remain outstanding. |

## 4. Delivery priorities

Work in this order. Do not start account systems, price tracking or infrastructure complexity while the core shopping search still has unreliable evidence or broken integration.

### Milestone M0 — Stabilize the current vertical slice

**Priority:** P0 — next milestone  
**Goal:** make the existing Angular 22 → FastAPI → LangGraph flow predictable, testable and accurately documented without replacing its architecture.

Tasks:

- [x] Remove already tracked Python bytecode/cache files from Git. Keep the existing .gitignore rules.
- [x] Replace stale placeholder assertions in backend/tests/test_api.py with tests for the current graph-backed API. Mock the graph service in API tests so tests do not need provider credentials or live search.
- [x] Cover completed, partial and failed search responses; verify warning propagation, status lookup, deals lookup, invalid requests and unknown search IDs.
- [x] Add focused tests for agent_service.py prompt date, final-answer extraction, output validation and tool-call/result detection.
- [x] Change the Angular API client to use the relative /api/v1/shopping path. Configure the Angular development server to load proxy.conf.json; keep the backend host consistent.
- [x] Review UI status messaging: it reports the returned search status and does not simulate individual research stages. Do not add stage-complete UI until the backend emits real progress events.
- [x] Rewrite README-backend.md to describe the actual LangGraph-backed API, current synchronous behavior, in-memory registry limitation, setup commands and required environment variables without exposing secrets.
- [x] Run the full backend test suite in GitHub Actions; all `backend/tests` passed on commit `ad22148d5c426b876bf15f637606f0ab2b82d8ae`.
- [x] Run the Angular production build in GitHub Actions on the same commit.
- [ ] Verify the CLI/provider configuration and a real live search using the deployed app and connected Fleet tools.
- [ ] Run a real manual research check and inspect traces/logs to confirm that Tavily and the URL reader were actually called and returned usable content.

**Acceptance criteria:**

1. Backend tests pass without live provider credentials by mocking the graph boundary.
2. API tests assert the current LangGraph mode and real completed/partial/failed behavior, not placeholder responses.
3. Angular uses the configured same-origin API path; the development proxy is demonstrably active.
4. Angular production build succeeds.
5. A manual end-to-end search reaches LangGraph, produces observable tool calls/results and returns either a source-backed report or an honest partial result.
6. Tool failures, short/truncated answers, missing evidence and old timestamps cannot be presented as a fully verified comparison.
7. Documentation matches the implementation.

**Not included in M0:** MongoDB, login/accounts, Redis, a multi-agent rewrite, live SSE, price tracking or major visual redesign.

### Milestone M1 — Define a structured, evidence-backed deal contract

**Priority:** P1 — foundation started while M0 runtime verification remains outstanding

- [x] Add typed schemas for ProductIdentity, SourceEvidence, Offer, ShoppingDeal and ShoppingSearchResult, based on plan.md.
- [x] Represent verification and availability explicitly (verified, partially verified, not verified, unavailable; in stock, out of stock, unknown; store listed versus stock confirmed).
- [x] Add field-level evidence references and timezone-aware checked_at timestamps to the schema contract.
- [x] Implement deterministic Decimal-based standard-price calculation. Every component must have field-level evidence from a verified retailer/brand page or offer terms. Unknown shipping, fees, discounts or unsupported sources keep the standard payable price unknown; conditional offers are not subtracted.
- [x] Calculate Value Score only from verified retailer/brand-page rating and review-count evidence; search-result snippets alone are insufficient.
- [x] Execute schema, extractor, agent-service and API tests in the project CI environment; the complete `backend/tests` suite passed on commit `ad22148d5c426b876bf15f637606f0ab2b82d8ae` (Python 3.12).
- [x] Parse supported Markdown comparison-table rows into typed, explicitly unverified deal candidates; preserve row URLs as NOT_VERIFIED source evidence and never promote reported values to verified facts.
- [ ] Map successful page-reader outputs to the exact product URL and fields they support; only then elevate field-level verification status.
- [x] Treat unknown shipping/fees/discounts as unknown; never silently convert missing values to zero.
- [x] Keep conditional cashback, exchange, bank and EMI benefits outside the standard payable price unless the eligibility rules make them unconditional.
- [x] Calculate Value Score only when rating and review count are both present and comparable.
- [x] Return extracted structured deal candidates through both the search response and deals endpoint. Keep the readable answer as an explanation; values remain unverified until page evidence is linked.

**Acceptance criteria:** unit tests cover calculation edge cases, missing/conditional data, ambiguous price cells, separate marketplace sellers, malformed rows/URLs, exact-variant mismatches and evidence propagation; API responses validate against the typed result schema. The integration test confirms that a report-derived candidate remains explicitly unverified.

### Milestone M2 — Improve research coverage and graph reliability

**Priority:** P1 — after M1 foundation is agreed

- [ ] Verify the configured Tavily and URL-reading tools and document their actual tool names and response shapes.
- [ ] Search exact model/variant queries across relevant Indian retailers and official brand sources.
- [ ] Search offer terms independently and record eligibility, caps, validity and exclusions.
- [ ] Add exact-variant matching, seller separation and listing deduplication.
- [ ] Add local-store discovery only when the user provides a location; distinguish a directory listing from stock/quotation confirmation.
- [ ] Handle retailer failures independently and return partial results where evidence is still useful.
- [ ] Add bounded retries, tool timeouts, rate-limit handling and source freshness rules.
- [ ] Treat retrieved pages as untrusted data and preserve the SSRF safeguards required for URL reading.

**Acceptance criteria:** repeatable graph/tool tests demonstrate source evidence for each extracted field; one unavailable retailer does not invalidate useful results from other sources; no unverified value wins a recommendation.

### Milestone M3 — Build the comparison experience in Angular

**Priority:** P1 — after structured API contract

- [x] Add a candidate-only retailer table sourced from typed API deals, with an explicit unverified disclaimer and no calculated payable price.
- [ ] Replace the raw-text-only answer area with a verified typed retailer comparison experience once field-level page evidence is available.
- [ ] Show exact product variant, retailer/seller, listed price, shipping, fees, standard payable price and conditional benefits separately.
- [ ] Display verification badges/labels, source links and source check times.
- [ ] Show warnings and unavailable fields without hiding them.
- [ ] Add sorting/filtering only for fields backed by structured data.
- [ ] Add product detail and recommendation explanations with trade-offs.
- [ ] Add real search status/progress. Prefer polling initially; use SSE only when backend events are available.
- [ ] Keep loading, empty, partial, failure and mobile states accessible and responsive.

**Acceptance criteria:** UI tests cover verified and missing fields, conditional offers, partial results, source navigation, sorting and mobile layouts. The UI never manufactures prices or progress.

### Milestone M4 — Persistence and user-owned research

**Priority:** P2 — after the core search contract is stable

- [ ] Select and document MongoDB deployment/configuration and repository boundaries.
- [ ] Persist search requests, statuses, structured deals, source evidence and timestamps.
- [ ] Add authentication and authorization before exposing personal histories or saved data.
- [ ] Add search history, saved searches and saved products.
- [ ] Define retention, export and deletion behavior.
- [ ] Add readiness checks and safe database failure handling.

**Acceptance criteria:** data survives API restarts; authenticated users can only read or modify their own records; retention/deletion behavior is documented and tested.

### Milestone M5 — Price tracking and notifications

**Priority:** P2 — after persistence

- [ ] Add create/list/delete price-watch endpoints and UI.
- [ ] Track canonical product variant and source-specific price history.
- [ ] Schedule controlled recurring checks with provider limits and freshness rules.
- [ ] Notify on meaningful verified price changes; start with email if configured.
- [ ] Suppress alerts caused by variant mismatches, stale pages or unverified prices.

**Acceptance criteria:** a user can manage a watch; each history point includes source and check time; notifications require a validated comparable price change.

### Milestone M6 — Production hardening and deployment

**Priority:** P2 — before public production use

- [x] Configure a backend-only Dockerfile for FastAPI/LangChain/LangGraph/Fleet; Angular is not copied into or served by the Render image.
- [x] Configure Docker Compose for the API-only service, non-root runtime, container health check and one-worker default.
- [x] Exclude frontend dependencies/build output, local environments and credentials from the backend Docker build context.
- [x] Configure the root Vercel project to expose only the Angular service rooted at `ai-shopping-agen`.
- [x] Add Angular runtime configuration that reads `AI_SHOPPING_API_URL` during Vercel builds while retaining the local `/api` development proxy.
- [x] Configure production API CORS for `https://ai-shopping-agent-tan.vercel.app`.
- [x] Update deployment docs for the separate Vercel frontend and Render backend.
- [x] Run the post-split backend tests, Angular production build and backend-only Docker build in CI; all three jobs passed in run `47328425627` on commit `2cd807c290590af2d82ad321a8c6f4f8670f3360`.
- [ ] Deploy the Render API, configure secrets and set `AI_SHOPPING_API_URL` in Vercel; verify the frontend, API health, docs and one live LangGraph shopping search.
- [ ] Move long-running searches to a durable queue/worker; introduce Redis only when justified by the chosen job/cache architecture.
- [ ] Add rate limiting, request-size limits, auth hardening, SSRF protection and production CORS allowlists.
- [ ] Centralize secrets in environment/secret management; keep .env files out of Git.
- [ ] Add structured logs, correlation/search IDs, metrics, error monitoring and LangSmith tracing.
- [x] Add CI for backend tests, Angular production build and backend-only Docker image build.
- [x] Add a Render Blueprint for a Free backend-only Docker web service in Singapore, pinned to `main`, using `/api/health`, Render's `PORT=10000` and the production Vercel CORS origin.
- [ ] Create/deploy the Render backend, add model-provider and LangSmith/Fleet credentials, configure Vercel's `AI_SHOPPING_API_URL`, and verify `/api/health`, `/docs` and one real shopping search from the existing Vercel frontend.
- [ ] Check the real memory/timeout behavior of LangChain/Fleet research on Render's Free 0.1-CPU/512-MB instance; upgrade the instance if the agent is killed or cannot complete reliably.
- [ ] Add formatting, dependency vulnerability and security checks to CI.
- [ ] Configure HTTPS, deployment, backups, recovery and operational runbooks.
- [ ] Define cache TTLs and show source freshness so cached prices are never described as live.

**Acceptance criteria:** searches survive process restarts; critical failures are observable; CI gates changes; deployment and recovery are documented and exercised.

## 5. Engineering rules for every milestone

1. **Small, reviewable changes:** use a feature branch for each coherent milestone; do not push unfinished work directly to main.
2. **Inspect before editing:** read the relevant code, tests and this roadmap before changing a feature. Preserve unrelated local/repository work.
3. **Keep the current architecture:** retain the Python agent, Fleet reference export, CLI, provider layer and Angular 22 workspace unless a documented decision changes them.
4. **Tests before completion:** add or update tests with each behavior change. Run the narrow test first, then the relevant full suite/build.
5. **Evidence over appearance:** no fake retailer data, no assumed stock, no unsupported offer, no invented progress event and no false success state.
6. **Contract-first frontend work:** update Pydantic/API response types and Angular TypeScript types together when an API contract changes.
7. **Security by default:** never request or commit .env or API keys. Treat web content as untrusted. Restrict network/page-reading capabilities.
8. **Keep docs current:** update setup/API docs when commands, environment variables, endpoints or limitations change.
9. **No premature infrastructure:** avoid MongoDB, Redis, authentication and specialized agents until their milestone dependencies are met.
10. **Preserve the user's delivery preference:** provide only changed/new files when file downloads are needed; do not bundle a full project ZIP unless explicitly requested.

## 6. Definition of done

A roadmap task is Done only when all applicable conditions are true:

- Code is committed on the task branch and the change is reviewable.
- Automated tests were added/updated and relevant commands passed.
- The feature works across its real integration boundary, not only in isolation.
- Errors, partial evidence and missing values are handled honestly.
- Security and privacy implications are addressed.
- Documentation and this roadmap reflect the delivered behavior.
- Remaining limitations are stated; no test or verification is claimed unless it was actually performed.

## 7. Development log

| Date | Update |
|---|---|
| 2 Dec 2026 | Created and merged the living roadmap. |
| 2 Dec 2026 | Confirmed and merged Vercel multi-service deployment configuration: FastAPI service app on /api and Angular service ai-shopping-agen on all remaining paths; no internal binding is needed because the browser calls the public same-origin API route. The Vercel dashboard Framework Preset still needs to be set to Services and deployment tested. |
| 2 Dec 2026 | M0 code progress: removed nine tracked root Python bytecode files; replaced obsolete placeholder API tests with mocked graph lifecycle tests; added focused agent-service tests for prompt date, extraction, tool evidence and answer-quality validation; confirmed the Angular same-origin API/proxy changes from the Vercel PR; refreshed README-backend.md. Tests/build/CLI/live research have not been run in a project runtime, so M0 remains in progress. |
| 2 Dec 2026 | M1 foundation: added typed deal, offer, product identity and source evidence schemas; deterministic source-gated payable price and Value Score calculations; conservative Markdown candidate extraction; typed deals propagation through the API registry/responses; Angular candidate-only display; and tests for parser, service and API propagation. |
| 4 Dec 2026 | Split hosting configuration: Render now uses a backend-only Docker image and FastAPI root/health/docs endpoints; Vercel's root `vercel.json` retains only the Angular service. Added runtime generation for `AI_SHOPPING_API_URL`, configured the production Vercel CORS origin, and updated local Docker Compose, tests, README and deployment instructions. GitHub Actions run `47328425627` passed backend tests, Angular production build and backend-only Docker build on `main` commit `2cd807c290590af2d82ad321a8c6f4f8670f3360`. Actual Render creation, credentials, the Vercel Production environment variable and live search verification remain pending. |

## 8. Next action

Next, create the Render Blueprint from `main`, add provider and LangSmith/Fleet secrets in Render, copy the resulting Render service origin into the Vercel Production environment variable `AI_SHOPPING_API_URL`, redeploy the existing Vercel frontend and test `/api/health`, `/docs` and one live shopping search. Treat Render Free as a test deployment: it sleeps after 15 idle minutes, has 0.1 CPU/512 MB RAM and no persistent disk. After deployment validation, continue M1 by mapping successful URL-reader results to exact product URLs and supported fields. The candidate table is intentionally not a verified-deal comparison. Do not mark values verified based on report text alone.
