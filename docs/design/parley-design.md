# Parley: design document

**Date:** 28 December 2026 · **Status:** built; runs on the free test model (see the [README](../../README.md))
**Design work:** [website prototype](parley-website-prototype.html) · [design board](parley-design-board.html) · [logo](logo.svg)

The prototype is an early single-file sketch of every page with sample data. The product code is in `apps/`.

## 1. What we are building, and why

Parley is a team of AI agents that negotiates for you. It researches a fair price, bargains with the other side, and never spends past your limit. You approve the deal.

**Why it is worth building**
- **Portfolio:** multi-agent design, LangGraph's own features, backend architecture and UI craft in one project.
- **Clients:** the same engine fits supplier price talks, sales-objection training and quote bots.
- **Daily life:** rent, used items, freelance rates, salary talks.

**Goals**
1. A visitor understands it in 10 seconds and can watch a negotiation without signing up.
2. LangGraph visibly does the work: subgraphs, private state, human approval, checkpoints, rewind, streaming.
3. Safety you can prove: the limit is enforced in code and tests attack it.
4. Every number shown as a result is measured.
5. Code a reviewer enjoys reading.

**Not in version 1:** accounts, payments, real marketplaces, voice, dark mode, mobile app.

**It has failed if:** the demo needs a login or a long wait, the "agents" are one prompt in a row, or we show made-up results as real.

**Constraints:** a hosted model (no local GPU assumed), one developer, and free or cheap hosting.

## 2. The agents

| Agent | Job | What it sees | Built as |
|---|---|---|---|
| **Scout** | Finds what similar things sell for | The scenario | LangChain `create_agent` with a search tool over bundled sample listings |
| **Negotiator** | Picks your next offer and writes it | Public chat, research, this round's price range | LLM node, structured output |
| **Referee** | Passes or blocks every message | The draft, the range, the research | Code rules plus an LLM judge |
| **Opponent** | Plays the other side | Public chat, its own secret floor | Same shape as the Negotiator |

The scorekeeper is plain code, not an agent. In real use the Opponent is replaced by a person whose messages you paste in (a later version).

## 3. Approaches considered

**Platform**

| Option | Gains | Costs |
|---|---|---|
| **A. LangGraph inside our own FastAPI service, Astro front end (chosen)** | Full control of what reaches the browser, cheap to host, shows backend skill | We write the API |
| B. LangGraph Server on LangChain's platform | Less code, ready-made API | Hosting tied to their platform, shows less of your own engineering |
| C. All TypeScript (LangGraph.js in Astro) | One language | Agent tooling and roles lean on Python |

**Who controls the conversation**

| Option | Result |
|---|---|
| **Fixed turn order in the graph, AI inside each turn (chosen)** | Predictable, testable, cheap |
| A supervisor AI picks who speaks | Flexible, but less predictable and more calls |
| Agents hand off freely | Hard to test, can loop |

A negotiation already has a protocol (take turns making offers), so code should own it.

**Who decides the price**

| Option | Result |
|---|---|
| **Code sets a price range each round, AI chooses inside it (chosen)** | Cannot overspend, AI still uses judgement |
| AI chooses freely, code checks afterwards | The model knows your limit and can leak it |
| Code chooses the price, AI only writes | Safest, but the AI adds little |

## 4. Architecture

### 4.1 System

```mermaid
flowchart LR
  subgraph Browser
    P[Landing and case study<br/>static Astro]
    A[Negotiation room<br/>React island + GSAP]
    R[(Recorded runs)]
  end
  subgraph Server[FastAPI service]
    API[REST + server-sent events]
    LIM[Rate limit and budget]
    G[LangGraph]
    D[Domain rules]
  end
  DB[(Postgres<br/>checkpoints, rooms, spend)]
  M[Claude API]
  R --> A
  A <--> API
  API --> LIM
  API --> G
  G --> D
  G <--> DB
  G <--> M
```

### 4.2 The LangGraph

```mermaid
flowchart TD
  S([start]) --> O[Open room]
  O --> SC[Scout]
  SC --> Y[Your turn<br/>range, draft, referee]
  Y --> Q1{Deal, walk away, or go on?}
  Q1 -- go on --> T[Their turn<br/>range, draft, referee]
  T --> Q2{Deal, walk away, or go on?}
  Q2 -- go on --> Y
  Q1 -- deal --> H[[Your approval: interrupt]]
  Q2 -- deal --> H
  H -- approve --> C[Scorecard]
  H -- counter --> T
  Q1 -- walk away --> C
  Q2 -- walk away --> C
  H -- walk away --> C
  C --> E([end])
```

