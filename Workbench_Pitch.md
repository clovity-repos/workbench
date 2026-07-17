# The Workbench — Governed AI for Enterprise Teams

**One line:** AI with guardrails, institutional memory, and a full audit trail — built for how enterprise teams actually work.

---

## The Problem

- Enterprise AI tools hand employees a blank chat box with no context, no oversight, and no record of what was decided
- Knowledge walks out the door when people leave
- AI requests bypass policy, generate compliance risk, and create no lasting value for the org

---

## What It Is

- A **single-file AI workspace** that runs in any browser — no install, no server, no IT ticket
- Every request passes through a **Policy Brain** before reaching a model: classified by task type, scored for risk, routed to the right compute tier
- Every interaction is logged in a **Flight Recorder** — full audit trail, human judgment captured, decisions preserved

---

## Core Capabilities

**Governed AI Conversations**
- Policy Brain classifies every prompt (explore / draft / analyze / recommend / act) and assigns a risk tier
- High-risk requests require human sign-off before proceeding — not a speed bump, a requirement

**Compute Ladder**
- Automatically routes to the right model for the task: local (Mistral → Qwen → DeepSeek) → OpenAI → Claude → offline mock
- Cost-matched to complexity — no one pays GPT-4o prices for a simple summary

**Org Intelligence**
- Force-directed network graph showing who knows what, who's connected to whom, where knowledge lives
- Ghost nodes for departed employees — their knowledge is preserved, not lost
- Department-level knowledge gap detection and connection suggestions

**Knowledge Brain**
- Auto-captures institutional knowledge from every substantive AI response
- Manually preserved items get a 1.5× retrieval boost — authoritative org docs rise to the top
- RAG-lite injection: relevant org knowledge surfaces automatically in future queries

**Atlassian Integration**
- Live Jira sprint data, JSM incidents, Confluence pages, goal tracking, and teamwork graph
- All injected into AI context automatically — the model knows what's open, overdue, and at risk
- In-chat Jira action buttons: transition issues, add comments, create tickets, directly from a conversation

**Agent Presence Rail**
- Enterprise agents (Rovo, Slack, ServiceNow, Salesforce) follow users across every view
- Per-action token cost estimates shown before firing — no surprise bills

**Prompt Coach**
- Real-time quality feedback on every prompt before it sends
- Shows token/cost tier, flags vague or underspecified requests, offers a tightening workflow
- Hard stop for extreme prompts — "narrow this down" before burning tokens on a wall-of-text response

**Multi-View Workspace**
- Chat · Dashboard · My Work Timeline · Projects & Tasks · Org Intelligence · Team Matrix · Insights & Analytics · Approvals Kanban · Documents & Data
- All in one file. No tabs, no navigation away.

**Multi-Tenant, Multi-Profile**
- Switch between enterprise (general) and federal (DOI) tenants
- Each profile carries role, goals, communication style, and topic affinity — injected into every model call
- Prime Directives from org goals flow into every system prompt automatically

---

## What Makes It Different

- **AI that learns your org** — not a generic chat interface; context from Jira, Confluence, goals, and past conversations shapes every response
- **Accountability baked in** — every interaction is auditable: what was asked, what AI said, what the human decided, and what the risk was
- **Knowledge that outlasts people** — ghost nodes preserve the expertise of departed team members; the org brain keeps growing
- **Zero infrastructure required** — IndexedDB persistence, fully offline-capable with mock mode; cloud-upgradeable by changing 3 config values

---

## Built For

- Enterprise teams that need AI with accountability, not just speed
- Federal and regulated environments where every AI interaction must be defensible
- Knowledge-intensive orgs where institutional memory is a competitive asset
