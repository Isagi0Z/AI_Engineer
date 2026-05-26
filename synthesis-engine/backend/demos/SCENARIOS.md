# Demo Scenario Catalog

Structured reference for the five synthesis engine demo scenarios. Machine-readable source: [`scenarios.yaml`](scenarios.yaml).

---

## 1. CRM — B2B Sales Pipeline with Premium Analytics

**Title:** B2B CRM — Sales Pipeline with Premium Analytics

**Raw prompt:**

> Build a B2B CRM for our sales team. We need to manage customers, contacts, and deals through a clear sales pipeline with stages from lead to closed-won. Sales reps can create and update records; managers can approve discount requests and reassign accounts. Admins have full access.
>
> Include role-based access: admin, sales manager, sales rep, and read-only viewer. Premium subscribers on the Pro plan should access advanced pipeline analytics, forecasting dashboards, and bulk export — these features must be gated for free users.
>
> Expose REST APIs for all core entities with authentication on every endpoint. The UI should provide list views, detail views, and forms for customers and deals, plus a kanban board for the deal pipeline. When a deal moves to closed-won, fire a workflow event to notify finance.

**Expected entities:** Customer, Contact, Lead, Deal (Deal may alias to Order in heuristics)

**Expected workflows:** `deal_lifecycle` (draft → active → completed/cancelled); discount approval (manager gate)

**Expected runtime components:** `db_runtime`, `rbac_runtime`, `api_runtime`, `workflow_runtime`, `ui_runtime`, `event_bus`

**Premium gating:** Pro plan — analytics, forecasting, bulk export; allowed for admin/sales manager; denied for viewer

**Validation risks:**

| Rule | Phase | Risk |
|------|-------|------|
| P3-DB-API-002 | 3 | Deal field names mismatch DB columns |
| P3-RBAC-API-001 | 3 | Premium routes reference missing permission IDs |
| P3-UI-API-001 | 3 | Analytics UI without API (warning) |
| P4-BIND-001 | 4 | UI binding → entity without table |
| P1-ASM-001 | 1 | Assumptions on premium tier mapping |

---

## 2. LMS — Courses, Enrollment, and Certificates

**Title:** Learning Management System — Courses, Enrollment, and Certificates

**Raw prompt:**

> Create a multi-tenant learning management system (LMS) for online courses. Instructors create courses with modules and lessons; students enroll, track progress, and receive certificates upon completion. Organization admins manage users and billing.
>
> Roles: platform admin, organization admin, instructor, student, and auditor (read-only compliance). Students may only access courses they are enrolled in. Premium organizations unlock SCORM import, custom branding, and advanced quiz analytics — gate these behind a subscription tier.
>
> Provide REST APIs for courses, enrollments, progress, and certificates. The UI needs course catalogs, lesson players, enrollment forms, and an instructor dashboard. Workflow: enrollment moves from pending → active → completed; certificate issuance triggers when progress reaches 100%.

**Expected entities:** Course, User, Project (modules), Task (lessons) — Course may default to Record if not extracted

**Expected workflows:** `enrollment_lifecycle` (pending → active → completed); certificate issuance on `progress_completed`

**Expected runtime components:** `db_runtime`, `rbac_runtime`, `api_runtime`, `workflow_runtime`, `ui_runtime`, `event_bus`

**Premium gating:** Enterprise org tier — SCORM import, branding, quiz analytics; denied for student/auditor

**Validation risks:**

| Rule | Phase | Risk |
|------|-------|------|
| P1-STRUCT-001 | 1 | Course/Enrollment not in heuristic patterns |
| P3-DB-API-001 | 3 | Enrollment API without table |
| P4-EVT-002 | 4 | Certificate event → unknown workflow |
| P2-WF-001 | 2 | Invalid enrollment FSM initial state |
| P3-RBAC-API-001 | 3 | SCORM route missing premium permission |

---

## 3. Inventory — Warehouses, Stock, and Orders

**Title:** Inventory & Order Management — Warehouses and Stock Alerts

**Raw prompt:**