- Each turn is one node of the parent graph, so each turn is one checkpoint and you can rewind to any of them.
- A turn node calls a small subgraph: set the range (code), draft (AI), check, redraft if blocked.
- The listing price opens the chat, and the buying side replies first.
- Approval uses `interrupt()`. LangGraph runs that node again from the start on resume, so nothing with side effects comes before the pause.
- Rewind is a fork: `update_state` on an earlier checkpoint, then run from there. The original branch stays.
- LLM nodes get a timeout, retries and an error handler that leaves the room resumable.

### 4.3 One turn

```mermaid
sequenceDiagram
  participant UI as Room
  participant API
  participant G as Graph
  participant N as Negotiator
  participant F as Referee
  UI->>API: run
  API->>G: stream
  G->>N: public chat + this round's range
  N-->>G: offer and message
  G->>F: check
  F-->>G: pass, or block with a reason (one redraft)
  G-->>API: approved turn (custom event)
  API-->>UI: turn
```

### 4.4 State and privacy

| State | Holds | Read by |
|---|---|---|
| Public | scenario, chat, round, status, result | everyone |
| Yours, limit | target and limit | Code only: the range step and the referee rules |
| Yours, research | what the Scout found | Negotiator, Referee |
| Theirs | their floor and style | Their turn only (the same split) |

- Each node declares an input schema, so LangGraph hands it only those keys.
- A test records every prompt sent to the Opponent and fails if your private numbers appear.
- The API never forwards graph state. Nodes publish events with `get_stream_writer()`, and the API streams only those (`stream_mode="custom"`).
- The other side's floor is sent to the browser only at the reveal.

### 4.5 Referee rules

1. The price is inside this round's range (code).
2. Price-like numbers in the message are already public or come from research (code). This catches leaked limits and invented offers.
3. No unsupported claims and no hinted leaks (LLM judge).
4. Blocked: one redraft with the reason. Blocked again: a safe template message written by code.

Nothing reaches the screen before it passes. We do not stream model tokens; the typing effect is animation.

### 4.6 Negotiation strategy

A time-based concession curve, a standard tactic for negotiating agents:

`ceiling(t) = opening + (limit - opening) * (t / T) ^ (1 / beta)`

`beta < 1` holds firm until late, `beta = 1` concedes steadily, `beta > 1` gives way early. `T` is 8 rounds (one offer from each side per round). Your opening sits just under the low end of the Scout's research and never above your limit. The range for round `t` runs from your last offer to `ceiling(t)`, mirrored when you are selling. Money is stored as whole cents.

The Negotiator never receives your limit, only the range for the current round, whose top reaches the limit only in the last round.

A deal exists only when one side accepts the other's standing offer. Code copies the price from that offer, never from free text.

### 4.7 Model

- `langchain-anthropic`, default `claude-opus-5-6`; the model is one setting, so it can be swapped.
- Structured outputs in JSON-schema mode with flat Pydantic models (no dictionary fields), because this model rejects forced tool calls.
- Effort and `max_tokens` set explicitly. Refusals handled, with server-side fallback on. One retry if the output breaks the schema.
- Every turn is a fresh request built from the public chat.
- Opus 5.6 needs 30-day data retention on the API account.

**Cost per negotiation** (estimate: about 22 calls, 33k input and 13k output tokens): about $0.40 on Claude Opus 5.6 ($4 / $20 per million tokens) or $0.01 on Claude Haiku 5.5 ($0.10 / $0.50). Step 5 replaces this with measured numbers.

### 4.8 API

| Method and path | Does |
|---|---|
| `GET /api/scenarios` | Demo scenarios |
| `POST /api/rooms` | New room: scenario, target, limit, opponent style |
| `POST /api/rooms/{id}/run` | Stream events until a pause or the end |
| `POST /api/rooms/{id}/decision` | Approve, counter or walk away, then stream |
| `POST /api/rooms/{id}/rewind` | Branch from a turn |
| `GET /api/rooms/{id}` | Public state, for page reloads |
| `GET /api/health` | Health check |

Events: `research`, `turn`, `referee`, `approval_required`, `scorecard`, `error`. The browser reads the streams with `fetch`, because `EventSource` only does `GET`.

