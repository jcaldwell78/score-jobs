"""
Upwork job selection engine.

Goal: turn a raw list of scraped/pulled job postings into a small, ranked
shortlist worth your limited evening hours — optimizing for
(win probability) x (value to you), net of effort.

Design notes
------------
1. HARD FILTERS run first. These are non-negotiable disqualifiers. A job that
   trips any of them is dropped before scoring — no amount of "good fit"
   rescues a client who won't pay.
2. SOFT SCORING runs on survivors. Each dimension returns 0..1, then a weighted
   sum produces a single comparable score. Tune the WEIGHTS to your reality.
3. Everything is config-driven at the top. The rubric IS the product — spend
   your tuning time here, not in the plumbing.

The job dict shape below matches the public fields you can get from Upwork's
own GraphQL search or a third-party pull. Missing fields degrade gracefully
(treated as "unknown" -> conservative).
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
import math

# ----------------------------------------------------------------------------
# CONFIG — this is where you live. Edit to taste.
# ----------------------------------------------------------------------------

# Your skills, weighted by how strongly they signal a high-fit, high-rate job.
# Higher weight = jobs needing this are more "you". Keys are matched
# case-insensitively against the job's skills list + title + description.
MY_SKILLS: dict[str, float] = {
    "python": 1.0,
    "fastapi": 1.0,
    "postgres": 0.8,
    "llm": 1.0,
    "rag": 1.0,
    "react": 0.6,
    "typescript": 0.6,
    "aws": 0.7,
    "data pipeline": 0.8,
}

# Skills/terms that signal a job you do NOT want — drags the fit score down.
ANTI_SKILLS = {"wordpress", "php", "shopify theme", "data entry", "virtual assistant"}

HARD_FILTERS = {
    "require_payment_verified": True,   # drop unverified-payment clients
    "min_hourly_rate": 45,              # USD/hr floor for hourly jobs
    "min_fixed_budget": 400,            # USD floor for fixed-price jobs
    "max_existing_proposals": 20,       # saturation cutoff
    "max_job_age_hours": 72,            # stale posts convert poorly
    "require_client_history_or_spend": True,  # drop $0-spent AND 0-hire clients
}

# Red-flag phrases in the description that usually mean pain. Tune freely.
RED_FLAG_PHRASES = [
    "long term" and "low budget",  # placeholder; real list below
]
RED_FLAGS = [
    "lowest bid", "rockstar", "ninja", "simple quick job", "should take an hour",
    "unlimited revisions", "ongoing for the right price", "test task unpaid",
    "milestone after delivery", "we are a startup with equity",
]

# Weights for the soft score. Must sum to ~1.0 for interpretability.
WEIGHTS = {
    "fit":         0.34,  # does this match what you're great at
    "competition": 0.18,  # fewer bidders + early = higher win odds
    "client":      0.20,  # do they pay well, hire often, stick around
    "value":       0.20,  # budget/rate ceiling and repeat potential
    "freshness":   0.08,  # apply-early bonus
}

# ----------------------------------------------------------------------------
# Job model
# ----------------------------------------------------------------------------

@dataclass
class Job:
    id: str
    title: str = ""
    description: str = ""
    skills: list[str] = field(default_factory=list)
    is_hourly: bool = True
    hourly_min: float | None = None
    hourly_max: float | None = None
    fixed_budget: float | None = None
    proposals: int | None = None          # number of bids already in
    posted_at: datetime | None = None     # tz-aware UTC
    connects_cost: int | None = None
    # client signals
    payment_verified: bool = False
    client_total_spent: float = 0.0
    client_hires: int = 0
    client_hire_rate: float | None = None  # 0..1
    client_avg_hourly_paid: float | None = None
    client_rating: float | None = None     # 0..5

    def text_blob(self) -> str:
        return " ".join([self.title, self.description, " ".join(self.skills)]).lower()


# ----------------------------------------------------------------------------
# Hard filters
# ----------------------------------------------------------------------------

def hard_filter(job: Job, now: datetime) -> tuple[bool, list[str]]:
    """Return (passed, reasons_failed)."""
    reasons: list[str] = []
    f = HARD_FILTERS

    if f["require_payment_verified"] and not job.payment_verified:
        reasons.append("payment not verified")

    if job.is_hourly:
        rate = job.hourly_max or job.hourly_min
        if rate is not None and rate < f["min_hourly_rate"]:
            reasons.append(f"rate {rate} < floor {f['min_hourly_rate']}")
    else:
        if job.fixed_budget is not None and job.fixed_budget < f["min_fixed_budget"]:
            reasons.append(f"budget {job.fixed_budget} < floor {f['min_fixed_budget']}")

    if job.proposals is not None and job.proposals > f["max_existing_proposals"]:
        reasons.append(f"{job.proposals} proposals > {f['max_existing_proposals']}")

    if f["max_job_age_hours"] and job.posted_at is not None:
        age_h = (now - job.posted_at).total_seconds() / 3600
        if age_h > f["max_job_age_hours"]:
            reasons.append(f"age {age_h:.0f}h > {f['max_job_age_hours']}h")

    if f["require_client_history_or_spend"]:
        if job.client_total_spent <= 0 and job.client_hires <= 0:
            reasons.append("client has $0 spend and 0 hires")

    return (len(reasons) == 0, reasons)


# ----------------------------------------------------------------------------
# Soft scoring — each returns 0..1
# ----------------------------------------------------------------------------

def score_fit(job: Job) -> float:
    blob = job.text_blob()
    pos = sum(w for skill, w in MY_SKILLS.items() if skill in blob)
    max_pos = sum(sorted(MY_SKILLS.values(), reverse=True)[:4]) or 1  # cap: ~4 hits saturates
    base = min(pos / max_pos, 1.0)
    # anti-skill penalty
    penalty = 0.25 * sum(1 for a in ANTI_SKILLS if a in blob)
    # red-flag penalty
    penalty += 0.15 * sum(1 for r in RED_FLAGS if r in blob)
    return max(0.0, base - penalty)


def score_competition(job: Job) -> float:
    if job.proposals is None:
        return 0.5  # unknown -> neutral
    # 0 bids -> 1.0, decays toward 0 as bids approach the hard cap
    cap = HARD_FILTERS["max_existing_proposals"]
    return max(0.0, 1.0 - (job.proposals / (cap + 1)))


def score_client(job: Job) -> float:
    parts = []
    # spend depth (log-scaled; $10k+ saturates)
    parts.append(min(math.log10(job.client_total_spent + 1) / 4.0, 1.0))
    # hire rate
    if job.client_hire_rate is not None:
        parts.append(job.client_hire_rate)
    # rating
    if job.client_rating is not None:
        parts.append(job.client_rating / 5.0)
    # do they pay decently per hour
    if job.client_avg_hourly_paid is not None:
        parts.append(min(job.client_avg_hourly_paid / 80.0, 1.0))
    return sum(parts) / len(parts) if parts else 0.3


def score_value(job: Job) -> float:
    if job.is_hourly:
        rate = job.hourly_max or job.hourly_min or 0
        # 45 floor -> 0, 150+/hr -> 1
        return min(max((rate - 45) / (150 - 45), 0.0), 1.0)
    else:
        b = job.fixed_budget or 0
        # 400 floor -> 0, 5000+ -> 1 (log-ish via clamp)
        return min(max((b - 400) / (5000 - 400), 0.0), 1.0)


def score_freshness(job: Job, now: datetime) -> float:
    if job.posted_at is None:
        return 0.5
    age_h = (now - job.posted_at).total_seconds() / 3600
    # <2h -> ~1, 24h -> ~0.5, 72h -> ~0
    return max(0.0, 1.0 - age_h / 72.0)


def composite(job: Job, now: datetime) -> dict:
    s = {
        "fit": score_fit(job),
        "competition": score_competition(job),
        "client": score_client(job),
        "value": score_value(job),
        "freshness": score_freshness(job, now),
    }
    total = sum(WEIGHTS[k] * s[k] for k in WEIGHTS)
    s["TOTAL"] = round(total, 4)
    return s


# ----------------------------------------------------------------------------
# Pipeline
# ----------------------------------------------------------------------------

def rank(jobs: list[Job], now: datetime | None = None, top_n: int = 10):
    now = now or datetime.now(timezone.utc)
    survivors = []
    dropped = []
    for j in jobs:
        ok, reasons = hard_filter(j, now)
        if ok:
            survivors.append((j, composite(j, now)))
        else:
            dropped.append((j, reasons))
    survivors.sort(key=lambda t: t[1]["TOTAL"], reverse=True)
    return survivors[:top_n], dropped


# ----------------------------------------------------------------------------
# Demo
# ----------------------------------------------------------------------------

if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    sample = [
        Job(
            id="A", title="RAG pipeline for internal docs (FastAPI + Postgres)",
            description="Need an LLM engineer to cut RAG latency and improve recall. Long-term.",
            skills=["Python", "FastAPI", "RAG", "LLM", "Postgres"],
            is_hourly=True, hourly_min=80, hourly_max=120, proposals=4,
            posted_at=now.replace(hour=max(now.hour-3, 0)),
            payment_verified=True, client_total_spent=42000, client_hires=18,
            client_hire_rate=0.9, client_avg_hourly_paid=85, client_rating=4.9,
        ),
        Job(
            id="B", title="Simple quick WordPress fix - lowest bid wins",
            description="Should take an hour. Unlimited revisions. We are a startup with equity.",
            skills=["WordPress", "PHP"], is_hourly=True, hourly_min=15, hourly_max=20,
            proposals=35, posted_at=now, payment_verified=False,
            client_total_spent=0, client_hires=0,
        ),
        Job(
            id="C", title="Data pipeline on AWS, Python",
            description="Build an ingestion pipeline. Clear scope.",
            skills=["Python", "AWS", "data pipeline"], is_hourly=False,
            fixed_budget=3000, proposals=9, posted_at=now,
            payment_verified=True, client_total_spent=8000, client_hires=6,
            client_hire_rate=0.7, client_rating=4.6,
        ),
    ]

    shortlist, dropped = rank(sample, now=now)
    print("=== SHORTLIST ===")
    for j, s in shortlist:
        print(f"[{s['TOTAL']:.3f}] {j.id}  {j.title[:50]}")
        print(f"        fit={s['fit']:.2f} comp={s['competition']:.2f} "
              f"client={s['client']:.2f} value={s['value']:.2f} fresh={s['freshness']:.2f}")
    print("\n=== DROPPED ===")
    for j, reasons in dropped:
        print(f"  {j.id}  {j.title[:40]}  -> {', '.join(reasons)}")
