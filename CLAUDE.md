# The Workbench — Architecture & Development Context

> **Read this first at the start of every session.**
> This is the living brain of the project. Update it whenever a major feature lands or a key decision is made.

---

## What This Is

**The Workbench** is a governed AI workspace for enterprise and federal (DOI) environments. It is a **single-file, zero-dependency vanilla JS HTML application** — no React, no build step, no CDN, no server. Open `TheWorkbench.html` in a browser and it runs.

**Company context injected into every model call:** Nexus Dynamics Inc. (general tenant) and DOI (federal tenant). The app is multi-tenant — every policy, mock response, and context card adapts to the active tenant.

**The core value proposition:** AI with guardrails. Every request goes through a Policy Brain before reaching a model. Every interaction is logged. Human judgment is captured. Knowledge is preserved even when people leave.

---

## Scalability Architecture (added session 5)

Three objects sit between the app and its storage/auth layers. Transparent in local mode — change two values to go multi-instance.

### `APP_CONFIG`
```js
{ version, mode:'local'|'api', apiBase:null, tenantId:null, features:{multiUser,centralAudit,serverPolicy,ssoAuth} }
```

### `AUTH`
```js
{ token, userId, headers(), validate() }  // validate() called before appInit in api mode
```

### `DB` — storage adapter
```js
DB.put(store, record)    // stamps _tenant/_updatedAt/_clientId → IDB or API
DB.remove(store, id)     // idbDelete or DELETE /v1/{store}/{id}
DB.getAll(store)         // always MEM cache (sync)
```
All high-level save functions go through `DB.put`/`DB.remove`. Raw `idbPut`/`idbDelete` only exist inside the DB adapter itself and `seedDummyRecords`.

**To go multi-instance:** `APP_CONFIG.mode='api'`, `APP_CONFIG.apiBase='<url>'`, set `AUTH.token`. Done.

---

## Design Constraints — Never Break These

1. **Single file.** Everything in `TheWorkbench.html`. No separate CSS, JS, or asset files.
2. **Zero dependencies.** No npm, no CDN imports, no external libraries.
3. **No build step.** The file is the deliverable. Open it and it works.
4. **IndexedDB for all persistence.** No localStorage, no sessionStorage for user data.
5. **Sync reads, async writes.** All reads come from the in-memory `MEM` cache (instant). All writes go to both MEM and IndexedDB (fire-and-forget). This is the performance contract — never break it.
6. **Profile context injection must be fast.** `buildProfileContext()` is pure string concatenation. No async calls, no awaits in the hot path.

---

## Tech Stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Vanilla JS (ES2020+) | No frameworks |
| Persistence | IndexedDB | Wrapped in MEM cache for sync reads |
| Styling | CSS custom properties (dark theme) | `--bg`, `--s1`–`--s4`, `--ac`, `--t1`–`--t3`, `--bd` |
| Models | Compute Ladder (see below) | Mistral → Qwen2.5 → DeepSeek-R1 → OpenAI → Claude → Mock |
| Streaming | Ollama `/api/chat` + OpenAI SSE | Full streaming, stop button wired |

### Compute Ladder (model routing)
Policy Brain (`policyEval()`) classifies every request by task type and risk, then routes:

1. **Mistral** — policy evaluation only
2. **Qwen2.5-coder** — draft/light tasks
3. **DeepSeek-R1** — analysis/reasoning
4. **OpenAI (GPT-4o)** — complex tasks when local models fail
5. **Claude** — highest capability fallback
6. **Mock** — always available offline, pulls from `getMockResponse()`

Keys are stored in `S.apiKey` (OpenAI) and `S.claudeKey` (Claude) — session-only, never persisted.

---

## State Object (`S`)

The single source of truth. All UI reads from `S`, all writes go to `S` then IDB.

```js
S = {
  user: null,              // active profile object
  tenant: 'general',       // 'general' | 'doi'
  apiKey: '',              // OpenAI key (session only)
  claudeKey: '',           // Claude key (session only)
  ollamaModel: '',         // currently selected local model
  localModels: { policy, draft, analyze },
  ollamaAvailable: false,
  history: [],             // LLM conversation history (injected into every call)
  messages: [],
  contextCards: [],
  rightTab: 'context',
  loading: false,
  currentView: 'chat',     // 'chat' | 'dashboard' | 'mywork' | 'projects' | 'orgnet'
  currentProfileId: null,
  usage: { totalTokens, openaiTokens, claudeTokens, localTokens, sessionCost },
  ctx: { focus, projectId, decisions, facts, outputs, sessionStart },
  onbStep: 0,              // onboarding step 0–6
  onbName, onbTenant, onbRole, onbSkill: 0, onbGoals: [], onbCommStyle: '',
  _reOnboarding: false,
  atlassian: {          // persisted three ways as of session 14 — see Session 14 notes below.
                        // This comment previously said "session-only, never persisted to IDB",
                        // which was never accurate: creds are written to IDB, localStorage,
                        // AND (session 14) a server-side file. Corrected here.
    domain: 'clovity-demos.atlassian.net',
    email: '', token: '',
    enabled: false,
    users: [], projects: [],
    lastSync: null,     // ISO timestamp
    syncing: false,
  },
}
```

---

## IndexedDB Schema

Database: `workbench_v2` (version 1 — bump `DB_VER` if you add stores)

| Store | Key | Contents |
|---|---|---|
| `projects` | id | Project objects |
| `tasks` | id | Task objects linked to projects |
| `threads` | id | Conversation threads |
| `fr` | id | Flight Recorder entries (up to 200) |
| `profiles` | id | User profiles (multi-profile system) |
| `knowledge` | id | Institutional knowledge items |

**In-memory cache:** `MEM = { projects, tasks, threads, fr, profiles, knowledge }`
All stores load into MEM on `dbInit()`. Always read from MEM. Write to both MEM and IDB.

> **If you add a new store:** update `idbOpen()` store list, `MEM` init, `dbInit()` destructure, and `idbClear` calls in `confirmWipeAll()`.

---

## Features Built (as of 2026-06-16, session 7)

### Session UX (added session 5)
- [x] **Session Intelligence Brief (Direction A)** — modal on app load, once/day; greeting + 3 live signals (pending approvals, overdue tasks, knowledge count) + 3 role-specific suggested starts; show/hide toggle persisted to IDB settings
- [x] **Guided Empty State (Direction B)** — replaces blank chat with role-aware tile grid; live badges for pending approvals + overdue tasks; tiles fire `sendMessage()` / `setView()` / `prefill()`; auto-hides when first message is added; refreshes on each `setView('chat')` return
- [x] **Session Focus Compass (Direction C)** — collapsible strip above input zone; chips from active projects + role defaults; selecting a chip sets `S.ctx.focus` (injected into every prompt); collapses to focus indicator; expand/collapse persistent in session; `clearFocus()` to reset
- [x] `ROLE_SUGGESTS` object — 9 roles × 3 prompts for Brief modal + Welcome tiles
- [x] `buildCompassChips()` — active projects (up to 2) + role defaults (3) = up to 5 chips
- [x] `showSessionBrief()` / `dismissSessionBrief()` / `updateBriefSetting()` / `briefSuggestClick()`
- [x] `renderWelcome()` / `renderCompass()` / `setFocus()` / `clearFocus()`

### Guide System — Adaptive In-Context Training (added session 5)
- [x] **`GUIDE` object** — `trigger(id)`, `shouldShow(id, opts)`, `seen(id)` — IDB-backed per-element state. Returns `'full'` / `'brief'` / `false`. Nothing is ever permanently dismissed — `seen()` resets `triggerCount` to 0 so reminders return after `repeatAfter` new triggers.
- [x] **`buildGuide(id, opts)`** — renders full callout or brief strip based on `shouldShow` result; returns `''` if not due. Always called at render time, not on trigger.
- [x] **`dismissGuide(el, id)`** — hides element, calls `GUIDE.seen(id)`.
- [x] **`toggleGuideWhy(btn)`** — expands/collapses "why?" inline explainer on Policy Brain decisions.
- [x] **`showGuideToast(msg, ms)`** — auto-dismiss floating toast (used for compass tip).
- [x] **9 guide elements** with their trigger hooks:
  1. `riskTier` — Policy Brain high/critical risk primer; trigger in `addMessage()`; firstAfter:1, repeatAfter:5
  2. Policy Brain `why?` inline expander — always-on toggle per message; no tracking needed
  3. `judgmentCoach` — Human Judgment form coaching; trigger in `addMessage()`; firstAfter:1, repeatAfter:3
  4. `judgmentNote` — empty-note quality nudge; trigger in `subJ()` on high-risk empty submit; firstAfter:1, repeatAfter:2
  5. `preserveNudge` — knowledge preservation reminder; trigger every AI response in `addMessage()`; firstAfter:5, repeatAfter:8
  6. `orgTour` — Org Intelligence reading guide; trigger in `showOrgNet()`; firstAfter:1, repeatAfter:4
  7. `ghostCallout` — Ghost node knowledge transfer callout; trigger in `renderNodeDetail()` when ghosts exist; firstAfter:1, repeatAfter:3
  8. `approvalsGuide` — Approvals queue explainer; trigger in `showApprovalsView()`; firstAfter:1, repeatAfter:5
  9. `compassTip` — Focus compass benefit toast; trigger in `setFocus()`; firstAfter:1, repeatAfter:5

### Core Infrastructure
- [x] IndexedDB persistence layer with MEM cache
- [x] Multi-profile system (switch, re-onboard current user, add new profile, full wipe)
- [x] 7-step adaptive onboarding — captures name, env, role, goals (multi-select), skill, comm style
- [x] Profile context injection — `buildProfileContext()` prepended to every system prompt (~300 tokens)
- [x] Multi-tenant (Nexus Dynamics general + DOI federal)

### AI & Routing
- [x] Policy Brain (`policyEval()`) — classifies task type + risk, governs every request
- [x] **Policy Brain bug fix (session 11)** — `high` risk had no branch in `policyEval()` and fell through to `allow`. Added `if(risk==='high')return{decision:'warn',...humanJudgment:true}` so PII/credential/salary queries now correctly warn + require human judgment. Also fixed `PROHIBITED` trailing-space gap: changed `p.includes(a)` → `(p+' ').includes(a)` so end-of-sentence matches work (e.g. "can you hire" no longer escapes the check).
- [x] **`getMockResponse()` role awareness (session 11)** — `role` parameter was declared but never used. Added role-detection flags (`isExec/isLegal/isManager/isAnalyst`) and role-adaptive framing: `roleIntro` (strategic/compliance/operational/KB), `roleNextStep` (escalate to approvers / flag regulatory exposure / coordinate with team / context cards). Executive responses truncate detail; legal responses expand regulatory citations with full standard names; all 5 task types (explore/draft/analyze/recommend/fallback) now adapt their content, caveats, and next-step language to the active user role.
- [x] Compute Ladder — Mistral → Qwen2.5 → DeepSeek-R1 → OpenAI → Claude → Mock
- [x] Full streaming (Ollama + OpenAI SSE), stop button
- [x] Routing indicator — replaces manual mode buttons, shows post-hoc what Policy Brain decided
- [x] 6-tier resource cost meter (XS→XXL), per-message badge + cumulative session usage
- [x] Recommendation chips (3 per response, click fires `sendMessage()` directly — no re-prompt)
- [x] `WorkbenchContext` layer — session context injected into every call

### Views
- [x] **Chat** — main conversation, streaming, Policy Brain output, human judgment capture
- [x] **Dashboard** — role-adaptive, charts, dummy data, skill tracking
- [x] **My Work** — Flight Recorder history, resume/delete/add to project
- [x] **Projects & Tasks** — create projects, tasks, link conversations
- [x] **Org Intelligence** — see below

### Org Intelligence (🕸)
- [x] Force-directed network graph (canvas, physics simulation, drag/zoom/pan)
- [x] SVG org tree (alternate view, bezier connectors)
- [x] 22 active nodes + 2 ghost nodes (departed employees, knowledge preserved)
- [x] Edge types: team (blue), knowledge flow (green), preserved (yellow dashed), suggested (indigo dashed)
- [x] Node detail panel — role, usage, knowledge score, topics, connections
- [x] Org Pulse — trending topics with progress bars, org-wide stats
- [x] Ghost nodes — semi-transparent, dashed ring, "Start knowledge transfer" button
- [x] Filter bar: All / Revenue / Product & Eng / G&A / Leadership
- [x] **Graph redesign (session 4)** — flat opaque circles (no glow/halos), dept name + member count inside node, edges offset to circle surface, solid `#06081a` bg with dot-grid, wider ring spread (0.40), increased spring distances

### Institutional Knowledge Capture
- [x] Auto-extract: snippet captured from every substantive AI response → IndexedDB
- [x] Manual 🔖 Preserve button on every AI message
- [x] `saveKnowledgeItem()` / `loadKnowledge()` / `captureFromResponse()`
- [x] Ghost node knowledge preserved when profiles deleted

### Atlassian Integration
- [x] Credentials (email + API token) persisted three ways as of session 14 — IndexedDB, localStorage backup, and a server-side file (`.atl_creds.json`, via `WorkbenchProxy.py`). The old "session-only, never written to IndexedDB" claim was inaccurate even before session 14 — see Session 14 notes for the actual history and the origin-independence rationale.
- [x] Domain hardcoded to `clovity-demos.atlassian.net` by default (demo site only, NOT enterprise)
- [x] `atlassianFetch(path)` — authenticated Jira Cloud REST API fetch
- [x] `syncAtlassian(showFeedback)` — pulls users + projects, builds merged node list
- [x] `buildMergedOrgNodes()` — real Jira users appended to mock ORG_NODES (no replacement, dedup by name)
- [x] `buildMergedOrgEdges()` — Atlassian nodes get knowledge-flow edges to same-dept mock peers
- [x] Toggle pill in Org Intelligence toolbar — click to enable/disable; opens key modal if no creds
- [x] `⬡ Atlassian` pill shows user count badge when synced
- [x] Blue `J` dot badge on Atlassian nodes in the network graph
- [x] Blue `JIRA` badge in node detail panel for Atlassian nodes
- [x] "Test Sync" button in keys modal with live feedback
- [x] `getFilteredNodes()` and `getFilteredEdges()` route through `_activeOrgNodes()/_activeOrgEdges()` — always respects toggle
- [x] `atlassianPost()` function — POST-based Jira API requests (GET /search deprecated, now POST /rest/api/3/search/jql)
- [x] Risk signals: overdue, stale (7d+), blockers, unassigned high-pri — stored in `S.atlassian.*`
- [x] Sprint data via Agile API — `S.atlassian.activeSprint` with issue progress
- [x] Workload heat map — `S.atlassian.workload` (assignee → open issue count)
- [x] Jira action buttons: `jiraTransitionIssue()`, `jiraCommentModal()`, `jiraCreateModal()`
- [x] Dashboard Atlassian panel — risk signal strip, sprint progress, workload heat map, priority issues
- [x] `S.dashAtlassian` toggle (default true), persisted to IDB settings store
- [x] Jira On/Off toggle pill in dashboard header
- [x] `S.atlassian.syncCount` — Rovo/Jira bar in model usage chart (Chart.js, `#2684ff`)

