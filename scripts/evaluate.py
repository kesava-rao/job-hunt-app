"""How well do the filters and the match score pick out jobs worth applying to?

Input:  eval/jobs_SET.jsonl   100 jobs drawn at random from a real fetch (scripts/sample_jobs.py, git-ignored)
        eval/labels_SET.csv    a relevant / not relevant label for each, made one by one from the posting alone,
                               before any score was computed (rubric in eval/README.md)
Output: eval/results_SET.json and a printed table.

SET is "dev" (used while improving the score) or "test" (held out: labelled after the score was final).

Usage: python scripts/evaluate.py test
"""
import csv
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jobhunt import matcher  # noqa: E402
from jobhunt.demo_profile import DEMO_PROFILE  # noqa: E402
from jobhunt.filters import india_ok, title_ok  # noqa: E402

# The keyword score the first version used (kept here only as a baseline to beat).
OLD_WEIGHTS = {"python": 3, "fastapi": 3, "django": 2, "flask": 2, "backend": 2, "api": 1, "llm": 3, "genai": 3,
               "generative ai": 3, "rag": 3, "langchain": 2, "nlp": 2, "machine learning": 2, "pytorch": 2, "ai": 1,
               "postgres": 2, "sql": 1, "redis": 1, "docker": 1, "aws": 1, "fresher": 3, "entry level": 3,
               "graduate": 2, "0-1": 2, "0-2": 2, "intern": 1}


def old_fit(job):
    text = f"{job['title']} {job['title']} {job.get('description') or ''}".lower()
    return min(sum(w for k, w in OLD_WEIGHTS.items() if re.search(rf"\b{re.escape(k)}\b", text)), 20)


def precision_at(ranked, k):
    return sum(rel for _, rel in ranked[:k]) / min(k, len(ranked))


def average_precision(ranked):
    hits, total = 0, 0.0
    for i, (_, rel) in enumerate(ranked, 1):
        if rel:
            hits += 1
            total += hits / i
    return total / max(1, hits)


def auc(scored):
    """Chance that a random relevant job scores above a random irrelevant one (ties count half)."""
    pos = [s for s, r in scored if r]
    neg = [s for s, r in scored if not r]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def rank(items, key):
    # Ties broken by a fixed shuffle so no method gets credit for the input order.
    items = items[:]
    random.Random(7).shuffle(items)
    return sorted(((key(j), rel) for j, rel in items), key=lambda x: -x[0])


def metrics(items, key):
    r = rank(items, key)
    return {"p@10": precision_at(r, 10), "p@20": precision_at(r, 20), "avg_precision": average_precision(r),
            "auc": auc(r)}


def main(name):
    jobs = {j["id"]: j for j in map(json.loads, (ROOT / f"eval/jobs_{name}.jsonl").read_text(encoding="utf-8").splitlines())}
    labels = {r["id"]: int(r["relevant"]) for r in csv.DictReader((ROOT / f"eval/labels_{name}.csv").open(encoding="utf-8"))}
    items = [(jobs[i], rel) for i, rel in labels.items()]

    # 1. Filters: re-apply today's rules to what the first version let through.
    kept = [(j, r) for j, r in items if title_ok(j["title"]) and india_ok(j["location"], j.get("remote"))]
    dropped = [(j, r) for j, r in items if (j, r) not in kept]
    filt = {
        "sample": len(items), "relevant_in_sample": sum(r for _, r in items),
        "kept": len(kept), "dropped": len(dropped),
        "dropped_irrelevant": sum(1 - r for _, r in dropped), "dropped_relevant": sum(r for _, r in dropped),
        "relevant_share_before": sum(r for _, r in items) / len(items),
        "relevant_share_after": sum(r for _, r in kept) / len(kept),
    }

    # 2. Ranking of the jobs that pass the filters.
    p = DEMO_PROFILE
    methods = {
        "match score": lambda j: matcher.score(j, p)[0],
        "old keyword score": old_fit,
        "newest first": lambda j: int(re.sub(r"\D", "", (j.get("posted") or "")[:10]) or 0),
        "random order": lambda j: random.Random(j["id"]).random(),
    }
    ranking = {name: metrics(kept, fn) for name, fn in methods.items()}
    ranking["base rate"] = {"p@10": filt["relevant_share_after"], "p@20": filt["relevant_share_after"],
                            "avg_precision": filt["relevant_share_after"], "auc": 0.5}

    with_desc = [(j, r) for j, r in kept if len(j.get("description") or "") >= 50]
    title_only = [(j, r) for j, r in kept if len(j.get("description") or "") < 50]
    split = {
        "with_description": {"n": len(with_desc), "relevant": sum(r for _, r in with_desc),
                             "auc": auc([(matcher.score(j, p)[0], r) for j, r in with_desc])},
        "title_only": {"n": len(title_only), "relevant": sum(r for _, r in title_only),
                       "auc": auc([(matcher.score(j, p)[0], r) for j, r in title_only])},
    }

    # Mistakes worth reading: irrelevant jobs ranked high, relevant jobs ranked low.
    scored = sorted(((matcher.score(j, p)[0], r, j) for j, r in kept), key=lambda x: -x[0])
    top_misses = [{"score": s, "title": j["title"], "company": j["company"]} for s, r, j in scored[:20] if not r]
    low_hits = [{"score": s, "title": j["title"], "company": j["company"]} for s, r, j in scored[-20:] if r]

    out = {"filters": filt, "ranking": ranking, "by_description": split,
           "irrelevant_in_top_20": top_misses, "relevant_in_bottom_20": low_hits}
    (ROOT / f"eval/results_{name}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    f = filt
    print(f"Filters: {f['sample']} jobs, {f['dropped']} dropped by today's rules "
          f"({f['dropped_irrelevant']} irrelevant, {f['dropped_relevant']} relevant). "
          f"Relevant share {f['relevant_share_before']:.0%} -> {f['relevant_share_after']:.0%}.\n")
    print(f"Ranking the {f['kept']} kept jobs ({sum(r for _, r in kept)} relevant):")
    print(f"| {'method':<18} | P@10 | P@20 | avg precision | AUC  |")
    print(f"|{'-' * 20}|------|------|---------------|------|")
    for name, m in ranking.items():
        print(f"| {name:<18} | {m['p@10']:.2f} | {m['p@20']:.2f} | {m['avg_precision']:.2f}          | {m['auc']:.2f} |")
    print(f"\nAUC with a description: {split['with_description']['auc']:.2f} (n={split['with_description']['n']}), "
          f"title only: {split['title_only']['auc']:.2f} (n={split['title_only']['n']})")
    print("\nIrrelevant jobs in the top 20:")
    for m in top_misses:
        print(f"  {m['score']:3}  {m['title']} ({m['company']})")
    print("Relevant jobs in the bottom 20:")
    for m in low_hits:
        print(f"  {m['score']:3}  {m['title']} ({m['company']})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test")
