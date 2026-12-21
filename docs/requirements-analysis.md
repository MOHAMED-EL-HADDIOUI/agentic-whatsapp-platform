# Requirements analysis

## Phase 1 baseline

The initial directory held [AGENTS.md](../AGENTS.md), the French [assessment](../TEST%20TECHINIQUE.md) and [four fictional PDFs](data-mapping.md). Git reported no repository in this directory or its parents. There was no application, build manifest, test suite, README, infrastructure or CI configuration to extend. Preserve all six inputs in place.

The assessment permits any stack. The following acceptance criteria translate the brief into observable outcomes. They are targets for implementation. Phase 1 covers inspection and design only.

## Mandatory assessment requirements

### Exercise 1 — PIOLET

| ID | Required behavior | Acceptance evidence |
| --- | --- | --- |
| O1 | Support French voice and text from initial request to final confirmation in one WhatsApp conversation. | Demonstrate a real WhatsApp exchange on a configurable business number. Switch modalities without losing state. |
| O2 | Understand requests, clarify ambiguous products or units, look up the catalogue, compute quantities and check stock. | Ask which size for an unspecified waterproof panel. Quote three STD panels for 7 m². Decline unavailable quantities. |
| O3 | Return a quote, support changes, invalidate the previous quote and allow cancellation. | Request five large waterproof panels in the same thread. Quote 2 explicitly replaces quote 1 and shows HYD, quantity, unit price, total and how to confirm, change or cancel. |
| O4 | Reserve only after explicit confirmation of the current quote. Confirm the order in WhatsApp. | A stale confirmation has no effect. Accept “Je valide le devis 2” by voice or text. Reply “Votre commande est confirmée !” once the reservation commits. |

#### Catalogue and reference calculations

| Reference | Product | Coverage per panel | Unit price | Initial stock |
| --- | --- | ---: | ---: | ---: |
| STD | Standard | 3 m² | €9.20 | 40 |
| HYD | Hydrofuge grand format | 3 m² | €14.80 | 12 |
| MINI | Hydrofuge compacte | 1.5 m² | €8.90 | 20 |

With fresh stock, quote 1 totals **€27.60** for three STD panels. Quote 2 totals **€74.00** for five HYD panels. After confirmation, HYD has seven available and STD still has 40. These are derived expectations. The example requires a reservation, with no payment processing specified.

### Exercise 2 — Doctor's WhatsApp

| ID | Required behavior | Acceptance evidence |
| --- | --- | --- |
| M1 | Receive a PDF lab result and identify its sender on the doctor's professional number. | Exercise both supplied fictional cases under separate registered identities. |
| M2 | Retrieve only the corresponding, previously prepared and doctor-authorized prescription. | Verify the exact outgoing PDF against the enrolled version for that patient. Missing, revoked, conflicting or mismatched records yield no PDF. |
| M3 | Automatically send the prescription in the same conversation. Avoid duplicate sends and wrong recipients. | Observe one send to the original sender. Replay the event and resubmit the file. Cross-patient tests must send nothing. |
| M4 | Let the doctor change the WhatsApp number and prescription PDFs without editing source. | Change the configured number, replace a document and authorize the new version through protected configuration. Verify old bindings cannot send. |

The brief explicitly requests a live demo for exercise 1. Exercise 2 requires working WhatsApp automation. It specifies no separate live demonstration format. Use fictional data for all evidence.

### Delivery and infrastructure

| ID | Required output | Completion criterion |
| --- | --- | --- |
| D1 | GitHub repository link and README | Locate each deliverable. Separate executed commands and observed results from proposed steps. Include setup, configuration and demo instructions. |
| D2 | Google Cloud sketch in `infra/main.tf` | Write representative HCL with project, region and image variables. Define at least an application service and runtime identity with an explicit binding. Comments can explain supporting resources, roles and dependencies. |
| D3 | CI/CD design based on the actual repository | Select GitHub Actions per this phase. Provide `.github/workflows/ci.yml` or equivalent README YAML with events, jobs and dependencies. The alternative GitLab option would require README triggers, stages, commands and stop conditions. Only one option is required. |

The assessment calls for an infrastructure sketch and pipeline description. A cloud deployment is outside the requested evidence.

## Additional design constraints from Phase 1

- Use modular Python/FastAPI, shared WhatsApp Cloud API adapters, PostgreSQL with SQLAlchemy, Docker, Google Cloud Terraform and GitHub Actions.
- Abstract the language model and speech recognition for orders. Keep calculations, quote state, confirmation checks and atomic stock updates deterministic. Deduplicate messages and business actions independently.
- Require registered WhatsApp identities and exactly one authorized prescription. Exclude all medical routing and selection from AI. Protect stored PDFs and record minimal audit events.
- Produce the [architecture](architecture.md), this analysis, the [mapping audit](data-mapping.md) and the [implementation plan](implementation-plan.md). Leave implementation, live API traffic, publishing and infrastructure changes for later work.

## Recommended engineering improvements

Use PostgreSQL integration tests for races, a durable inbox and outbox, simulated providers, restricted fixture enrollment and redacted demonstration transcripts. Include failure cases in review evidence. The assessment sets no coverage percentage, model vendor, quote lifetime or deployment region.

## Optional production features and open decisions

A management UI, high-availability workers, catalog synchronization and multilingual support can wait. Before any real patient use, resolve identity proofing and re-verification, consent, policy eligibility, document provenance, retention and incident handling. Define who can approve a repeat delivery and how to handle multiple care episodes. Until then, ambiguous cases require review. The [implementation sequence](implementation-plan.md) targets fictional data only.