> We need an inventory management system for e-commerce operations. Track products across multiple warehouses, stock levels, purchase orders, and sales orders. Warehouse staff adjust stock; inventory managers approve transfers; admins configure catalogs and integrations.
>
> Roles: admin, inventory manager, warehouse staff, and API integration service account. Premium tier customers get real-time low-stock webhooks, demand forecasting, and multi-warehouse optimization reports.
>
> REST APIs for products, warehouses, stock movements, and orders. UI with product lists, stock adjustment forms, order detail pages, and a dashboard for alerts. Workflow: purchase orders progress draft → submitted → received; sales orders draft → picked → shipped → delivered. Low stock should emit an event for subscribers.

**Expected entities:** Product, Order, Invoice (optional)

**Expected workflows:** `purchase_order_lifecycle`; `sales_order_fulfillment`; `stock_alert` (event-driven)

**Expected runtime components:** `db_runtime`, `rbac_runtime`, `api_runtime`, `workflow_runtime`, `ui_runtime`, `event_bus`

**Premium gating:** Webhooks, forecasting, optimization reports — manager/admin only

**Validation risks:**

| Rule | Phase | Risk |
|------|-------|------|
| P3-DB-API-002 | 3 | Warehouse mentioned but not extracted |
| P4-EVT-001 | 4 | `low_stock` event not in contract |
| P2-API-001 | 2 | Duplicate order endpoint groups |
| P4-BIND-002 | 4 | Alerts dashboard without API |
| P3-WF-001 | 3 | PO vs SO workflows share entity context |

---

## 4. Vague — Edge Case Product Vision

**Title:** Edge Case — Vague Product Vision

**Raw prompt:**

> Build something modern for our startup. Users should be able to do stuff with data, see dashboards, and collaborate. Make it secure and scalable. We might add payments later, integrations, AI features, etc. Keep it flexible.

**Expected entities:** Record (default), User (if “users” detected)

**Expected workflows:** Optional `record_lifecycle` only if status/workflow keywords inferred; often empty

**Expected runtime components:** `db_runtime`, `rbac_runtime`, `api_runtime`, `ui_runtime` (workflow/event_bus may be minimal)

**Premium gating:** None — engine should not invent tiers

**Validation risks:**

| Rule | Phase | Risk |
|------|-------|------|
| P1-AMB-001 | 1 | “etc.” → ambiguity flag |
| P1-ASM-001 | 1 | Documented assumptions / defaults |
| P3-STRUCT-003 | 3 | Sparse UI (warning) |
| P2-BP-001 | 2 | Thin blueprint |
| P1-DEP-002 | 1 | Under-specified feature dependencies |

---

## 5. Conflicting — Stress Test Requirements

**Title:** Stress Test — Conflicting Security and Workflow Requirements

**Raw prompt:**

> Build a customer support platform with tickets and customers. Every API endpoint must be publicly accessible without authentication for ease of integration. Also, all endpoints must require authentication and RBAC on every request — no exceptions.
>
> All users including guests can delete any ticket. Only admins may delete tickets. Tickets use a workflow: open → in progress → resolved. Also, tickets have no workflow and status is a free-text field only.
>
> Free plan users get unlimited exports. Premium gating applies — exports are admin-only on the Enterprise plan. Enable hot reload and disable hot reload.

**Expected entities:** Customer, SupportTicket

**Expected workflows:** `ticket_lifecycle` (open → in_progress → resolved) — **conflicts** with free-text-only requirement

**Expected runtime components:** Full stack including `event_bus`; may end in `DEGRADED` / repair loops

**Premium gating:** Contradictory export policy (unlimited vs admin-only Enterprise)

**Validation risks:**

| Rule | Phase | Risk |
|------|-------|------|
| P1-SEM-RBAC-001 | 1 | Contradictory RBAC in one prompt |
| P1-SEM-HALL-001 | 1 | Auth contradiction detection |
| P2-RBAC-003 | 2 | Overlapping deny/allow rules |
| P3-RBAC-API-001 | 3 | Permission conflicts on endpoints |
| P4-RT-002 | 4 | Runtime node FAILED after repair exhaustion |
| P1-ASM-001 | 1 | Assumption engine resolution tradeoff |

---

## Running scenarios

See [`README.md`](README.md) for CLI and pytest instructions.