### Atlassian fixes (session 6)
- [x] **Dashboard "reconnect" state** — when `S.atlassian.enabled` is true but `S.atlassian.users.length===0` (creds reset on refresh, by design — session-only), the JIRA INTELLIGENCE panel now shows a distinct "⚠ reconnect needed — creds reset each session" badge + "Reconnect →" button, instead of the generic "connect to activate" copy used for never-connected state. Three states total: never connected / reconnect needed / active+synced.
- [x] **Rovo named in model usage chart** — `modelUsage` key renamed `'⬡ Jira API'` → `'⬡ Rovo (Jira)'`; chart label mapping changed from `k.split(' ')[0]` to `k.replace(/^⬡\s*/,'').split(' ')[0]` so the bar now reads "Rovo" instead of just the `⬡` symbol. `barColors` logic (`k.includes('Jira')`) still matches via `(Jira)` suffix.

### Performance & reliability fixes (session 6)
- [x] **Dashboard double-computation fix** — `generateDashboardData()` (uses `Math.random()`) was called once in `showDashboard()` and again inside `buildDashboardHTML()`, so summary cards and charts disagreed on every render. `buildDashboardHTML(role,tenant,skill,d)` now accepts a pre-computed `d` (falls back to generating its own if omitted); `showDashboard()` computes `d` once and threads it to both `buildDashboardHTML()` and `renderDashboardCharts(d)`. Cards and charts now always agree.
- [x] **Ollama timeout/fallback fix** — a timeout-triggered `AbortError` in `callOllamaStream` was indistinguishable from a user-initiated stop, so a slow/dead local Ollama caused `sendMessage` to dead-end silently with no fallback. The internal timeout timer now aborts with `reason:'timeout'`; `callOllama`/`callOllamaStream` catch blocks detect this, set `S.ollamaAvailable=false` (+ `updateModelChip()`), and throw a distinguishable error. `sendMessage`'s fallback chain now skips the other local models entirely once Ollama is known down (`S.ollamaAvailable?...filter(...):[]`), avoiding repeated 20-25s timeouts on every fallback hop.

### Cloud-readiness prep (session 7)
- [x] **Git repo initialized** — `git init`, `.gitignore`, initial commit tagged `v1.0-local-mvp`. Dated backup `backups/TheWorkbench_2026-06-16.html` also created. Rollback: `git checkout v1.0-local-mvp`.
- [x] **DB adapter audit** — confirmed all `save*` functions use `DB.put`/`DB.remove`. Only documented exception was `seedDummyRecords` (now fixed).
- [x] **`seedDummyRecords` IDB bypass fixed** — changed `idbPut('fr',r)` → `DB.put('fr',r)`. All write paths now route through the DB adapter; cloud API mode will receive seed writes correctly.
- [x] **`APP_CONFIG` moved to top of script** — now the first thing in `<script>`, before `S`. Clearly marked `CLOUD DEPLOYMENT CONFIG` section with the 3 values that change for cloud deployment. `buildDate` updated to `2026-06-16`, version bumped to `1.1.0`.
- [x] **Supabase schema documented** — PostgreSQL table definitions for all 8 stores (profiles, projects, tasks, threads, fr, knowledge, approvals, settings) in `## Cloud Architecture` section of CLAUDE.md. Includes RLS policy pattern and tenant isolation strategy.
- [x] **Clovity OS API surface defined** — 6 REST endpoints documented (`/v1/decisions`, `/v1/knowledge`, `/v1/profiles`, `/v1/fr`, `/v1/directives`, `/v1/approvals`). Directives payload shape stubbed for when Clovity OS is ready to push prime directives down.

### Atlassian Goals + Prime Directives (session 7)
- [x] **`MOCK_GOALS` constant** — 6 realistic Nexus Dynamics goals (3 company-level, 3 team-level) with status, progress, owner, and description. Mirrors Atlas Goals REST API response shape for easy swap-in when Atlas is live.
- [x] **`fetchAtlassianGoals()`** — tries Atlas Goals REST API (`/rest/goals/1.0/goals`), normalizes response shape, falls back to `MOCK_GOALS` if endpoint unavailable. Returns `{goals, source:'atlas'|'mock'}`.
- [x] **Goals wired into `atlassianSync()` as step 6** — runs after sprint data; respects `syncTimedOut` guard. Stores `S.atlassian.goals` + `S.atlassian.goalsSource`. Pre-seeded with `MOCK_GOALS` in `appInit()` so prime directives inject before first sync.
- [x] **`buildProfileContext()` PRIME DIRECTIVES injection** — appends org goals to every system prompt. Leaders (vp/exec/director/cto/ceo/cfo) see company goals; ICs/managers see company + team goals. Status icons (✓/⚠/✗), progress %, and AT RISK flags included. Source badge `(Live · Atlas)` or `(Demo goals)`.
- [x] **`buildProfileContext()` cache** — dirty-flag cache (`_profileCtxCache`) keyed on `profileId|skill|commStyle|goalsLength|goalsSource`. Skips string rebuild on back-to-back identical calls.
- [x] **ORG GOALS dashboard widget** — shown in JIRA INTELLIGENCE panel when synced. Progress bars per goal, status color-coding, "injected as prime directives" label. Source badge indicates live vs demo data.

### Knowledge Brain — RAG-lite injection (session 7)
- [x] **`extractKeywords(text)`** — strips 60+ stop words, returns unique 4+ char tokens from input text. Used as query representation.
- [x] **`_scoreKnowledgeItem(queryKws, item)`** — scores one knowledge item: keyword overlap count × recency decay (0.2 floor over 90 days) × preservation boost (1.5× for manually saved items). Returns 0 for zero overlap (fast exit).
- [x] **`retrieveRelevantKnowledge(query, topN=3)`** — scores all `MEM.knowledge` items against current prompt, returns top-N as formatted `RELEVANT KNOWLEDGE` context block. Pure in-memory, sync, zero cost. Returns `''` when knowledge store is empty or no overlap found.
- [x] **`_STOP` constant** — Set of 60 common English stop words, hoisted outside function to avoid re-creation per call.
- [x] **`knowledgeCtx` wired into `sendMessage()`** — called just before `sys` is assembled. Injected at the end of the system prompt: `sys = buildSystem(...) + profCtx + coCtx + seedCtx + wbCtx + docCtx + atlCtx + knowledgeCtx`. The knowledge brain now reads its own captured knowledge back into every response.

### Context Budget Enforcement (session 7)
- [x] **`CTX_BUDGET = 2000`** — token ceiling for all injected context sections (after `buildSystem()`). Keeps local 8k-context models from being starved of conversation space as context injection grows.
- [x] **`estTokens(str)`** — rough token estimate: `Math.ceil(str.length/4)`. No external calls, sync, instant. Used only for budget accounting.
- [x] **`buildCtxWithBudget(sections)`** — accepts `[{text, required}]` array in priority order. `required:true` sections always included (never trimmed). Optional sections fill remaining budget in order; oversized sections trimmed to fit only if >80 tokens remain (avoids injecting truncated sentences). Returns concatenated context string.
- [x] **Priority order** (highest → lowest): `profCtx` (required) → `coCtx` (required) → `docCtx` → `knowledgeCtx` → `atlCtx` → `wbCtx` → `seedCtx`. Add new context sections by inserting at the appropriate position in `buildCtxWithBudget([...])` in `sendMessage()`.
- [x] **`sys` assembly replaced** in `sendMessage()` — now `buildSystem(...) + buildCtxWithBudget([...])` instead of raw string concatenation.

### Topic Frequency Tracking (session 7)
- [x] **`trackTopics(prompt)`** — called at the top of the real-model path in `sendMessage()`. Extracts topics from the current prompt using `extractTopics()`, increments counts in `profile.topicFreq` (a `{topic: count}` map), and persists via `DB.put('profiles', profile)`. Fire-and-forget, synchronous read, no hot-path cost.
- [x] **`buildProfileContext()` topic injection** — reads `profile.topicFreq`, filters to topics with ≥2 hits (avoids single-query noise), sorts by frequency, takes top 3, appends: `"Frequently discussed topics: budget (8×), vendor (5×)…"` to the profile block. Placed between the base profile text and PRIME DIRECTIVES.
- [x] **Cache key updated** — `_profileCtxCache` key now includes `topSig` (top-3 topic names joined). Cache invalidates only when the top-3 composition changes — not on every message. Efficient.

### Mock Sprint + Org Graph User Integration (session 8)
- [x] **`MOCK_SPRINT` constant** — added near `MOCK_GOALS`. 18 realistic issues (APEX-/CI- keys), 11 done, 5 in progress, 2 todo, 61% complete, 6 days remaining. `endDate` computed via IIFE (always 6 days from script load). `issues[]` shape has `fields.status.statusCategory.key` matching the dashboard renderer.
- [x] **MOCK_SPRINT fallback in `syncAtlassian()`** — after sprint try/catch block: `if(!activeSprint) activeSprint=MOCK_SPRINT`. Fires when demo instance has no running sprint.
- [x] **MOCK_SPRINT seeded in `appInit()`** — `if(!S.atlassian.activeSprint){ S.atlassian.activeSprint=MOCK_SPRINT; }` alongside MOCK_GOALS seed. Sprint shows on dashboard immediately when Jira is connected.
- [x] **`buildDeptNodes()` uses `_activeOrgNodes()`** — was iterating `ORG_NODES` directly; now uses `_activeOrgNodes()` so all 181 synced Atlassian users roll up into department node member counts.
- [x] **`buildDeptEdges()` uses `_activeOrgNodes()` + `_activeOrgEdges()`** — idMap now built from merged node list; edge list from merged edges. Dept-level graph correctly aggregates the full merged org.

