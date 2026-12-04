# HydroCommand — Responsible AI & Safe Operational Design

## 1. Core Safety Guardrails (Decision-Support Only)

Municipal water networks are critical public infrastructure. HydroCommand enforces strict operational boundaries across both backend business logic and operator UI:

1. **No Autonomous Actuation:** HydroCommand NEVER opens/closes valves, adjusts pump pressure setpoints, or shuts off water supply.
2. **No Autonomous Crew Dispatch:** Crew recommendations are advisory only. Every case dispatch requires an authenticated Control Room Coordinator or Admin with explicit human approval (`human_approved=true`), logged to `audit_events`.
3. **No Automated Billing Modifications or Theft Accusations:** Commercial/apparent-loss anomalies (such as Scenario A on `DMA-JTR-002`) are never labelled as "customer theft" or used to alter bills. They are explicitly framed as *"Possible billing batch / metering artifact — route to billing verification, not acoustic excavation crew."*
4. **Honest Uncertainty & Conflict Surfacing:** When sensor telemetry is stale, offline, or contradicts citizen reports, HydroCommand caps confidence, surfaces alternative explanations, and marks `review_required=true`.

## 2. Human-in-the-Loop Case Governance

- **Role Separation:**
  - *NRW Analysts* inspect data, review model explanations, and perform audited DMA location corrections, but are blocked (`HTTP 403`) from dispatching crews or toggling system controls.
  - *Field Crews* can only view and update cases assigned to their own `crew_id` (`HTTP 403` on other crews' cases), preventing accidental cross-crew state corruption.
  - *Coordinators* approve cases, assign only available crews with remaining shift capacity, and perform final closure after field findings are verified.
- **Immutable Audit Trail:** Every case creation, review, crew assignment, status transition, field finding, report location correction, resilience toggle, and scenario replay writes an immutable row to `audit_events`.

## 3. Data Privacy, Security & Sanitization

- **Password & Token Security:** Passwords use salted PBKDF2-SHA256 hashing; tokens are signed HS256 JWTs with role claims and expiry.
- **Log & Rejection Redaction:** `backend/app/core/observability.py` redacts phone numbers, bearer tokens, passwords, and secrets from structured logs and error outputs.
- **Sanitized CSV Rejection Reports:** Malformed upload rows are rejected against official JSON schemas without echoing stack traces or internal server details.

## 4. Accessibility & Bilingual Operations

- Designed for non-technical utility operators: light high-contrast municipal layout, plain operational language (*"Pressure data is delayed"* instead of raw ML jargon), semantic icons + text labels (never color alone), mobile-ready field crew screens, and an English/Bangla (`বাংলা`) toggle paired with grounded Bangla operational alerts.