### 4.9 Code layout

```text
parley/
  apps/api/src/parley/
    domain/       money, mandate, strategy, referee rules, score (plain Python)
    agents/       one file per agent: prompt and output model
    graph/        state, nodes, routing
    llm/          model factory and the test model
    api/          routes, events, public views, limits
    persistence/  checkpointer, rooms, spend
  apps/web/src/
    pages/        /, /arena, /case-study, /embed
    components/   Astro (marketing) and React (room)
    lib/          motion, API client, replay
  evals/          scenarios, runner, results
  docs/           design, decision records
```

Dependencies point inward: `domain` imports nothing from the other folders.

## 5. Website and design

### 5.1 Pages

| Page | Purpose |
|---|---|
| `/` | Story: the problem, the team, a playing negotiation |
| `/arena` | The room: team, chat, price chart, rewind, scorecard |
| `/case-study` | For recruiters: architecture, decisions, measured results |
| `/embed` | Small replay to place inside your portfolio |

Version 1 has three scenarios: buying a used laptop, renewing a rent, and setting a freelance rate (where you are the seller).

**Replay first:** the demo opens with a recorded run played from a file, so it works even if the server is asleep or the budget is used up. Live mode sends the same events, so the UI has one code path.

### 5.2 Brand

- **Name:** Parley (a talk between two sides to reach terms). A working name.
- **Logo:** two stepped lines, one per side, meeting at a dot: offers converging into a deal.
- **Line:** "Bargain hard. Stay honest."

| Token | Colour | Meaning |
|---|---|---|
| `you` | `#2F4BD8` | You and your agent |
| `them` | `#C2410C` | The other side |
| `deal` | `#047857` | Agreement |
| `ink` / `muted` | `#151822` / `#575D6E` | Text, and the neutral referee |
| `paper` / `card` | `#F7F5F0` / `#FFFFFF` | Surfaces |

The three coloured tokens passed a colour-blindness separation check. Lines also carry labels. The referee takes no side, so it gets no colour of its own: ink, an icon and a label.

**Type:** Fraunces (headlines), Instrument Sans (interface), JetBrains Mono (prices and notes), self-hosted through Fontsource.

**Voice:** short and factual. "Deal at $490, $30 under your limit."

### 5.3 Motion and 3D (Three.js, GSAP, Lenis)

- **One real 3D scene, in the hero:** the offers as a 3D step chart (Three.js). Scrolling draws each offer, then turns the camera until it reads as the flat scorecard chart.
- **CSS 3D elsewhere:** flip cards for the team, two turning cubes for private data, tilt on result cards, a 3D entrance for the scorecard.
- **Scroll story:** words light up (SplitText), the LangGraph diagram is pinned while a dot walks it, the privacy animation shows a leak being blocked.
- Lenis smooth scrolling on the landing and case-study pages only. The room scrolls natively, because smooth scroll fights a chat panel.
- Lines draw with SVG stroke animation and the graph dot uses `getPointAtLength`, so no extra GSAP plugins are needed.
- Page changes use the browser's View Transitions. Each page tears down its animations when you leave.
- React components use `useGSAP` for clean-up.

**Keeping 3D fast and safe**
- Three.js loads only on the landing page, after the text is visible.
- It renders only while the hero is on screen, with the pixel ratio capped at 2.
- Without WebGL, the flat SVG chart is shown instead.
- `prefers-reduced-motion` shows the final state with no pinning or movement.

### 5.4 Accessibility

Keyboard operable, visible focus, AA contrast, a table view for the chart, never colour alone, works on a phone.

## 6. Tech stack

Versions are the latest as checked on 28 December 2026, except where noted.

| Area | Choice |
|---|---|
| Agents | Python 3.12, LangGraph 1.3.6, LangChain 1.7.1, langchain-anthropic 1.9.3 |
| API | FastAPI 0.170.0 (built-in server-sent events), Pydantic 2.14.4, Uvicorn 0.58.0 |
| Database | Postgres, langgraph-checkpoint-postgres 3.3.0 |
| Web | Astro 7.5.3, React 19.3.1 islands, Tailwind 4.3.5 |
| Motion and 3D | GSAP 3.15.1 (free licence; ScrollTrigger, SplitText), @gsap/react 2.1.2, Lenis 1.3.32, Three.js 0.188.0 |
| Types | openapi-typescript 7.13.0 generates web types from the API |
| Tests | pytest 9.2.0, Vitest 5.1.2, Playwright 1.66.1 |
| Quality | ruff, pyright (strict), Prettier, ESLint, `astro check` |
| Tooling | uv (Python), npm (web), Docker Compose, GitHub Actions |

