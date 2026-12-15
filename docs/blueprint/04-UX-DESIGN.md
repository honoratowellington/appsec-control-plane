# UX Design | 1.0
## Design direction
B2B professional, compact but legible, neutral surfaces, semantic colors only for state, single accent, responsive full-width shell with bounded reading areas; sidebar collapsible, breadcrumbs, consistent 8px spacing, focus visible, keyboard navigation, accessible forms, contrast WCAG 2.2 AA target. No decorative cards that imply unavailable capabilities. Graphs must have text equivalent, empty/loading/error/stale states. Native language switch, translation keys, dates/timezone and BRL locale. Code identifiers in English. Validate reference concepts from Linear/Vercel/Stripe/Aikido without copying branding; evaluate v0/Figma Make/Stitch under privacy and licensing review, no source or secret uploads without approval.
## Navigation by role
Admin: Overview, Systems, Inventory, Integrations, Policies, Users, Maturity, Billing, Help. Analyst: Findings, Scans, Policies (delegated), Approvals, Remediation, Metrics, Maturity, Evidence, Help. Dev: My findings, PR checks, Board, Help. Consultant: Assigned customers, reviews, hours, approvals when delegated. Owner: separate console with revenue, contracts, costs, utilization, service health; no technical customer data by default. Additional scoped auditor/billing views. Backend authorization mandatory; hiding menus is not security.
## Screen contracts
| Screen | Primary action | Must expose |
|---|---|---|
| Onboarding | Continue/save | external auth state, discovered scope, recommended branches, exact severities, baseline pending, authorization boundaries |
| Overview | Investigate metric | real data period, coverage, drilldown; no data as unavailable |
| Systems | Create/link system | ownership, repos, shared components, evidence scope |
| Findings | Review occurrence | original/effective severity, independent states, timeline, coverage, task, source |
| Policies | Save and review | monitor/enforce, module/branch, Critical/High independent, policy revision, actual provider enforcement |
| Scan Center | Inspect run | schedule 24h, PR, retest, applicability, revision and health |
| Approvals | Review request | evidence, reason, scope, expiry, independent approver |
| Remediation | Inspect ticket | technical status independent of external state; sync errors and retest |
| Metrics | Filter/drilldown | prevention, fixed, legacy, loss of coverage, reasons, formulas and denominators |
| Maturity | Assess control | framework/version, Current/Target, coverage and evidence; benchmark unavailable if insufficient |
| Billing | Review usage | logical assets, weights, 3-month daily average, missing data, hours separate |
| Owner | Review business | recurring revenue, direct cost, margin, cash/receivables, capacity and alerts |
| Help | Search guide | user roles, setup, policies, technical definitions and troubleshooting |

Prototype is offline and intentionally has role switching, not actual authorization. Data and decisions are illustrative, reset on reload. Integrations and owner values are simulations. No external actions, code execution or network connections. Validate user journey and compare with v0.2 on notebook before investing in production UI. Frontend release checks include 1366×768, 1920×1080, 2560×1440, 3440×1440 and 390×844; keyboard, screen reader review, long labels and both locales. Full bilingual release is pending.