### JSM Service Management Integration (session 8)
- [x] **`MOCK_JSM` constant** — realistic demo data: 2 service desks (IT Help Desk, Engineering Operations), 3 active incidents (P1/P2 with SLA risk flags), 5 open requests with SLA status (OK/AT_RISK/BREACHED), queue summary per desk, 79% SLA health score. Falls back from live sync automatically.
- [x] **`syncJSM()`** — hits `/rest/servicedeskapi/servicedesk` to get service desks, then JQL search for all open issues in those projects. Classifies issues as incidents vs requests by `issuetype.name`. Computes queue summary and SLA health from priority fields (proxy where real SLA fields aren't accessible). Falls back to `MOCK_JSM` on any error.
- [x] **Wired as step 8 in `syncAtlassian()`** — runs after Confluence sync. Result stored in `S.atlassian.jsm`. Seeded with `MOCK_JSM` in `appInit()` so dashboard renders immediately.
- [x] **Dashboard JSM panel** — amber-bordered panel below Jira Intelligence. Shows: active incidents grid (priority badge, assignee, SLA risk flag, clickable to prefill chat), open requests with SLA status chips (OK/AT RISK/BREACHED), queue summary row, SLA health progress bar. Live/Demo source badge.
- [x] **`buildAtlassianContext()` JSM injection** — when `atl.jsm` is populated, appends incident list, SLA at-risk requests, and SLA health to the AI context block. Cache key extended to include `jsm.incidents.length`. AI can now answer "what incidents are open?" or "what's our SLA health?" accurately.
- [x] **`S.atlassian.jsm`** — added to initial atlassian state (null until seeded by appInit or sync).

### Confluence → Knowledge Brain Pipeline (session 8)
- [x] **`syncConfluenceKnowledge()`** — fetches 10 most-recently-updated Confluence pages via CQL with `expand=space,history.lastUpdated,body.view`. Uses `page.body?.view?.value` with HTML stripping (not `excerpt` — the excerpt field is only populated on text-match queries, not date-sorted queries). Skips stubs (<15 words). Ingests up to 10 pages as knowledge items with `source:'confluence'` and `preserved:true` (triggers 1.5× RAG scoring boost — authoritative org docs). On each sync: removes stale Confluence items from MEM + IDB before inserting fresh ones.
- [x] **Wired as step 7 in `syncAtlassian()`** — runs after goals step; result count stored in `S.atlassian.cfPageCount`. Sync status message updated: "✓ Synced N users · M projects · K Confluence pages".
- [x] **Dashboard badge** — when `cfPageCount > 0`, JIRA INTELLIGENCE panel header shows green "📄 K Confluence pages in knowledge brain" badge alongside user/project counts.
- [x] **`S.atlassian.cfPageCount`** — added to initial atlassian state object; persists across dashboard renders.
- [x] **DOI Facilities Management page added** — `CONFLUENCE_PAGES.doi` now has 7 pages including Facilities Management Standards (480M acres, deferred maintenance $2.3B, E.O. 14008) and NPS Visitor Services Operations. Tags include `facilit`, `building`, `infrastructure`, `maintenance`, `land`.

### Teamwork Graph (session 8 continued)
- [x] **`MOCK_TEAMWORK_GRAPH` constant** — 10 nodes (people), 12 edges (collaboration links from shared project membership), 3 hotspots, 2 isolation-risk entries. Shape mirrors `computeTeamworkGraph()` return value.
- [x] **`computeTeamworkGraph()`** — pulls all assigned Jira issues via JQL, builds person→project membership map, generates edges for any two people sharing a project. Computes hotspots (top 3 collaborators) and isolation risk (≤1 collaborator). Falls back to `MOCK_TEAMWORK_GRAPH` on error.
- [x] **`_inferDept(name)`** — helper that looks up dept from `_activeOrgNodes()`; returns 'Unknown' if not found.
- [x] **`S.atlassian.twg`** — added to initial atlassian state. Seeded with `MOCK_TEAMWORK_GRAPH` in `appInit()`.
- [x] **Wired as step 9 in `syncAtlassian()`** — runs after JSM sync. Result stored in `S.atlassian.twg`.
- [x] **TWG dashboard panel** — teal-bordered panel after JSM panel. Left column: collaboration hotspots (avatar, name, dept, collaborator count, clickable to chat). Right column: workload distribution bar chart per top node + silo risk alert. Bottom row: top collaboration pairs as clickable chips showing shared projects.
- [x] **`buildAtlassianContext()` TWG injection** — appends hotspots and isolation risk to AI context. Cache key extended to include `twg.nodes.length`.

### Cross-Platform KEY ACTIONS Synthesis (session 8 continued)
- [x] **Dashboard KEY ACTIONS panel** — rendered between TWG panel and FEEDBACK ROW. Derives P1/P2/P3 actions from: JSM SLA-at-risk incidents, Jira blockers, overdue issues, sprint velocity risk, Atlas goal status, JSM SLA health below 80%. Each item is clickable to prefill chat. Color-coded by priority (red/orange/yellow).
- [x] **`buildAtlassianContext()` KEY ACTIONS block** — same cross-platform synthesis logic injected into the AI context string so the model can answer "what should I do today?" accurately without the dashboard being visible.

### Cross-Session Memory Synthesis (session 7)
- [x] **`synthesizeMemory(profileId)`** — reads last 20 FR entries, active projects, and knowledge count; extracts 5 signals (active projects, recent focus, key decisions with human notes, activity breakdown by task type, knowledge base size); writes compact summary (~75 tokens) to `profile.memSummary` + `profile.memSynthAt`. Staleness guard: skips if <5 min since last run AND <5 new FR entries. Fire-and-forget, all reads from MEM (sync), no LLM call needed.
- [x] **Trigger in `sendMessage()`** — called immediately after `captureFromResponse()` so the current FR entry is already in MEM when synthesis runs.
- [x] **`buildProfileContext()` memory injection** — injects `profile.memSummary` as `RECENT WORK CONTEXT` block, positioned between topic affinity line and PRIME DIRECTIVES. Part of `profCtx` (required), never trimmed by budget.
- [x] **Cache key extended** — `_profileCtxCache` key now includes `memSig` (minute-precision timestamp of last synthesis). Cache invalidates automatically when memory refreshes — no explicit flush needed.

### UI / Theme
- [x] **Dark/Light mode toggle** — sidebar button (☀/🌙), `body.light` CSS override class, `toggleTheme()` + `applyTheme()`, persisted to IDB `settings` store with `id:'theme'`, restored in `dbInit()` + `appInit()`
- [x] **Atlassian logo** — corrected two-mountain-peak SVG in sidebar nav (was broken paths; now `atl-na`/`atl-nb` gradients with proper concave inner edge form)

### Other
- [x] Document upload — file context injected into model calls
- [x] Conversation threading — IndexedDB backed
- [x] Flight Recorder — 200-entry cap, full audit trail, human judgment recording
- [x] `seedDummyRecords()` — populates demo data for new installs

### Always-on Jira Data (session 9)
- [x] **`MOCK_ATL_USERS`** — 20 people with dept/email, matching real sync shape. Seeded in `appInit()` so `S.atlassian.users.length > 0` always on load.
- [x] **`MOCK_ATL_PROJECTS`** — 5 projects (APEX, CI, MOB, DATA, GTM). Seeded alongside users.
- [x] **`MOCK_RECENT_ISSUES`** — 15 issues in flat structure (matching `syncAtlassian` step 3 output — NOT the raw Jira API `fields.*` shape). Correct fields: `key, summary, status, statusCat, assignee (string), priority, projectKey, project, updated, duedate, issuelinks[]`.
- [x] **`MOCK_OVERDUE_ISSUES`, `MOCK_BLOCKER_ISSUES`, `MOCK_STALE_ISSUES`, `MOCK_UNASSIGNED_HIGH_PRI`** — all in flat structure with correct field names. Seeded in `appInit()` after user seeding.
- [x] **`S.atlassian.lastSync`** set to `new Date().toISOString()` in appInit seeding block — makes the panel show as "recently synced" without a real sync.
- [x] **`S.atlassian.enabled = true`** set in appInit seeding block — always shows full Jira Intelligence panel in demo mode. User can toggle off from Org Intelligence.
- [x] **MOCK_JSM expanded** — 6 active incidents (P1/P2/P3), 8 open requests, 3 service desks (IT Help Desk, Engineering Operations, Security & Compliance). SLA health 74%.

### In-chat Jira Action Buttons (session 9)
- [x] **`ISSUE_KEY_RE`** — regex `/\b([A-Z]{2,6}-\d{1,5})\b/g` used to scan AI response content for issue keys.
- [x] **`extractIssueKeys(text)`** — extracts unique issue keys from text, filters to known project prefixes, caps at 4 per response.
- [x] **`appendJiraActions(msgId, content)`** — appends a tray of `🔄 [KEY]` (Transition) + `💬 Comment` button pairs below the message for each detected issue key. Only for Atlassian-routed responses. Calls `jiraTransitionIssue()` and `jiraCommentModal()` on click.
- [x] **Wired in `sendMessage()`** — called after `appendRecs()` when `prov==='rovo'||isAtlassianQuery(prompt)`.

### Person-lookup on Demand (session 9)
- [x] **`fetchPersonIssues(name)`** — async JQL fetch: `assignee = "[name]" AND statusCategory != Done ORDER BY updated DESC`. Maps raw API response to flat structure. Returns `null` on error/no-creds (silent fallback to cached `recentIssues`).
- [x] **Wired in `callRovo()`** — when `intent==='person'`, detects mentioned user and calls `fetchPersonIssues()`. Stores result in `S.atlassian._personLiveIssues` (temp, cleared after use).
- [x] **`buildAtlassianQueryPrompt` 'person' intent upgraded** — uses live data when available (`[Live JQL]` label), falls back to cached. Shows open issues, overdue, blocking, collaborators. Data source badge in response.

### Sprint → Goal Linkage (session 9)
- [x] **`linkSprintsToGoals()`** — keyword-matches each sprint's issues against org goal titles + descriptions. Uses same stop-word list as `extractKeywords()`. Returns `{ sprintId: [{goalId, goalTitle, progress, status, matchingKeys}] }`. Pure in-memory, sync, zero cost.
- [x] **`S.atlassian.goalLinks`** — new state field. Seeded in `appInit()` + recomputed in `syncAtlassian()` as step 10.
- [x] **Dashboard sprint cards** — each card shows 🎯 chips for matched goals (up to 2), color-coded by status (on_track=green / at_risk=yellow / off_track=red).
- [x] **`buildAtlassianQueryPrompt` 'sprint' intent upgraded** — includes goal coverage in data slice. Directive asks model to assess whether sprint is actually delivering on linked goals.

### TWG Visual Graph (session 9 continued)
- [x] **`TWG_DEPT_COLOR`** — dept → hex color map (`Engineering:#6366f1`, `Product:#a855f7`, `Sales:#22c55e`, `Finance:#eab308`, `HR:#f97316`, `Operations:#06b6d4`, `Marketing:#f472b6`, `Unknown:#64748b`). Used in canvas draw + hotspot avatar badges in HTML.
- [x] **`initTWGGraph(canvasId, twgData)`** — bootstraps canvas force graph after DOM inject. Ring placement → 360 pre-convergence steps → attaches mouse events (drag, hover, click-to-chat) → starts `_twgLoop()`.
- [x] **`_twgStep(alpha, W, H)`** — one physics tick: O(n²) repulsion (min-dist = `(r_a+r_b)*2.8`), edge springs (ideal = `65+weight*28`), center gravity, velocity damping (`*0.78`), boundary clamp.
- [x] **`_twgLoop()`** — `requestAnimationFrame` loop; calls `_twgStep(0.06, W, H)` + `_twgDraw()` each frame.
- [x] **`_twgDraw()`** — dot-grid bg, edges with opacity/weight-scaled width + weight badge on ≥2-project edges, nodes (dept color fill, gold ring for hotspots, red dashed ring for silo risk, initials, first-name label), hover tooltip (name / dept / collaborators + issues count).
- [x] **`destroyCharts()` extended** — now also cancels `_twgAnim` and nulls `_twgCanvas`; called on every view switch so the graph loop stops when leaving the dashboard.
- [x] **`showDashboard()` wired** — `requestAnimationFrame(()=>initTWGGraph('twg-canvas', S.atlassian.twg))` runs after `innerHTML` is set, ensuring canvas element exists in DOM.
- [x] **Panel redesign** — full-width canvas (340px), dept legend strip with color dots + hotspot/silo key, 2-col hotspots+silo below, collaboration pairs at bottom with resolved node names (not IDs).

### Session 10 Features

#### Confluence Search Improvement
- [x] **Dual-pass `syncConfluenceKnowledge()`** — Pass 1: 10 most-recently-updated pages (unchanged). Pass 2: up to 5 keyword-matched pages via CQL text search using top-3 `profile.topicFreq` topics (≥2 hits). Deduplicates by page ID. Max 15 pages total per sync. Pass 2 is best-effort (errors are caught, sync continues with Pass 1 results).

#### Jira Create from Chat
- [x] **`jiraCreateModal(prefillTitle='')`** — updated to accept optional pre-filled title. Shows "✦ Pre-filled from conversation context" badge when populated. Cursor placed at end of pre-filled text.
- [x] **`_CREATE_PATTERNS`** — regex detecting creation-suggestion phrases: "create a ticket", "log this as", "file a bug", "add to the backlog", etc.
- [x] **`appendCreateJiraChip(msgId, content, prompt)`** — scans AI response for `_CREATE_PATTERNS`; appends a "➕ Create Jira Issue from this conversation" chip below the message when detected. Derives suggested title from the user prompt (first 80 chars). Chip opens `jiraCreateModal(title)`.
- [x] **Wired in `sendMessage()`** — called after `appendJiraActions()` for every response.

#### Goal Progress AI Narrative
- [x] **`generateGoalNarrative()`** — pure in-memory narrative synthesis from `S.atlassian.goals` + `S.atlassian.goalLinks`. Produces 2-3 sentence summary: overall health (on_track/at_risk/off_track counts + avg %), biggest at-risk goal (name, owner, %), sprint coverage gaps. Zero AI call needed.
- [x] **`showGoalNarrative(containerId)`** — toggles narrative box in-place inside the ORG GOALS widget. "Ask for deeper analysis →" button fires `sendMessage()`.
- [x] **"📊 How are we doing?" button** — added to ORG GOALS widget header. `id="org-goals-widget"` added to widget container for stable DOM targeting.

#### Real-time Sync Simulation (Org Intelligence)
- [x] **`_particles`, `_particleAnim`, `_showParticles`** — state vars for particle animation loop.
- [x] **`_initParticles()`** — creates 3 particles per `knowledge` edge, 2 per `preserved` edge, staggered start positions.
- [x] **`_drawParticles()`** — overlays particles on canvas after `drawGraph()`. Each particle: glow halo + solid core; opacity fades at edge endpoints (0–15% and 85–100% of travel).
- [x] **`_particleStep()`** — advances each particle `t` by its speed (0.0045–0.0075/frame); wraps to 0 on completion.
- [x] **`_particleLoop()`** — rAF loop: step → drawGraph() → drawParticles(). Self-cancels when `_showParticles=false`.
- [x] **`toggleParticles()`** — toggle handler; initializes particles on first enable; stops loop + static redraw on disable.
- [x] **"✦ Flow" button** — added to org toolbar (network view only). Background turns green when active.
- [x] **Cleanup** — `setView()` cancels `_particleAnim` when leaving orgnet view.

#### Connection Suggestion Engine (Org Intelligence)
- [x] **Inline in `renderNodeDetail()`** — after DEPT CONNECTIONS section. Computes topic overlap between selected dept and all unconnected depts using `ORG_NODES` person-level topic sets. Shows top 3 suggestions in indigo-bordered cards: dept badge, shared topic count, topic list, "Ask AI →" button firing `sendMessage()`.

#### Knowledge Gap Detection (Org Intelligence)
- [x] **Inline in `renderNodeDetail()`** — after KNOWLEDGE AREAS section, only for depts with ghost members. Identifies ghost topics not covered by any active member in the dept. Red alert card lists uncovered topics; green confirmation when all gaps covered. "Get AI recommendations →" button fires `sendMessage()` with gap details.
- [x] **Red badge on canvas nodes** — `drawGraph()` computes gap count for each dept node with ghosts; renders small red circle badge (8px radius) at top-right of the node with count.

### Session 11 Features

#### Bug Fixes
- [x] **KEY ACTIONS onclick HTML injection** — `JSON.stringify(a.action)` inlined in onclick attribute; special chars (`>`, `"`) broke HTML parsing. Fixed by storing `window._dashKeyActions[idx]` array before render and referencing by index in onclick. No more text leakage.
- [x] **APEX → NDX project key rename** — `APEX` was a real Clovity client project key. Renamed to `NDX` (Nexus Dynamics) throughout all mock data constants (`MOCK_SPRINT`, `MOCK_RECENT_ISSUES`, `MOCK_OVERDUE_ISSUES`, `MOCK_BLOCKER_ISSUES`, `MOCK_STALE_ISSUES`, `MOCK_ATL_PROJECTS`, sprint issues, FR prompt). `extractIssueKeys` known prefix list updated. Project name "Apex Platform" → "NDX Platform".

#### Notification Tray (132)
- [x] **`getNotifSignals()`** — aggregates live signals: pending approvals, SLA-at-risk JSM incidents (up to 2), overdue issue count, stale knowledge count. Returns array of `{icon, color, text, sub, action}` objects.
- [x] **`updateNotifBadge()`** — sets `#notif-badge` count + visibility. Called from `updateApprovalBadge()` so both badges stay in sync.
- [x] **`toggleNotifTray()`** — shows/hides dropdown panel above the bell button; renders signal rows with `window._notifActions[i]` index-based onclick (same injection-safe pattern as KEY ACTIONS fix).
- [x] **Bell button + tray** — added above profile chip in sidebar. `id="notif-btn"` / `id="notif-tray"` / `id="notif-badge"`. Closes on outside click via document listener.

#### Saved Prompt Library (133)
- [x] **`loadSavedPrompts()` / `saveSavedPrompts()`** — stored in `settings` IDB under key `'savedPrompts'` (array of `{name, text, savedAt}`). No new IDB store needed — no DB_VER bump.
- [x] **`saveCurrentPrompt()`** — reads current `#chat-input` value, prompts user for name, appends to library. Shows guide toast on save.
- [x] **`togglePromptLibrary()`** — shows/hides panel above input zone; renders saved prompts with Use + ✕ delete buttons; close on outside click.
- [x] **📚 button** in input row opens the library. **＋📚 button** saves the current input. `id="prompt-lib-btn"` / `id="prompt-library-panel"`.

#### Knowledge Staleness Alerts (134)
- [x] **`_isStale(item)`** — returns true when item age > `STALE_DAYS` (90) days. Checks `item.ts`, `item.savedAt`, or `item._updatedAt` in that order.
- [x] **Stale badge in right panel** — `renderRightPanel()` knowledge cards append amber "Stale" chip when `_isStale(c)` is true.
- [x] **Stale section in My Work** — `buildMyWorkHTML()` appends "⚠ Stale Knowledge" section listing items with Review → button that prefills the chat.
- [x] **Notification tray signal** — `getNotifSignals()` includes stale count; clicking navigates to My Work.

#### AI Judgment Quality Coaching (135)
- [x] **`generateJudgmentCoaching()`** — reads `MEM.fr` entries with `humanJudgment:true`; computes action breakdown (accept/modify/reject/escalate counts), note rate (%), high-risk acceptance rate, composite quality score (0–100). Returns `{msg, detail, tip, score, noteRate}`.
- [x] **`showJudgmentCoaching()`** — renders coaching card inside `id="judgment-coaching-card"` placeholder in My Work view. Color-coded score, action breakdown, and personalized tip.
- [x] **"🧠 Coach me" button** — added to My Work header toolbar. Toggles coaching card inline.

#### Multi-User Team Activity (136)
- [x] **Team Activity section in My Work** — `buildMyWorkHTML()` appends "👥 Team Activity" section at bottom. Reads `MEM.fr` entries where `r.profileId !== S.currentProfileId`. Shows avatar, name, role, task icon, intent, decision badge, timestamp. Up to 8 recent entries from other profiles.

### Session 12 Features (2026-06-18)

#### Team & Collaboration — Workbench Matrix (150)
- [x] **`showTeamView()`** — 4-tier hierarchy view (Executive → C-Suite → VP & Director → Manager & IC). 20 active workbench cards + ghost strip. Division filter (All / Revenue / Product & Eng / G&A / Leadership) dims non-matching cards to 26% opacity. Roll-up stats band shows per-tier avg AI usage and knowledge score.
- [x] **Workbench cards** — 152px wide, dept-color left border + colored avatar, name, mono title, AI usage bar, knowledge score, up to 2 topic pills, green/grey status dot. Hover lifts 2px.
- [x] **SVG Bezier connectors** — `_drawMatrixConnectors(parentOf)` computes DOM positions post-render and draws cubic bezier paths from each parent card bottom to child card top. Separate `#matrix-svg` layer at z-index 0.
- [x] **Nav wired** — `id="nav-team"` pointing to `setView('team')`. Route added to `renderViewArea()`.
- [x] **`let _teamFilter='all'`** and `let _teamHeatMap=false` declared at module level.

#### Collaboration Heat Map (151)
- [x] **`_applyTeamHeatMap(btn)`** — toggleable overlay (`#heat-svg` at z-index 2). Reads `S.atlassian.twg.edges`, resolves source/target names to ORG_NODE ids via name→id lookup. Draws straight lines colored by weight: blue (w=1) → teal (w=2) → amber (w≥3). Opacity and stroke-width scale with weight.
- [x] **Gold ring** — `box-shadow` on hotspot cards (`S.atlassian.twg.hotspots`). **Red dashed outline** on silo-risk cards (`S.atlassian.twg.isolationRisk`).
- [x] **"◉ Heat Map" toggle button** — in Team view header; turns green with "ON" label when active. Clears rings and `#heat-svg` when toggled off.

#### Live Jira Badges in Team View (152)
- [x] **`_applyJiraBadges()`** — called post-render. Matches `S.atlassian.users` display names against ORG_NODE names (exact + first-name fuzzy). Appends blue "J" or "J·N" (open issue count) badge at top-right of matched cards. Active user's card gets an indigo outline.
- [x] **Issue count** — from `S.atlassian.recentIssues` aggregated by assignee name.

#### Insights & Analytics View (153)
- [x] **`showInsightsView()`** — full analytics dashboard with 4 sections. Nav `id="nav-insights"` wired to `setView('insights')`. Route added to `renderViewArea()`.
- [x] **KPI strip** — 4 cards: Total AI Interactions (FR count), Org AI Adoption (avg aiUse%), Knowledge Items, Policy Allow Rate.
- [x] **AI adoption bar chart** — inline SVG bar chart by tier (Executive/C-Suite/VP/IC), showing avg AI usage per level, colored by tier.
- [x] **Policy decisions donut** — inline SVG donut (Allow/Warn/Block slices) with total decision count in center.
- [x] **Task type mix** — 5 pill cards (explore/draft/analyze/recommend/other) showing % share of FR entries.
- [x] **Topic frequency cloud** — top 20 topics from `profile.topicFreq` + FR prompt words; font-size and opacity scale by frequency; hue from character hash; clicking a topic prefills chat.
- [x] **Model usage bars** — top 5 models from FR `model` field, horizontal bar per model.
- [x] **Knowledge by dept** — avg knowledge score per dept, horizontal bar, dept-colored.
- [x] **Active sprint** — progress bar, done/inprogress/todo counts, days remaining from `S.atlassian.activeSprint`.
- [x] **Top AI adopters** — top 5 ORG_NODES by aiUse%, clickable avatar+bar+% list.

#### Approvals Kanban Pipeline (155)
- [x] **`showApprovalsView()` rebuilt** — 5-column Kanban: Pending | In Review | Changes Requested | Approved | Rejected. Horizontal scroll with `min-width:900px` board.
- [x] **Stats bar** — 7 metric tiles (Total, Awaiting, In Review, Approved, Rejected, Overdue, % Resolved). Overdue tile only shown when count > 0.
- [x] **Kanban cards** — risk-colored header strip, 2-line prompt preview, age badge (h/d), assignee, note/Jira key indicators. Overdue indicator (> 48h still pending). Hover lift effect.
- [x] **Quick action buttons** — Pending cards: ✓ / 👁 / ✗ inline (no modal required). In Review cards: Approve / Request Changes inline. `_quickApv(idx, newStatus)` — index-based, injection-safe.
- [x] **`showApvModal(idx)`** — full detail modal on card click: prompt, AI response, policy evaluation, reviewer note, full action buttons + optional Jira push. Modal overlay closes on backdrop click.
- [x] **`doApprovalAction()` updated** — reads from `apv-modal-comment` or legacy `apv-comment` textarea; closes modal on action; same FR log + `updateApproval()` + badge refresh.
- [x] **`_apvCardItems` window array** — injection-safe click handler pattern (same as `_dashKeyActions`, `_notifActions`).

#### Documents & Data (156–159)
- [x] **`documents` IDB store** — added to `idbOpen()`, `MEM`, `dbInit()`, and `confirmWipeAll()`. `DB_VER` not bumped (store was already staged in prior session).
- [x] **Nav wired** — `id="nav-docs" onclick="setView('docs')"`. Route in `renderViewArea()`: `else if(view==='docs') showDocumentsView()`.
- [x] **State vars** — `_docsTab`, `_docsSearch`, `_docsSelected`, `_analyzeData`, `_analyzeChart` at module level alongside `_teamFilter`.
- [x] **`saveDocument(doc)` / `deleteDocument(id)`** — upsert/remove through `DB.put`/`DB.remove` + MEM sync. `_docIcon(type)` + `_docSizeStr(bytes)` formatting helpers.
- [x] **`showDocumentsView()`** — 4-tab layout: Vault / Data Analyzer / Report Generator / Live Connectors. Tab bar + shared header.
- [x] **Document Vault tab** — drag-and-drop upload zone + file picker (`_handleDocDrop` / `_handleDocFileInput` / `_ingestDocFile`). `FileReader` ingests text content (capped at 200k chars). Left: file list with search, size stats, delete button. Right: detail panel with content preview, tag editor (Enter to add), quick-action buttons (Analyze / Generate Report / Ask AI).
- [x] **Data Analyzer tab** — sidebar: data files (CSV/JSON/XLSX). Main pane: auto-parses CSV (comma-split, quote-aware, 200-row cap) or JSON (array / nested `data|items|results`). Stats cards for numeric columns (avg/min/max, up to 4 cols). Inline SVG bar chart or line chart (toggle buttons) for first numeric × first categorical column. Data table preview (50 rows). "Get AI Insights" button prefills chat with truncated content.
- [x] **Report Generator tab** — source document picker (individual file or "All Documents"). 6 template cards: Executive Summary / Data Analysis / Briefing / Risk Assessment / Action Items / Compare Documents. Each card assembles doc content + template prompt and fires `prefill()` → chat. Custom prompt textarea + Generate button. 
- [x] **Live Connectors tab** — 6 connector cards: Confluence (connected if synced), Jira (connected if enabled), REST API (available), Database (planned), Google Sheets (planned), SharePoint (planned). Status badges (Connected / Available / Planned). Vault stats row (file count, Confluence count, total size).

### Session 13 Features (2026-06-18) — Enterprise UX Polish

User asked for the app to "feel more seamless and intuitive, engaging" and selected 6 of 10 proposed enterprise UX ideas to build in-session, plus a My Work rebuild and approvals data seeding from the prior backlog.

#### ⌘K Command Palette (170)
- [x] **`toggleCmdPalette()`** — full-screen overlay with `backdrop-filter:blur`, focuses search input on open, runs initial empty-query search.
- [x] **`_cmdSearch(q)`** — fuzzy-searches 5 categories: Views (15 static nav targets), Team Members (`_activeOrgNodes()`), Jira Issues (`S.atlassian.recentIssues`), Knowledge (`MEM.knowledge`), Saved Prompts (`loadSavedPrompts()`). Results grouped by category with icons.
- [x] **`_cmdExecute(idx)`** — closes palette, executes the matched item's action (setView / prefill / resumeThread / etc.) after a 40ms delay so the close animation doesn't race the action.
- [x] **Global keydown listener** — `Cmd/Ctrl+K` toggles palette from anywhere in the app; `ArrowUp/Down` move selection; `Enter` executes; `Escape` closes.
- [x] **Topbar trigger chip** — `⌘ Search… K` pill added to the topbar next to the model chip.

#### Proactive AI Pulse (171)
- [x] **`_getPulseSignals()`** — returns up to 3 live signals from current state: pending approvals, SLA-at-risk JSM incidents, overdue Jira issues, sprint urgency (days remaining), knowledge item count.
- [x] **`_getPulseSuggestion()`** — synthesizes one proactive suggestion string + ready-to-fire prompt based on whichever signal is most urgent.
- [x] **`renderAIPulse()`** — renders the signals + suggestion chip into `#ai-pulse-strip`.
- [x] **`_dismissPulse()`** — hides the strip and suppresses re-render for 5 minutes (session-only, not persisted).
- [x] **`_reinjectPulse()`** — since `#view-area` innerHTML is fully replaced on every view switch, this removes any stale strip and re-prepends a fresh one as `firstChild` of `#view-area`, then calls `renderAIPulse()`. Triggered via `requestAnimationFrame` from `setView()` so it runs after the DOM update lands.
- [x] **`_startPulseInterval()`** — called from `appInit()`; renders immediately then re-renders every 60s so signals stay current without a manual refresh.

#### Ambient Team Presence (172)
- [x] **`renderPresence()`** — picks 3 nodes from `_activeOrgNodes()` using a deterministic time-bucket seed (`Date.now()/30000`) so all browser tabs would show the same "who's active" snapshot; renders avatar, name, current view, "N min ago", green online dot into `#team-presence` in the sidebar.
- [x] **`_startPresenceInterval()`** — renders immediately on `appInit()`, then rotates the 3 simulated members every 30s.
- [x] **`_PRESENCE_VIEWS_LIST` / `_PRESENCE_TOPICS_LIST`** — constants feeding the "currently viewing X" / "discussing Y" copy.

#### Interactive Sprint Timeline (173)
- [x] **Insights view sprint panel rebuilt** — replaced the static linear progress bar with an inline SVG mini-Gantt: track bar with green completed segment, yellow dashed "NOW" marker at current % complete, one dot per issue colored by status (done=green / in-progress=blue / todo=gray), legend strip, and percentage readout.
- [x] **Click-through** — clicking any issue dot prefills the chat with AI context referencing that specific issue (key, summary, status) and switches to chat view.
- [x] Reads from `sprint.issues[]` (live or `MOCK_SPRINT`) — same `fields.status.statusCategory.key` shape used elsewhere in the Atlassian integration.

#### AI Coaching Moments (174)
- [x] **`_viewsVisited`** — `new Set()`, session-scoped, ensures each view's coaching card fires at most once per session.
- [x] **`_COACHING_TIPS`** — object keyed by view name (`insights`, `approvals`, `orgnet`, `team`, `dashboard`, `docs`) returning `{msg, cta, prompt}` or `null` if that view has no tip yet.
- [x] **`_showCoachingMoment(view)`** — called from `setView()`; if the view hasn't been visited this session, waits 1800ms (lets the view finish rendering/settling) then calls the tip function.
- [x] **`_renderCoachingCard(msg, cta, prompt)`** — floating card appended to `document.body` (so it survives `#view-area` innerHTML replacement), auto-dismisses after 10s with a fade/slide-out animation. CTA button fires `prefill(prompt)` + `setView('chat')`.

#### Micro-interaction Polish (175)
- [x] **CSS keyframes added**: `wb-think-pulse` (routing indicator pulse while model is generating), `wb-coaching-in` / `wb-coaching-out` (coaching card enter/exit), `wb-knowledge-glow` (green glow flash on knowledge capture), `wb-card-in` (staggered fade-up for list items), `wb-slide-out-left` (kanban card removal animation).
- [x] **`_setModelThinking(on)`** — toggles `.routing-thinking` class on `#routing-hint`; wired into `setLoading()` so the routing chip visibly pulses for the duration of every model call.
- [x] **`_flashKnowledgeCapture(cardEl)`** — applies the glow animation to a knowledge card element; intended hook point is `preserveKnowledge()` / `captureFromResponse()`.
- [x] **`_staggerCardsIn(selector, delayMs)`** — applies `wb-card-in` to a list of elements with a 55ms stagger between each; used by the My Work timeline (session 13 rebuild, see below) so each day's cards cascade in rather than popping in all at once.
- [x] **`_apvSlideOut(cardEl, then)`** — slide-out-left animation with callback, used for Kanban card removal/status transitions.

#### My Work — Timeline Hub Rebuild (167)
- [x] **`buildMyWorkHTML()` fully rebuilt** as a two-column "Timeline Hub" (Option A from the original 3-concept pitch), replacing the flat Today/Earlier list.
- [x] **Left sidebar (200px, fixed)** — quick actions (New Conversation / Coach me / Export History), Activity stat block (total interactions, judgments, knowledge items, active projects), Task Mix bars (top 5 task types by frequency, colored, animated width), Policy decisions tally (allow/warn/escalate/block counts), and a Current Focus card (mirrors `S.ctx.focus`, dismissible via `clearFocus()`).
- [x] **Main vertical timeline** — grouped by calendar day (Today / Yesterday / weekday-month-day for older), each group has a sticky date header with item count. Each record renders as a colored dot + connecting line (color keyed by task type: explore=blue, draft=purple, analyze=teal, recommend=amber, act=red, clarify=green, onboarding=indigo) running down the left edge, connected to a card on the right.
- [x] **Cards** — task icon + 2-line-clamped intent text + timestamp header row; badge row (task type, policy decision, model used, ✓ Judged flag, risk flag if non-low, linked project chip); action row (↩ Resume, + Project, ✕ Delete). Hover lifts border color and adds a colored glow matching the task-type color.
- [x] **Bottom panels** (scroll within the timeline column, below the last day group): coaching card placeholder (`#judgment-coaching-card`, same as before), Stale Knowledge alert block (items >90 days, Review→ button), Team Activity block (other profiles' recent FR entries, avatar colored by their task type).
- [x] **Empty state** — centered icon + copy + "Start a conversation" button when there's no FR history at all.
- [x] All existing function names/behavior preserved (`showWorkDetail`, `deleteWorkRecord`, `addToProject`, `resumeThread`, `exportWorkHistory`, `exportKnowledgeBase`, `showJudgmentCoaching`) — this was a pure presentation-layer rebuild, no data-layer changes.

#### Approvals Mock Data (169)
- [x] Verified `seedApprovals()` (added session 6, ~line 4927) already ships 8 rich mock approval records spanning all 4 non-pending Kanban statuses (pending/approved/rejected/changes_requested) across both tenants (general + DOI) and a realistic spread of risk levels, models, and requester roles — satisfies the "populate approvals with mock data" request with no further changes needed.

### Session 14 Features (2026-06-19) — Stability Fixes

Two separate user-reported "stability" complaints, root-caused and fixed independently. Neither was a data-corruption bug — both were the app correctly doing what it was told to do, just not what the user wanted.

#### Atlassian Credential Persistence — Origin Mismatch (176–180)
- [x] **Root cause**: not a logic bug in the existing IDB/localStorage credential-save code (verified correct in two separate sessions) — it's a **storage origin mismatch**. `http://localhost:8765` (the correct launch path via `StartWorkbench.command`) and `file://` (double-clicking the HTML directly) are different storage origins to the browser. IndexedDB and localStorage are scoped per-origin, so credentials saved under one are invisible under the other — this is what made creds "disappear on reboot" whenever the launch method changed.
- [x] **`.atl_creds.json` server-side file store** — added to `WorkbenchProxy.py`. New `CREDS_FILE` constant + `_creds_get()`/`_creds_post()` methods routed through `do_GET`/`do_POST` at `/atl-creds`. Atomic writes (`tmp` file + `os.replace()`), owner-only permissions (`os.chmod(..., 0o600)`). A flat file next to the script has no "origin" — it is the same file no matter how the page was opened, so it is now the durable source of truth; IDB/localStorage remain as fast in-session caches.
- [x] **`loadAtlCredsFromServer()` / `saveAtlCredsToServer()`** — added to `TheWorkbench.html`, wired into `dbInit()` (load, right after the existing IDB/localStorage restore) and `saveKey()` (save, right after the existing localStorage backup write). Both use `AbortController` + 1500ms timeout and fail silently — proxy-unreachable (offline, `file://` with no server running) degrades to the pre-session-14 behavior instead of breaking anything.
- [x] **`#origin-warn-banner`** — loud, dismissible banner injected at the top of `<body>`, fires via an inline script that runs at parse time (not waiting for DOMContentLoaded) when `location.protocol==='file:'`. Tells the user directly that they bypassed the launcher and credentials won't sync to the durable store. Dismissal flag is `sessionStorage`-backed (re-appears next session, intentionally — this is a misconfiguration warning, not a one-time tip).
- [x] **Atlassian modal copy + `_refreshAtlStatusBadge()`** corrected to describe the actual triple-layer persistence (was previously claiming "session-only, never stored").
- [x] **`.gitignore`** — added `.atl_creds.json` so the new local secrets file is never committed.

#### Refresh/Reload "Restart" Feeling — Two Independent Causes (181)
- [x] **Cause 1 — view always reset to dashboard.** `appInit()` previously called `setView('dashboard')` unconditionally on every load, discarding whatever view the user was on before refreshing, plus generating a brand-new thread ID. Fixed: `setView()` now persists the active view to `MEM.settings`/IDB as a `{id:'lastView', value:view}` record on every navigation. `appInit()` now reads that record back (`MEM.settings.find(s=>s.id==='lastView')`) and resumes that view (`setView(resumeView, true)`) instead of hardcoding `'dashboard'`; falls back to `'dashboard'` on first-ever load when no record exists yet.
- [x] **Cause 2 — Session Intelligence Brief had no actual once-per-day gate.** CLAUDE.md had documented this modal as showing "once/day," but the real implementation only checked an explicit on/off toggle (`MEM.settings.find(x=>x.id==='sessionBrief').show`) — there was no date logic at all, so the full-screen greeting modal popped up on *every single refresh*, which is a large part of what made the app feel like it was "restarting." Fixed: `showSessionBrief()` now also checks a `lastShownDate` field (stamped with `new Date().toDateString()` immediately after the modal is shown) and returns early if today's date already matches. The on/off toggle (`updateBriefSetting()`) still works independently and preserves the existing `lastShownDate` when the user flips it.
- [x] Neither fix touches data layer, DB adapter, or IDB schema — both are pure session/view-state behavior corrections.

#### Manual Sync Was Silently Dead Everywhere — Function Name Mismatch (182)
- [x] **Root cause**: the real sync orchestrator is `async function atlassianSync(showFeedback=false)` (line ~7856). Every manual sync trigger in the UI — the dashboard "⟳ Sync" button, the Live Connectors panel's Confluence and Jira connector-card actions, the Org Intelligence "⬡ Sync Now" button, and the ⌘K Command Palette's "Sync Atlassian Data" action — called a function named `syncAtlassian(true)`, which does not exist anywhere in the file (confirmed via grep). Every one of those 5 call sites threw a silent `ReferenceError` on click; nothing was logged or surfaced to the user. This is the direct explanation for "the active incidents for JSM don't come up consistently": the only sync path that ever actually ran was the automatic one inside `appInit()` (which already correctly calls `atlassianSync(false)`), and that only fires once credentials are present from a prior successful save. Until then, `S.atlassian.jsm` just sits on whatever `appInit()` seeded (`MOCK_JSM`) or whatever the last successful auto-sync happened to return — manual "Sync" controls gave the user the impression they could refresh the data on demand, but did nothing.
- [x] **Fixed all 5 call sites** — `syncAtlassian(` → `atlassianSync(` at the dashboard sync button, both Live Connectors action callbacks, the Org Intelligence sync button, and the Command Palette action. Verified via grep that zero references to the broken name remain.
- [x] **Residual caveat, not yet addressed**: `syncJSM()` classifies incidents by matching `issuetype.name` against `['Incident','Problem','Major Incident','Bug']`. If the shared demo Jira project rarely has issues of those types, a *correctly working* live sync can legitimately return 0 incidents — which will still look "inconsistent" next to the always-rich `MOCK_JSM` fallback. Worth re-checking against the real demo site's actual issue-type distribution now that sync can actually run.

### Session 15 Features (2026-06-19) — Onboarding-on-Refresh, Atlassian Defaults, Silent IDB Failures

User report after session 14's fixes: *"Upon refresh its still a first full restart/onboarding. Atlassian credentials say they are saved but they don't seem to be accessing the data. Plus the Org Intelligence and Rovo AI MCP is unchecked. Those should default checked and on."* Three symptoms, one shared root cause plus one independent bug.

#### Root-cause theory: silently-dead IndexedDB connection (183, 184)
- [x] **Diagnosis**: `idbPut()`/`idbDelete()` no-op (`return Promise.resolve()`) whenever `_db` is null — with no exception, no console output, nothing. If `idbOpen()` fails or never completes for *any* reason (storage permission policy, quota, a corrupted local `workbench_v2` database, browser eviction of an infrequently-visited origin), every write through `DB.put`/`DB.remove` silently does nothing for the rest of the session, while `MEM` (the in-memory cache) keeps working fine and the UI shows success — "credentials say they are saved" because the save flow itself never errors, it just never reaches disk.
- [x] **Why this explains all three symptoms at once**: (a) `profiles` had zero fallback outside IDB, so a dead `_db` means `loadProfiles()` returns `[]` forever, forcing `appInit()` into the onboarding branch on every load — not just "wrong view," genuinely back to onboarding. (b) Atlassian creds *partially* survive via the existing localStorage backup (session 14), so the token/email come back, but `S.atlassian.enabled` does not (see next bug), so the auto-sync condition never fires — "saved" creds that don't drive any data. (c) is the `launchApp()` bug below, which fires every time onboarding is forced (including by symptom a).
- [x] **`_backupProfilesToLocalStorage()`** — new helper. Called from `saveProfile()` and `deleteProfileById()`, writes the full `MEM.profiles` array to `localStorage['wb_profiles_backup']`. Mirrors the resilience pattern already established for Atlassian creds rather than introducing a new one.
- [x] **`dbInit()` profiles self-heal** — after the IDB hydration block, if `MEM.profiles.length===0`, checks the localStorage backup; if it has entries, restores them into `MEM.profiles` *and* re-writes them through `DB.put` so IDB re-seeds itself on the next successful write. A dead-then-recovered IDB connection now repairs itself instead of requiring the user to re-onboard and lose history.
- [x] **`#idb-warn-banner`** — new banner (same visual pattern as the session-14 `#origin-warn-banner`), fires from `appInit()` immediately after `await dbInit()` if `_db` is still null. Previously a broken IndexedDB connection produced zero visible signal — this was the actual reason the bug went undiagnosed for so long. `sessionStorage`-gated dismissal, intentionally re-appears next session (misconfiguration warning, not a one-time tip).
- [x] **Not yet confirmed**: *why* IDB is failing for this user specifically — the banner is the instrument that will answer that next time it happens, rather than continuing to guess. The file://-origin theory (session 14) is weakened but not ruled out by the user's reported "no banner, normal window" — that diagnosis only covers Atlassian creds, never generalized to the whole IDB layer.

#### `launchApp()` never seeded Atlassian/Rovo defaults (183)
- [x] **Root cause, confirmed by direct code read**: the Atlassian/JSM/goals/sprint mock-seeding block — and the lines that force `S.atlassian.enabled=true` — only ever existed inside `appInit()`'s returning-user branch. `launchApp()` (the function that completes onboarding, both first-time and re-onboarding) never ran any of it, so anyone routed through onboarding landed with the `S` object's hardcoded initial defaults: `enabled:false`, `rovoEnabled:false`, empty Jira/JSM panels. This reproduces with certainty independent of the IDB question above — every onboarding completion hit it.
- [x] **`seedAtlassianDemoDefaults()`** — extracted the seeding block out of `appInit()` into its own function. Now also unconditionally sets `S.atlassian.rovoEnabled=true` (new — previously nothing ever defaulted Rovo on) alongside the pre-existing `S.atlassian.enabled=true` (which was already effectively unconditional every load, since `S.atlassian.users` is never IDB-persisted and starts empty every page load — the refactor doesn't change that behavior, just makes it explicit and shared). Auto-sync trigger condition simplified to `S.atlassian.email && S.atlassian.token` since `enabled` is now always true by the time it's checked.
- [x] **Both call sites wired** — `appInit()`'s returning-user branch and `launchApp()` both call `seedAtlassianDemoDefaults()`. Org Intelligence and Rovo AI MCP checkboxes now default checked/on regardless of which path put the user in front of the app.

#### Stale comment fix
- [x] Corrected the `S.atlassian` block comment in the state object definition (was: "session-only, never persisted to IDB" — inaccurate since session 14 at the latest, and arguably always inaccurate). Now describes the actual three-layer persistence (IDB / localStorage / server file).

### Session 16 — RESOLVED (2026-06-19) — root cause was a missing objectStore, not storage durability

**Resolution summary (read this first):** the onboarding-on-refresh bug was a **missing `documents` objectStore**, not a storage-durability or IDB-connection problem. The `documents` store was added to the `onupgradeneeded` creation list (session 12) **without bumping `DB_VER`**. `onupgradeneeded` only runs when the version number increases, so any database already at v3 never created `documents`. On every load, `dbInit()` reads all nine stores in one `Promise.all`; `_db.transaction('documents','readonly')` threw `NotFoundError` synchronously, which **rejected the entire hydration batch**, dropped execution into `dbInit()`'s catch block, and left `MEM.profiles` empty — so `appInit()` took the `profiles.length===0` branch and showed onboarding, even though 9 real profiles were intact in IndexedDB the whole time.

**How it was confirmed (live DevTools probes on the user's machine, not inference):**
- `localStorage` sentinel survived a Cmd+R reload; `wb_profiles_backup` PRESENT; `indexedDB.databases()` listed `workbench_v2` → storage is NOT being wiped. Killed the session-14/15 durability theory outright.
- `indexedDB.open('workbench_v2',3)` → `OPEN OK · stored version=3` → not a `VersionError`, open succeeds.
- Direct probe of the `profiles` store → **9 profiles persisted**, valid `lastActive` timestamps. Data was always there.
- `Array.from(db.objectStoreNames)` → `approvals, fr, knowledge, profiles, projects, settings, tasks, threads` — **`documents` absent.** Confirmed.

**The fix (session 16):**
- **`DB_VER` 3 → 4** (line ~791). Forces `onupgradeneeded` to rerun on existing databases; the `if(!db.objectStoreNames.contains(s))` guard creates only the missing `documents` store and preserves every existing store and all data. Added a `DB_VER history` comment + the rule: *bump `DB_VER` whenever you add a store.*
- **Hardened `idbGetAll()`** — now checks `_db.objectStoreNames.contains(store)` and wraps the transaction in try/catch, so a missing store degrades to `[]` instead of rejecting and cascading the whole `dbInit()` load into a false onboarding. This is the defense-in-depth that makes this class of bug non-fatal in future (`idbPut`/`idbDelete`/`idbClear` were already try/catch-guarded; only the read path was exposed).
- `node --check` passed. Backup saved: `backups/TheWorkbench_2026-06-19_pre-dbver4.html`.

**Lesson for future sessions:** sessions 14 and 15 shipped two patches against guessed durability/connection root causes; neither held because the data was never lost — only unreadable due to one missing store. When "the app forgot everything," verify the data is actually gone (DevTools → IndexedDB) *before* theorizing about why it wasn't saved. This was a read failure, not a write failure.

---

#### Original investigation notes (kept for history — superseded by the resolution above)

**Status as of 2026-06-19: the session-15 fix did NOT hold.** User retested after all of session 15's changes (banner, `_backupProfilesToLocalStorage()`, `seedAtlassianDemoDefaults()` called from `launchApp()`) and reported: *"It fully restarted again from the welcome screen."*

**Diagnostic facts collected, in order — do not re-derive, just read these:**
1. User reloaded via a **normal refresh (Cmd+R)**, not a hard refresh, not closing the window, not double-clicking the HTML file.
2. The **`#idb-warn-banner` did NOT fire.**

**What fact #2 rules out, with certainty:** the banner's only gate is `_db===null` after `dbInit()` resolves. It not firing means `idbOpen()` succeeded — `_db` is a live connection. **The session-15 "silently-dead IDB connection" theory is therefore wrong, or at minimum is not what's happening on this user's machine.** Do not re-ship a fix premised on `_db` being null without new evidence; it's the same root cause guessed twice now.

**What fact #1 argues against:** the obvious next theory — "clear site data when all windows close," a privacy extension that purges storage on window-close, or a fully ephemeral file:// sandbox — would not normally fire on a same-tab Cmd+R. That's a plain reload of an already-open page; IndexedDB/localStorage surviving a same-tab refresh is about as basic a browser guarantee as exists. Something is unusual enough to break even that, which is why this is still open rather than diagnosed.

**Live hypothesis, unconfirmed:** IDB *opens* successfully (no banner) but does not actually retain writes across the reload — i.e. the connection is healthy, the durability isn't. This is a different and harder failure mode than session 15's "dead connection" theory; the existing localStorage-backup fix does not address it, and would only help if localStorage is *more* durable than IDB in whatever this environment is, which is unconfirmed either way.

**Next concrete step — already requested from user, awaiting answer:** asked them to open DevTools (Cmd+Option+I) → Application tab (Chrome/Edge) or Storage tab (Firefox) → IndexedDB → expand `workbench_v2`, and separately check Local Storage for a `wb_profiles_backup` key, immediately after a reproduction of the restart. User had not checked yet as of the last message in this session — **this is the literal next thing to do when this session resumes**, not another code change. Four possible findings and what each would mean:
- **No `workbench_v2` database listed at all** → IDB truly never persists anything for this origin; confirms storage wipe, contradicts the "no banner" finding in a way that needs reconciling (banner logic itself may have a bug — check it didn't silently throw before reaching the `style.display` line).
- **Database exists, `profiles` store empty** → writes aren't landing or are being cleared between loads; durability bug, not connection bug.
- **Database exists with profile data present** → the bug is NOT storage at all — it's in the read path (`loadProfiles()` / `appInit()`'s profile-sort/branch logic) silently failing to find or use data that's actually there. Completely different fix, look at `appInit()`'s `profiles.length>0` branch and the `lastActive` sort first.
- **`wb_profiles_backup` present/absent in localStorage** → tells you independently whether the session-15 backup write path itself even ran once, which also bears on whether the user has been through a full `launchApp()` → reload cycle since the session-15 fix landed, or only ever saw the pre-fix code run once before reloading again.

**Do not propose a fifth persistence patch without one of the four findings above.** Two rounds of code changes have shipped against guessed root causes and neither held up against the user's actual environment.

---

### Session 17 (2026-06-19) — JSM dashboard panel intermittently shows as empty ("every other time it fails to load")

User report, distinct from the open persistence bug above: *"I'm still getting missing data on the JSM service management dashboard section. Every other time it fails to load."* Root-caused and fixed — does not touch the persistence/IDB investigation (#185), which remains open and blocked on user-side DevTools data.

#### Root cause: a "successful" live sync can legitimately return zero issues, and nothing stopped that from overwriting a rich mock fallback with an empty-looking panel (186)
- [x] **`syncJSM()` traced end to end** — confirmed it always returns one of two complete, well-formed shapes (full live `{...,source:'live'}` or full `{...MOCK_JSM,source:'mock'}`); the function's own try/catch can't produce a malformed object, and `S.atlassian.jsm` has exactly two assignment sites (seed-default, post-sync overwrite), neither of which sets it to null. This ruled out a crash or a stale-null race as the cause.
- [x] **The actual gap**: `syncJSM()` only fell back to mock when `serviceDesks.length===0` (no JSM project found). If service desks exist but the JQL search (`status != Done`) legitimately returns 0 open issues — a stale/inactive demo JSM project, or every open issue's `issuetype.name` failing the `INCIDENT_TYPES` match — the function returned a fully-valid `source:'live'` object with empty `incidents`/`openRequests` arrays and `queueSummary` entries all zeroed out. No exception, no fallback trigger — a real "0 results" sync looks identical in code terms to a real "247 results" sync. The dashboard panel renders fine either way; it's just empty in the first case, which the user experiences as "missing data" / "fails to load" even though nothing actually broke.
- [x] **Fix in `syncJSM()`** — added `if(totalOpen===0) return {...MOCK_JSM,source:'mock'};` right after computing `totalOpen`, before the SLA health calc. A live sync with zero real signal now degrades to the same rich mock fallback as a sync that found no service desks at all, instead of presenting an empty "Live" panel that reads as broken.
- [x] **Compounding bug found in `atlassianSync()`'s re-render logic** — its success path only called `showOrgNet()` (gated on `S.currentView==='orgnet'`) and its `finally` block only called `showAtlassianView()` (gated on `S.currentView==='atlassian'`). **Neither path ever re-rendered the dashboard.** A sync completing while the user sits on the dashboard left the panel showing whatever was rendered at last `showDashboard()` call — stale pre-sync data, or the initial mock seed — until some unrelated action (toggling a setting, navigating away and back) forced a fresh render. Combined with the empty-results bug above, this produces exactly the alternating pattern reported: a fresh page load shows the rich mock seed immediately; if a background sync later completes with a genuinely empty result and the user happens to navigate away and back before this fix, the panel would then flip to showing that empty live data on the next render — "every other time."
- [x] **Fix** — added `if(S.currentView==='dashboard') showDashboard();` immediately after the existing `if(S.currentView==='orgnet') showOrgNet();` line in `atlassianSync()`'s success path (same view-gated pattern, just extended to the dashboard).
- [x] `node --check` passed. Backup saved: `backups/TheWorkbench_2026-06-19_pre-jsm-fix.html`.
- [x] **Not yet re-verified**: whether the demo Jira site's real issue-type distribution ever produces a *non-empty* live result that's still sparse (e.g. 1-2 issues) rather than fully empty — that case still surfaces as genuine live data under the new fix (correctly), but would still look thin next to `MOCK_JSM`'s deliberately rich fixture. Only the fully-empty case is now caught.

---

### Session 18 (2026-06-19) — Prompt Coach

User request: guide users on prompting quality and token usage before a request is sent — push back on vague/expensive prompts, show how heavy a sub-par prompt will be, and offer a way to tighten it before sending. Approved from a mockup (`prompt_coach_mockups`) with four parts: live tier/chip meter, expandable coaching panel, rare hard-stop interrupt for extreme cases, and session stat tracking. Built as specified — no design changes during implementation.

#### Design constraint that shaped the build
- [x] **No LLM call for the "tightened" rewrite.** A synchronous heuristic can score a prompt and list its problems, but it cannot honestly *rewrite* it without a model call, and the codebase's hot-path rule (no async/awaits in per-keystroke logic, same constraint documented for `buildProfileContext()`) rules that out anyway. Resolution: the coaching panel asks two short fill-in-the-blank questions ("what's this for" / "any constraint") and appends the user's own literal answers to their prompt — mirrors the existing `jiraCreateModal(prefillTitle)` precedent of pre-filling from real context rather than fabricating content.

#### What was built (188)
- [x] **`S.promptCoach`** state field — `{enabled:true, tightenedCount:0, tokensSaved:0}`, declared next to `dashAtlassian`. Restored in `dbInit()` from `settings` store (`id:'promptCoach'`), same pattern as the Jira dashboard toggle.
- [x] **`analyzePromptQuality(prompt)`** — pure synchronous heuristic. Reuses `classifyTask()` for task type; estimates pre-send token cost via a `COACH_TIER_MULT` (tokens-per-word multiplier by task type) + fixed overhead, then maps onto the existing `TIERS` array (XS–XXL) for a consistent meter with `estimateTier()`. Builds a deterministic `issues[]` list: too short, vague verb with no concrete subject, missing format/length cue, missing audience cue (draft/recommend tasks), unbounded scope phrase ("everything"/"complete"/etc.) without supporting detail. Returns `{task, wc, estTokens, tier, issues, vague, extreme}` — `vague` (≥2 issues) drives the coaching chip/panel, `extreme` (≤4 words + scope phrase) drives the hard stop.
- [x] **`onChatInputChange()`** — wired via `oninput` on `#chat-input` (alongside the existing `onkeydown="handleKey(event)"`); debounced 220ms (`_coachTimer`) before calling `renderPromptCoach()`, so the meter doesn't recompute on every keystroke.
- [x] **`renderPromptCoach(promptVal)`** — renders into the new `#prompt-coach-strip` div (sits between `#attachment-area` and the prompt-library panel in `#input-zone`): tier dots + `~N tokens · tier label`, plus either an amber "⚠ Could be tighter" chip (vague/extreme) or a green "✓ Clear prompt" chip. Renders the expanded panel inline when `_coachPanelOpen` is true.
- [x] **`buildCoachPanel(prompt,q)` / `togglePromptCoachPanel()` / `dismissCoachPanel()`** — issues list + the two-field micro-form (`#coach-field-purpose`, `#coach-field-scope`) + action buttons ("Tighten prompt" / "Send as-is" / dismiss link).
- [x] **`applyTightenedPrompt()`** — appends the user's micro-form answers as literal sentences onto the existing prompt text in `#chat-input`; increments `S.promptCoach.tightenedCount` and a directional `tokensSaved` estimate (15% of pre-tighten estimated tokens — a signal, not a measured savings, since the actual model hasn't run yet); persists via `DB.put('settings',{id:'promptCoach',...})`.
- [x] **`showPromptCoachHardStop(prompt)` / `closeCoachHardStop()` / `coachHardStopOverride()`** — dynamically-appended full-screen overlay (`.coach-hardstop-overlay`/`.coach-hardstop-modal`, same modal visual language as the Keys modal) for `extreme` prompts only. "Narrow it down" closes the overlay and refocuses the textarea with the original text intact (never cleared). "Send full request anyway" sets a one-time `S._coachBypass=true` and re-calls `sendMessage()`.
- [x] **`sendMessage(text)` wired** — hard-stop check inserted immediately after the `prompt` is read and before `inp.value=''`/`addMessage('user',prompt)`, so an intercepted extreme prompt is never cleared from the input and never appears in the conversation. `S._coachBypass` is consumed (reset to `false`) on the very next call so the bypass is strictly one-shot.
- [x] **Settings → SESSION INTELLIGENCE card** — new "Prompt Coach" toggle row (after the Jira Intelligence toggle), same checkbox pattern as `dashAtlassian`. Shows a small session-stat line ("This session: N tightened · ~M tokens saved") once `tightenedCount>0`.
- [x] New CSS block (`.coach-strip-row`, `.coach-dots`/`.coach-dot`, `.coach-chip`/`.coach-chip-warn`/`.coach-chip-ok`, `.coach-panel`, `.coach-issues`, `.coach-fields`, `.coach-actions`, `.coach-link`, `.coach-hardstop-overlay`/`.coach-hardstop-modal`) added near the existing `.res-tier` resource-tier color ramp, reusing `var(--ac)`/`var(--yl)`/`var(--gn)`/`var(--rd)`/`var(--s1)`-`var(--s3)`/`var(--t2)`/`var(--t3)`/`var(--bd)` — no new colors introduced.
- [x] `node --check` passed. Backup saved: `backups/TheWorkbench_2026-06-19_pre-promptcoach.html`.
- [x] **Scope note**: this feature only evaluates the user's own typed text and session-local counters — no new credential, network, or persisted-content handling was introduced.

---

### Session 19 (2026-06-19) — Agent Presence Rail ("the bench and harness")

User request: make the existing AI Agents catalog feel like it follows the user around (Chat / My Work / Projects), surface a per-action token cost the way Prompt Coach does for chat prompts, and add a tool selector + recommendation to individual tasks in Projects & Tasks. Explicitly scoped to **pure mock** — no real API integration paths for the new fast-follow tools (Slack/ServiceNow/Salesforce), per user decision when asked. Atlassian remains the one real (mock-backed but always-on) lead integration; everything else is honestly labeled fast-follow/demo or planned.

#### Design mocks reviewed before build
- [x] Walked through 4 concepts via `mcp__visualize`: agent presence rail, pre-flight cost assessment on agent actions, Projects/Tasks tool selector + recommendation, and an expanded fast-follow connector strip. User approved all four, in dependency order, pure-mock-only — then asked to merge concept 1's compact rail look with concept 2's per-action token numbers rather than keeping them as separate UI elements. Built as the merged version below.

#### What was built (195)
- [x] **`AI_AGENTS` gained two entries** — `atlassian` (Rovo; `status:'active'`, since `S.atlassian.enabled` is always true in this build per session 15's `seedAtlassianDemoDefaults()`) and `slack` (`status:'available'`). Both carry real `keywords[]` so they participate in the existing `_scoreAgent()` matching used by the AI Agents view's route-by-task search and the new task-recommendation engine.
- [x] **`RAIL_AGENTS`** — a small, independent, presentation-layer list (not reusing the `active/available/configure` enum from `AI_AGENTS`, to avoid changing the already-working Zone Orbital's color logic). Each entry has a `tier` (`lead`/`fastfollow`/`planned`) and an `actions[]` list with an authored `tokens` constant per action — these are hand-set numbers, not computed from live input, same caveat as `S.promptCoach.tokensSaved`. Atlassian is `lead`; Slack/ServiceNow/Salesforce are `fastfollow`; GitHub is `planned` (empty actions).
- [x] **`renderAgentRail(containerId)` / `railChipHtml()` / `toggleRailAgent()` / `railActionsHtml()` / `runRailAction()`** — the rail itself. Collapsed: a row of chips (name, action count, status dot colored by tier). Expanded (click a chip): each action shows its own token/tier badge inline (reuses the existing `.res-xs`–`.res-xxl` color classes via `_tierForTokens()`), merging concepts 1 and 2 per the user's follow-up direction. Clicking an action calls `runRailAction()`, which hands off to the existing chat pipeline (`prefill()` + `setView('chat')`) rather than building a parallel mock-response system — Policy Brain, Prompt Coach, and FR logging all still apply to whatever the rail kicks off.
- [x] **Wired into three call sites** — a static `#agent-rail-chat` placeholder in `#chat-area` (rendered from `setView()`'s chat branch), and `#agent-rail-mywork` / `#agent-rail-projects` placeholders inside `buildMyWorkHTML()`'s sidebar and both `buildProjectsHTML()` (list) and `buildProjectDetailHTML()` (detail) headers, rendered from `renderViewArea()` right after each view's `innerHTML` is set — same post-injection-render pattern already established for `initTWGGraph()` and `_reinjectPulse()`.
- [x] **Projects & Tasks tool selector + recommendation** — `_recommendToolsForTask(t)` runs the task's name/desc/type through the existing `_scoreAgent()` keyword matcher against all of `AI_AGENTS` and returns the top 2 non-`claude` matches. Each task card now shows 4 selectable tool chips (Atlassian/Slack/ServiceNow/Salesforce, toggled via `toggleTaskTool(taskId, toolId)`, persisted as `task.tools[]` — no `DB_VER` bump needed, it's a plain field on an existing store) plus a `★ Suggested:` line for any recommended tool not already selected.
- [x] **Documents → Live Connectors tab** — added Slack/ServiceNow/Salesforce as three new cards with a new `demo` status tier (amber "◐ Fast-follow demo" badge, "→ Try demo" button), distinct from `available` (real connect path exists, just not configured) and `planned` (nothing exists yet). Their action hands off to `prefill()`+`setView('chat')`, consistent with the rail.
- [x] `node --check` passed. Backup saved: `backups/TheWorkbench_2026-06-19_pre-agentharness.html`.
- [x] **Scope note, repeated for emphasis**: Slack/ServiceNow/Salesforce have zero real fetch paths anywhere in this feature — no new credential storage, no new network calls, no new `.gitignore` surface. If a future session is asked to make these "real" (matching Jira's `atlassianFetch()` pattern), that is a materially different, larger task than what shipped here.

#### AI by Project — My Work sidebar card (196)
- [x] **`_mockAgentsForProject(projId)`** — deterministic hash of the project id picks 1-3 fast-follow agents plus the always-included Atlassian lead (2-4 total). Same project always renders the same mock mix across repaints rather than reshuffling.
- [x] **`_projectAgentMix(proj, tasks)`** — aggregates the real `task.tools[]` selections (from session 19's Projects & Tasks selector) across a project's tasks; falls back to `_mockAgentsForProject()` only when no task on that project has any tools selected yet. Returns `{ids, mock}` so the UI can label which projects are showing placeholder data.
- [x] **My Work sidebar — "AI by Project" card** — new card between Policy and Focus, listing up to 5 non-done projects with a small icon-strip (reuses each agent's existing `AI_AGENTS[].logo` SVG at 18px, not a new icon set) per project. Clicking a row jumps to that project in Projects & Tasks. A footnote appears only when at least one row is showing mock data.

---

### Session 20 (2026-06-19) — "Not seeing the new tiles" was a caching bug, not a code bug

User reported the Agent Presence Rail / AI by Project tiles weren't appearing on My Work and Projects after a normal browser refresh (Cmd+R), launched via `StartWorkbench.command` (`http://localhost:8765`).

#### Root cause: `WorkbenchProxy.py` never told the browser not to cache (197)
- [x] **Verified the shipped code first, before touching anything** — extracted the live script, loaded it in `jsdom`, called `setView('mywork')` and `setView('projects')` directly, and confirmed `#agent-rail-mywork` / `#agent-rail-projects` populate correctly with all five rail chips. The feature code was never the problem.
- [x] **Root cause**: `http.server.SimpleHTTPRequestHandler` (which `WorkbenchProxy.py` subclasses for static file serving) sends `Last-Modified` but no `Cache-Control` header. With no explicit cache directive, browsers apply heuristic caching, and a plain refresh can be served from the browser's disk cache without ever hitting the Python process — every prior edit session would have looked unchanged until a hard-refresh forced revalidation. This is a different, more mundane mechanism than the session 14 origin-mismatch theory, but the same family of bug: code is correct, the browser's cache is stale.
- [x] **Fix** — added `end_headers()` override in `WorkbenchHandler` that sends `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache` on every response. `end_headers()` runs for static files and the proxy/creds endpoints alike, so this is a single, total fix rather than a per-route patch. Verified with a real `curl -I` against a locally started instance of the server — headers confirmed present.
- [x] **Action required from the user**: this only takes effect on the *next* server start — quit and relaunch via `StartWorkbench.command`, then a normal refresh will reliably pick up future edits.

#### Rail chips were missing their agent icons (198)
- [x] User screenshot showed the rail rendering correctly (tiles, counts, tier dots all present) but with no per-agent icon — just a colored dot. Root cause: `railChipHtml(a)` only ever rendered the tier dot; it never looked up the matching `AI_AGENTS[].logo` SVG the way the "AI by Project" card already does. Not a caching or rendering bug — the icon lookup was simply never written for this element.
- [x] **Fix** — `railChipHtml(a)` now finds the matching `AI_AGENTS` entry by id and renders its existing `logo` SVG in a new 16px `.rail-chip-icon` wrapper, ahead of the name/count/dot. Verified via the same `jsdom` harness from session 20 — the rendered chip markup now contains the actual `<svg>` for Rovo (and the rest).

#### Per-project icons moved onto the project list cards themselves (199)
- [x] User clarified the request: not just a My Work sidebar summary, but each `.pcard` in the Projects & Tasks **list view** (`buildProjectsHTML()`) should show its own icon strip, at the right end of the existing bottom meta row (after the tenant badge, alongside the progress bar and task count).
- [x] **Fix** — added a small icon-strip block to the project card's bottom row, reusing `_projectAgentMix(p, tasks)` (already built for the My Work card, session 19) and `AI_AGENTS[].logo`. No new helper functions needed — this was a presentation-only addition at a second call site for existing logic.
- [x] Verified via `jsdom` with two seeded scenarios: a task with empty `tools[]` (renders the deterministic mock mix, hover title says "representative, no tools set on tasks yet") and a task with `tools:['einstein','servicenow']` (renders exactly those two icons, titles "Salesforce"/"ServiceNow", no mock caveat). Both confirmed in the actual rendered DOM, not assumed.
- [x] `node --check` passed.

---

## Key Functions Reference

| Function | Purpose |
|---|---|
| `appInit()` | Entry point — loads IDB, routes to onboarding or dashboard |
| `dbInit()` | Opens IDB, hydrates MEM cache |
| `policyEval(prompt, role, tenant)` | Classifies task type + risk, returns policy decision |
| `sendMessage()` | Main message handler — policy → model → response → recs → FR log |
| `buildProfileContext()` | Returns ~300-token profile string for system prompt injection |
| `buildWorkbenchContext()` | Returns session context string (decisions, facts, outputs) |
| `getMockResponse(task, prompt, tenant, role)` | Offline fallback responses |
| `setView(view)` | Switches between chat / dashboard / mywork / projects / orgnet |
| `showOrgNet()` | Renders the Org Intelligence page |
| `initForceGraph()` | Sets up canvas physics simulation |
| `renderOrgTree()` | Builds SVG org tree |
| `renderNodeDetail(node)` | Populates node detail panel |
| `captureFromResponse()` | Auto-extracts institutional knowledge after each AI response |
| `preserveKnowledge()` | Manual 🔖 knowledge capture |
| `retrieveRelevantKnowledge(query, topN)` | RAG-lite: scores + returns top-N knowledge items matching current prompt |
| `extractKeywords(text)` | Strips stop words, returns meaningful tokens for scoring |
| `_scoreKnowledgeItem(queryKws, item)` | Overlap × recency × preserve-boost score for one knowledge item |
| `estTokens(str)` | Rough token estimate (`length/4`) for context budget accounting |
| `buildCtxWithBudget(sections)` | Priority-ordered context assembly with 2000-token ceiling; never drops required sections |
| `trackTopics(prompt)` | Increments topic frequency counts on user profile; persists to IDB; feeds `buildProfileContext()` |
| `synthesizeMemory(profileId)` | Distills last 20 FR entries + projects + knowledge into compact narrative; persists to `profile.memSummary`; triggers after every AI response |
| `launchApp()` | Called at end of onboarding — saves profile, initializes session |
| `confirmWipeAll()` | Clears all IDB + MEM + state, restarts onboarding |
| `estimateTier(prompt, response, prov)` | Returns resource tier (XS–XXL) + token/cost estimates |
| `appendRecs(msgId, task, prompt)` | Appends 3 recommendation chips to a message |
| `appendJiraActions(msgId, content)` | Detects issue keys in content; appends Transition + Comment chips |
| `extractIssueKeys(text)` | Returns unique issue keys from text (filtered to known project prefixes) |
| `updateRoutingHint(task, model, risk)` | Updates routing indicator in input zone |
| `frLog()` / `frLoad()` / `frUpdate()` | Flight Recorder CRUD |
| `atlassianFetch(path)` | Authenticated Jira Cloud REST call (always to S.atlassian.domain) |
| `atlassianSync(showFeedback)` | 10-step sync: users/projects → issues → risk signals → sprint → goals → Confluence → JSM → TWG → goalLinks. (Was mis-called as `syncAtlassian` at 5 UI sites until session 14 — see Session 14 notes.) |
| `syncConfluenceKnowledge()` | Fetches Confluence pages via body.view expansion; ingests into MEM.knowledge with preserved:true |
| `syncJSM()` | Fetches service desks + open issues; classifies incidents vs requests; SLA proxy via priority |
| `computeTeamworkGraph()` | Infers collaboration network from Jira issue assignment overlap; produces nodes/edges/hotspots |
| `linkSprintsToGoals()` | Keyword-matches sprint issues to org goals; returns goalLinks map. Step 10 of atlassianSync. |
| `fetchPersonIssues(name)` | Live JQL lookup for a named person's open issues; called in callRovo() for 'person' intent |
| `buildMergedOrgNodes()` | Returns ORG_NODES + real Atlassian users (deduped) |
| `buildMergedOrgEdges()` | Returns ORG_EDGES + generated edges for Atlassian nodes |
| `toggleAtlassianOrg()` | Toolbar pill handler — toggles layer, prompts for creds if missing |
| `_activeOrgNodes()` / `_activeOrgEdges()` | Always-correct node/edge source — use these, never raw arrays |
| `showDocumentsView()` | 4-tab Documents & Data view: Vault, Data Analyzer, Report Generator, Live Connectors |
| `saveDocument(doc)` / `deleteDocument(id)` | Upsert/remove document records via DB adapter + MEM sync |
| `_ingestDocFile(file)` | FileReader ingestion: reads text content, stamps metadata, saves to IDB, re-renders vault |
| `showApvModal(idx)` | Full detail modal for an approval card — prompt/response/policy/actions |
| `_quickApv(idx, newStatus)` | Quick status change from kanban card action buttons (no modal) |
| `initTWGGraph(canvasId, twgData)` | Bootstraps TWG force graph on canvas: places nodes in ring, runs 360 settle steps, attaches events, starts `_twgLoop()` |
| `_twgStep(alpha, W, H)` | One physics tick: repulsion + edge springs + center gravity + velocity damping |
| `_twgLoop()` | rAF animation loop — calls `_twgStep` + `_twgDraw` each frame |
| `_twgDraw()` | Renders TWG canvas: dot grid, edges (weight badges ≥2), nodes (dept color, hotspot/silo rings, initials, name labels), hover tooltip |
| `destroyCharts()` | Destroys Chart.js instances AND cancels `_twgAnim` rAF loop — call before every view change |
| `buildMyWorkHTML()` | Renders the My Work Timeline Hub — sidebar stats/task-mix/policy panels + vertical day-grouped timeline with colored task-type dots and connector lines |
| `toggleCmdPalette()` | Opens/closes the ⌘K command palette overlay |
| `_cmdSearch(q)` | Fuzzy-searches views, team members, Jira issues, knowledge items, and saved prompts for the command palette |
| `_cmdExecute(idx)` | Runs the action tied to a command palette result by index |
| `renderAIPulse()` / `_reinjectPulse()` / `_startPulseInterval()` | Builds and re-injects the Proactive AI Pulse strip into `#view-area` after every view switch; refreshes every 60s |
| `_getPulseSignals()` / `_getPulseSuggestion()` | Compute the live signals and proactive suggestion shown in the AI Pulse strip |
| `renderPresence()` / `_startPresenceInterval()` | Renders and rotates the Ambient Team Presence sidebar strip every 30s |
| `_showCoachingMoment(view)` / `_renderCoachingCard(...)` | Shows a once-per-session floating AI coaching tip on first visit to a view |
| `_setModelThinking(on)` | Pulses the routing indicator while a model call is in flight |
| `_flashKnowledgeCapture(cardEl)` / `_staggerCardsIn(selector, delayMs)` / `_apvSlideOut(cardEl, then)` | Micro-interaction helpers: knowledge-capture glow, staggered card fade-in, kanban card slide-out |
| `loadAtlCredsFromServer()` / `saveAtlCredsToServer()` | Reads/writes Atlassian creds to the origin-independent server-side file store (`/atl-creds` on `WorkbenchProxy.py`) — the durable source of truth as of session 14; IDB/localStorage remain fast in-session caches |
| `seedAtlassianDemoDefaults()` | Session 15: shared Atlassian/JSM/goals/sprint mock-seed + `enabled`/`rovoEnabled`=true defaults + auto-sync trigger. Called from both `appInit()`'s returning-user branch and `launchApp()` so onboarding and resume behave identically |
| `_backupProfilesToLocalStorage()` | Session 15: writes `MEM.profiles` to `localStorage['wb_profiles_backup']` on every `saveProfile()`/`deleteProfileById()` call — resilience backup so a silently-dead IndexedDB connection doesn't erase profiles on refresh; `dbInit()` restores from it and re-seeds IDB when `MEM.profiles` comes back empty |
| `analyzePromptQuality(prompt)` | Session 18: synchronous prompt-quality heuristic — task type (via `classifyTask`), est. tokens, `TIERS` mapping, deterministic issues list, `vague`/`extreme` flags |
| `onChatInputChange()` / `renderPromptCoach(promptVal)` | Session 18: debounced per-keystroke handler + renderer for the live tier/chip meter in `#prompt-coach-strip` |
| `togglePromptCoachPanel()` / `dismissCoachPanel()` / `buildCoachPanel(prompt,q)` | Session 18: expand/collapse and markup for the coaching panel (issues list + 2-field tighten form) |
| `applyTightenedPrompt()` | Session 18: appends micro-form answers to the prompt text; increments `S.promptCoach.tightenedCount`/`tokensSaved`; persists to `settings` |
| `showPromptCoachHardStop(prompt)` / `closeCoachHardStop()` / `coachHardStopOverride()` | Session 18: full-screen interrupt overlay for `extreme` prompts; override sets one-shot `S._coachBypass` and re-calls `sendMessage()` |
| `isPromptCoachEnabled()` | Session 18: reads `S.promptCoach.enabled` (default true) |
| `RAIL_AGENTS` / `renderAgentRail(containerId)` | Session 19: presentation-layer agent list (lead/fastfollow/planned) + renderer for the Agent Presence Rail; pinned in Chat, My Work, Projects via `#agent-rail-*` placeholders |
| `toggleRailAgent(id)` / `railActionsHtml(agentId)` / `runRailAction(agentId,actionId)` | Session 19: expand/collapse a rail chip to show its actions with inline token/tier cost; running an action hands off to `prefill()`+`setView('chat')` |
| `_tierForTokens(n)` | Session 19: maps a token count onto the existing `TIERS` ladder; shared by the rail's per-action cost badges |
| `_recommendToolsForTask(t)` / `toggleTaskTool(taskId,toolId)` | Session 19: keyword-matches a task against `AI_AGENTS` (via `_scoreAgent()`) for tool recommendations; toggles a tool on/off in `task.tools[]` |
| `_mockAgentsForProject(projId)` / `_projectAgentMix(proj,tasks)` | Session 19: deterministic mock agent mix per project id (fallback) vs. live aggregation of `task.tools[]` across a project's tasks; feeds the My Work "AI by Project" sidebar card |

---

## Mock Data

### Org Network (`ORG_NODES` / `ORG_EDGES`)
22 Nexus Dynamics employees across 8 departments + 2 ghost nodes (departed).
Named people: Jennifer Park (VP Sales), Sarah Chen, Marcus Rodriguez, David Okonkwo (CMO), Mei-Ling Torres (CTO), James Whitfield (CPO), Camille Osei (HR), Robert Tanaka (CFO), plus 14 more.
Ghost nodes: Chris Nguyen (Engineering, departed), Amanda Torres (Sales Ops, departed).

### Company (`COMPANY` object)
Injected into every model system prompt. Contains org name, mission, current goals, and context per tenant.

---

## Cloud Architecture (session 7)

### Deployment Config
Three values in `APP_CONFIG` (now at top of script) control the entire backend target:

```js
mode:     'local'  → 'api'
apiBase:  null     → 'https://api.yourworkbench.com'
tenantId: null     → org tenant ID (injected by SSO)
```

`AUTH.token` is populated by your IdP before `appInit()` runs. Nothing else changes.

### LLM Strategy (cloud)
Self-hosted Ollama on a GPU VPS (RunPod / Vast.ai / AWS G-instance):
- Same Ollama API the app already calls — just a different endpoint URL in `S.ollamaModel`
- Spin up on demand (~$0.20–0.50/hr for Llama 3.1-70B on RunPod)
- Together.ai as cold-start fallback (OpenAI-compatible, same compute ladder)
- OpenAI / Claude remain at top of ladder for capability ceiling
- No Groq

### Supabase Schema (PostgreSQL)
One table per IDB store. `_tenant` column enables row-level security (RLS) per org.

```sql
-- Enable RLS on all tables; JWT claim `tenant` must match _tenant column.

CREATE TABLE profiles (
  id          TEXT PRIMARY KEY,
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  name        TEXT,
  role        TEXT,
  skill       INT,
  goals       JSONB,
  comm_style  TEXT,
  env         TEXT,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE projects (
  id          TEXT PRIMARY KEY,
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  name        TEXT,
  description TEXT,
  status      TEXT,
  owner_id    TEXT REFERENCES profiles(id),
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE tasks (
  id          TEXT PRIMARY KEY,
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  project_id  TEXT REFERENCES projects(id),
  title       TEXT,
  status      TEXT,
  assignee_id TEXT REFERENCES profiles(id),
  due_date    TEXT,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE threads (
  id          TEXT PRIMARY KEY,
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  title       TEXT,
  messages    JSONB,   -- array of {role, content, ts}
  project_id  TEXT,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE fr (
  id          TEXT PRIMARY KEY,
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  ts          TEXT,
  prompt      TEXT,
  response    TEXT,
  task_type   TEXT,
  risk        TEXT,
  policy_dec  TEXT,
  model       TEXT,
  profile_id  TEXT,
  judgment    JSONB,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE knowledge (
  id          TEXT PRIMARY KEY,
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  text        TEXT,
  source      TEXT,
  profile_id  TEXT,
  tags        JSONB,
  preserved   BOOLEAN DEFAULT false,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE approvals (
  id          TEXT PRIMARY KEY,
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  msg_id      TEXT,
  prompt      TEXT,
  response    TEXT,
  risk        TEXT,
  status      TEXT,   -- 'pending' | 'approved' | 'rejected'
  reviewer_id TEXT,
  note        TEXT,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE settings (
  id          TEXT PRIMARY KEY,  -- e.g. 'theme', 'dashAtlassian'
  _tenant     TEXT NOT NULL,
  _updated_at BIGINT,
  _client_id  TEXT,
  value       JSONB
);

-- RLS policies (one pattern, applied to all tables):
-- ALTER TABLE <table> ENABLE ROW LEVEL SECURITY;
-- CREATE POLICY tenant_isolation ON <table>
--   USING ((_tenant = current_setting('app.tenant_id')));
```

### API Surface (Workbench → Clovity OS contract)
Endpoints The Workbench will expose for Clovity OS to consume:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/v1/decisions` | Approved high-risk decisions (FR entries with judgment) |
| `GET` | `/v1/knowledge` | Institutional knowledge items |
| `GET` | `/v1/profiles` | Active user profiles |
| `GET` | `/v1/fr` | Full flight recorder audit trail |
| `POST` | `/v1/directives` | Clovity OS pushes prime directives down to workbenches |
| `GET` | `/v1/approvals` | Pending approval queue |

Directives payload shape (stub — implement when Clovity OS is ready):
```js
{ id, level:'vp'|'director'|'manager', text, goalId, expiresAt }
```
Injected into `buildProfileContext()` as a `PRIME DIRECTIVES` section in the system prompt.

---

## What's Next (Planned)

- [x] **TWG visual graph** — canvas force-directed graph in dashboard TWG panel. Same physics engine as Org Intelligence (`_twgStep`, `_twgLoop`, `_twgDraw`). Nodes colored by dept (`TWG_DEPT_COLOR`), sized by collaborator count. Gold ring = hotspot, red dashed ring = silo risk. Edge weight badges. Hover tooltip, drag nodes, click to query AI. Animation loop stopped by `destroyCharts()` on view change.
- [x] **Confluence search improvement** — dual-pass `syncConfluenceKnowledge()`: date-sorted (10 pages) + keyword-matched (5 pages from top user topics). Deduped, up to 15 total.
- [x] **Export** — `exportWorkHistory()` (Flight Recorder as styled HTML table), `exportKnowledgeBase()` (knowledge items with Confluence links), `exportSessionSnapshot()` (current view as read-only HTML). All use Blob URL download. Buttons in My Work header.
- [x] **AI skill growth tracking** — `skillHistory` array added to profile; appended on every skill level change during onboarding/re-onboarding. Dashboard SKILL PROGRESSION card renders inline SVG sparkline (polyline, gradient stroke, level grid lines, date labels) when ≥2 history entries exist.
- [x] **Backup/share** — `backupWorkbench()` exports full MEM state (profiles, projects, tasks, threads, knowledge, FR) as JSON. `exportSessionSnapshot()` exports current view as self-contained read-only HTML. Both accessible from profile menu (avatar → bottom of dropdown).
- [x] **Approvals Kanban pipeline** — 5-column visual pipeline replacing the list/detail layout. Cards with quick actions, stats bar, full-detail modal.
- [x] **Documents & Data view** — Document Vault (drag-drop upload, tag, preview), Data Analyzer (CSV/JSON parsing, SVG charts, stats), Report Generator (6 AI templates + custom), Live Connectors panel.
- [ ] **Git integration** — auto-backup to local git on major changes
- [ ] **PDF/DOCX export** — export conversation, project, or knowledge to PDF/DOCX
- [ ] **Collaborative session sharing** — share a read-only view of your Workbench state
- [ ] **Document AI Q&A** — multi-turn conversation scoped to a single uploaded document (RAG over vault content)
- [ ] **Scheduled reports** — trigger Report Generator on a cron schedule, results in notification tray

---

## Development Strategy

### Working on large features
1. One feature per session. Start by reading this file.
2. Use the `═══` comment banners already in the code as section dividers — find your target section with grep before editing.
3. Grep before editing. Never guess at line numbers or context.
4. Always run the syntax check after a session: `node --check /tmp/wb_script.js` (see extraction command in session history).
5. Update this file before ending the session.

### Refresh vs. restart (added session 20)
Whether a change needs a browser refresh or a full server restart depends on which file moved:
- **`TheWorkbench.html`** — refresh only. The Python server reads it fresh from disk on every request (no in-process caching), and as of session 20 every response carries `Cache-Control: no-store`, so the browser can't serve a stale copy either. This covers nearly every feature/bugfix session.
- **`WorkbenchProxy.py`** — full restart required (quit + relaunch via `StartWorkbench.command`). Python loads the server script once at process start and does not reload itself; a refresh only reaches what the browser fetches over HTTP, never the code already running in the Python process. This is rare — only proxy routes, the credential file store, or server-level behavior like the caching headers themselves live here.
- If editing `WorkbenchProxy.py` in a session, say so explicitly and tell the user a restart is needed — don't assume they'll infer it.

### Backups
`backups/` folder contains dated snapshots. Create one at the start of any major feature:
```bash
cp TheWorkbench.html backups/TheWorkbench_YYYY-MM-DD.html
```

### Session handoff
When context gets long, Cowork summarizes automatically. That summary + this CLAUDE.md = everything a new session needs. The summary covers what happened; this file covers why and how.

---

## CSS Variables (dark theme)

```
--bg: main background      --s1/s2/s3/s4: surface layers
--tx: primary text         --t2/t3: secondary/tertiary text
--ac: accent (indigo)      --ac2: accent 2 (purple)
--bd: border               --gn: green   --rd: red
--yl: yellow               --or: orange  --bp: blue pill badge
```

Section comment format used throughout:
```js
// ═══════════════════════════════════════════════════════
// SECTION NAME
// ═══════════════════════════════════════════════════════
```