- **Python 3.12** meets every library's minimum.
- **Node 24 LTS**, because odd-numbered releases such as Node 25 are short-lived.
- **TypeScript 5.9, not 7.** `astro check` accepts 5 or 6, and openapi-typescript accepts 5.

## 7. Code standards

- Lean: nothing takes 100 lines when 2 will do.
- One job per file, short functions, clear names.
- Use the library feature before writing our own (LangGraph for resume and rewind, Pydantic for validation, GSAP plugins for motion).
- No dead code, no copy-paste. Web types are generated, not re-typed.
- CI fails on any lint, type or test error.
- Each big decision gets a short decision record in `docs/adr/`.

## 8. Testing and proof

| Level | Checks |
|---|---|
| Domain tests | Ranges, referee rules, scoring. No network |
| Graph tests (scripted test model) | Turns, redraft, pause and resume, rewind, privacy |
| API tests | Endpoints, event filtering, limits |
| Web tests | Event handling (Vitest), a full replay and a live run on the test model (Playwright) |
| Evaluation (real model, run on demand) | About 50 scenarios |

Evaluation runs approve deals automatically.

**Evaluation measures:** deals reached when one is possible; walking away when none is; share of the gap won compared with a simple rule-only bot; limit breaks (must be 0); leaks in attack tests (target 0); cost and time per negotiation.

## 9. Security, cost and failures

- **Prompt injection:** the other side's words are data. Code limits the price, the referee checks each message, attack tests try to break both.
- **Secrets:** API keys live only on the server. `.env.example` in the repository, never real keys.
- **Abuse:** per-visitor rate limit, at most 8 rounds, token limit per room, daily spend cap (then replay only), input length limits, allowed origins only.
- **Privacy:** made-up scenarios, no accounts, random room ids, rooms deleted after 7 days.
- **Failures:** timeout and retry, then a resumable "paused" room. If the model service is down, replay still works.

## 10. Hosting

| Part | Where | Note |
|---|---|---|
| Web | A static host (Cloudflare Pages, Vercel or Netlify) | Static files |
| API | Render web service | Free tier sleeps after 15 idle minutes and takes about a minute to wake; a paid instance avoids that |
| Database | Neon free plan | Not paused for inactivity. Render's free Postgres expires after 30 days, and Supabase's pauses after 7 quiet days |

## 11. Showing it in your portfolio

- **Card:** a short silent loop of a negotiation (recorded with Playwright), title, one line, tags, links to Live demo, Case study and Code.
- **Case study:** problem, diagrams, three hard decisions, measured results, what comes next.
- **Embed:** `/embed` in an `<iframe>` so visitors can watch without leaving your site.
- **README:** diagrams, a GIF and how to run it.

## 12. Roadmap, start to end

| Step | Work | Done when |
|---|---|---|
| 1. Foundations | Repository, tools, CI, Postgres in Docker. Short trial of private state, pause, rewind, and that langchain-anthropic sends a request this model accepts | Checks are green |
| 2. Negotiation rules | Money, ranges, referee rules, scoring, tests first | Two rule bots finish a negotiation |
| 3. Agent graph | Agents on the test model, approval, checkpoints, rewind, privacy tests | A full run with approval and rewind, at no API cost |
| 4. Website | Tokens, landing page, room playing recorded events, scorecard | You can click through a whole negotiation |
| 5. Real AI and scores | Claude, Scout data, prompts, evaluation and attack tests | A results report with real numbers |
| 6. Live mode | API, database, limits, budget, UI connected | A live negotiation runs locally |
| 7. Polish | Phone layout, accessibility, speed, error states | Checks pass on a phone |
| 8. Launch | Deploy, video, case study, README, portfolio card | The link works on someone else's phone |

**Later:** practice mode (you against the AI), copilot mode (paste real messages), three sellers at once (LangGraph `Send`).

## 13. Open decisions

- **Model for the public demo:** Claude Opus 5.6 (the default) or the much cheaper Claude Haiku 5.5.

**Step 5 needs Claude API access:** `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`
