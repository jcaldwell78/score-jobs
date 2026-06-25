# Project: Upwork freelance-ops toolkit

## What this is
A personal toolkit for an experienced software engineer running freelancing as
a side income stream (with a path to going independent later). The unifying
strategy: the human (the owner) stays in the loop on judgment, direction,
tuning, and tool-authoring; AI is a force multiplier for execution. Each tool
built here should be **reusable** so every contract is cheaper to deliver than
the last. The toolkit itself is the compounding asset; contracts fund and
battle-test it.

## Operating model (read before making product decisions)
- Optimize for **(win probability) x (value)**, net of effort — not volume.
- Prefer **fixed-price / value-based** framing over hourly: AI compresses
  delivery time, and fixed-price lets the owner keep that upside.
- The owner's defensible value is: requirements decomposition, architecture &
  taste, last-mile integration/debugging, and accountability. Build tools that
  amplify those, not tools that replace the owner's judgment.
- Keep a human review gate on anything generated. Test-first / test-alongside
  so generated code is written against a verifiable spec. "The AI wrote it" is
  not a defense to a client.

## Current state
- `score_jobs.py` exists and works: a two-stage job-selection engine.
  - Stage 1 HARD FILTERS (disqualifiers): payment verified, rate/budget floor,
    proposal saturation, job age, client track record.
  - Stage 2 SOFT SCORING (0..1 each, weighted): fit, competition, client,
    value, freshness -> composite TOTAL, ranked.
  - Config lives at the top (MY_SKILLS, ANTI_SKILLS, HARD_FILTERS, WEIGHTS).
    **The rubric is the product** — tuning happens there.
  - Run `python3 score_jobs.py` to see the demo on 3 sample jobs.

## Roadmap (suggested order — confirm with owner before large work)
1. **Data ingestion adapter.** Map a real job-data source into the `Job`
   dataclass. Options: Upwork's official GraphQL API (OAuth2; client/agency
   oriented, awkward for solo job-hunting) or a third-party pull. IMPORTANT:
   automate *discovery and ranking only*. Do NOT automate proposal submission —
   it violates Upwork ToS and risks the account. Human applies by hand.
2. **Tests.** Add pytest coverage for hard_filter edge cases and each score_*
   function (missing fields must degrade gracefully to neutral/conservative).
3. **Calibration loop.** Add a place to log actual outcomes (applied / replied /
   won) per job id, then a script to correlate outcomes vs scores and suggest
   reweighting. This is how the rubric improves over time.
4. **Skill/tool scaffold.** A template structure for capturing stack-specific
   reusable patterns (project scaffolds, prompt/skill libraries, eval checks)
   so each contract feeds the next. This is the highest-leverage future asset
   and a candidate to productize for other freelancers later.

## Constraints & guardrails
- Respect client IP/confidentiality: never paste proprietary client code or
  data into third-party tools without checking data handling.
- No scraping logic that a public product would depend on; personal filtering
  only, mindful of source ToS.
- Keep dependencies light unless there's a clear reason. Current module is
  stdlib-only and should stay easy to run anywhere.

## How the owner wants to work
Direct, tune, author tools, stay in the loop. Propose a plan and check in at
decision points rather than building large pieces unattended. Explain tradeoffs;
don't just emit code.
