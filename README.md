# Parley

A team of AI agents that negotiates for you. It researches a fair price, bargains with the other side, never spends past your limit, and waits for your approval.

**[See it live](https://hashirahmad806.github.io/Parley-AI-Agents/)**: the website plays recorded runs of the real agent graph, each labelled with the model that produced it. Negotiating live needs the server, which is not hosted yet.

```text
 Browser    Astro pages + the negotiation room (React, GSAP, Three.js)
    ↕       server-sent events (public data only)
 API        FastAPI: rooms, approval, rewind
    ↕
 Agents     LangGraph: Scout → Negotiator ⇄ Referee ⇄ Opponent → you → scorecard
    ↕
 Brains     scripted test model (free), or Groq or Claude through LangChain
```

**Why it is interesting**

- Code sets each round's price range; a model only picks inside it and never sees your limit.
- Nothing is shown until the Referee passes it.
- Uses LangGraph subgraphs, per-node input schemas, `interrupt()`, checkpoints and rewind.

## Run it

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node 24 (22.23.4 or newer also works). In two terminals:

```powershell
cd apps/api; uv run uvicorn --factory parley.api.app:create_app --port 8000
```

```powershell
cd apps/web; npm install; npm run dev
```

Open http://localhost:4321. No API key is needed: the agents use a free, scripted test model.

### Your own negotiation

Open http://localhost:4321/copilot, paste a listing and your private limit, and pick who is on the other side:

- **An AI, to try it out:** agents do all the talking; you approve the price.
- **A chat link:** send it to the other side. They type there, your agent answers by itself within your limit, and you approve. Their page never receives your limit.
- **Someone elsewhere:** Parley drafts, you send, you paste their reply.

Deals are kept in `apps/api/.parley/deals.db`, so they survive a restart. For messages worth sending, run the server with Groq (below).

### Use Groq (free)

Put `GROQ_API_KEY` (from [console.groq.com/keys](https://console.groq.com/keys)) in `.env`, then start the server with `PARLEY_BRAINS=groq`:

```powershell
cd apps/api; $env:PARLEY_BRAINS='groq'; uv run --env-file ../../.env uvicorn --factory parley.api.app:create_app --port 8000
```

It runs GPT-OSS 120B for the agents and GPT-OSS 20B for the Referee. The free plan allows about 100 requests a day per model, so calls are spaced out.

### Use Claude

Sign in with `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`, then start the server with `PARLEY_BRAINS=claude`. Settings are listed in [.env.example](.env.example); load them with `uv run --env-file ../../.env uvicorn ...`.

The Claude path is tested offline (request shape, privacy, refusals) but has not yet run against the live API. The default model, `claude-opus-5-6`, needs 30-day data retention on the account.

### Save negotiations in Supabase or Postgres (optional)

In your Supabase project, press **Connect**, copy the **Session pooler** connection string and put your database password in it. Add it to `.env` as `DATABASE_URL`, then:

```powershell
cd apps/api; uv run --env-file ../../.env uvicorn --factory parley.api.app:create_app --port 8000 --loop asyncio:SelectorEventLoop
```

The `--loop` part is needed on Windows. The server creates its tables on first start and locks them against Supabase's public API. Each negotiation is one row in `negotiations`. For a local database instead, run `docker compose up -d db`.

To test against a database: set `TEST_DATABASE_URL`, then `uv run pytest`. The tests add a row or two.

## Host the backend on Vercel

Create a second Vercel project from this repository with **Root Directory** `apps/api`. Vercel serves the `app` in `main.py`. Add these environment variables:

| Name | Value |
|---|---|
| `DATABASE_URL` | Supabase **Transaction pooler** string (port 6543) |
| `PARLEY_CORS_ORIGINS` | the website's address, with no `/` at the end |
| `PARLEY_BRAINS` | `scripted` or `groq` |
| `GROQ_API_KEY` | only for `groq` |

Then set `PUBLIC_API_URL` in the website's project to the backend's address and redeploy it.

## Check it

```powershell
cd apps/api; uv run pytest; uv run ruff check; uv run pyright
```

```powershell
cd apps/web; npm test; npm run check; npm run build
```

`npm run types` rebuilds the TypeScript types from the API. `uv run python -m parley.record ../web/src/data/replays.json` re-records the demo runs the website plays without a server (add `PARLEY_BRAINS=groq` or `claude` to record a real model; name scenarios to redo only those).

## Publish it

- **Website:** every push to `main` publishes it to GitHub Pages ([pages.yml](.github/workflows/pages.yml); in the repository settings, set the Pages source to GitHub Actions).
- **Server:** [render.yaml](render.yaml) describes it for Render, which asks for a payment card even on free services. Once it is hosted anywhere, set the repository variable `PUBLIC_API_URL` to its address and publish again.
- **On a portfolio:** `<iframe src="https://hashirahmad806.github.io/Parley-AI-Agents/embed/" title="Parley replay" width="448" height="420" style="border:0;max-width:100%"></iframe>`

## Measure it

```powershell
cd apps/api; uv run python -m parley.evals ../web/src/data/results.json
```

This runs the attack tests (hostile messages and a model built to break the rules), scores the savings, and writes the numbers the website shows. With a Groq key, `uv run --env-file ../../.env python -m parley.evals ../web/src/data/results.json --referee` also tests the real Referee on the claims it has not judged yet.

## Where things are

| Path | What is in it |
|---|---|
| `apps/api/src/parley/domain/` | Negotiation rules in plain Python |
| `apps/api/src/parley/agents/` | What each agent is asked, and its prompt |
| `apps/api/src/parley/graph/` | The LangGraph |
| `apps/api/src/parley/api/` | FastAPI routes and public events |
| `apps/web/src/` | The website |
| `docs/` | Design and decision records |

## Not done yet

The rest of the Referee's claims test, attack tests with real models, a live Claude run, rate limits and a spending cap, a hosted server. See [the design](docs/design/parley-design.md).
