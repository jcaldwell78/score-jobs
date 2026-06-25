# Kickoff prompt for Claude Code

Drop `CLAUDE.md` and `score_jobs.py` into your project root, open Claude Code in
that directory, and paste the prompt below to start. Claude Code auto-loads
CLAUDE.md, so it'll already have the full context — this just sets the first task.

---

I'm continuing a freelance-ops toolkit. Read CLAUDE.md for full context — it has
the strategy, current state, and roadmap. `score_jobs.py` is the working
job-selection engine.

Before writing code, do three things:
1. Read score_jobs.py and confirm you understand the two-stage
   filter-then-score design and where the tunable config lives.
2. Propose a concrete plan for roadmap item #1 (the data ingestion adapter) —
   including which data source you'd start with and why, and how you'd map it
   into the `Job` dataclass. Flag the ToS guardrail (rank/discover only, never
   auto-submit proposals).
3. Wait for my sign-off on the plan before building.

Keep me in the loop at decision points. Explain tradeoffs rather than just
emitting code. Add tests as you go.
