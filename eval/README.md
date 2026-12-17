# Evaluation: does the match score put the right jobs first?

## Data

Two random samples of 100 jobs each, drawn from 1,050 jobs collected in one real fetch (1–10 Dec 2026), with no overlap between them:

| Set | Used for | Labels |
|---|---|---|
| `dev` | Finding and fixing scoring mistakes | [labels_dev.csv](labels_dev.csv) |
| `test` | Final numbers only. Labelled after the scoring code was frozen, and never used to tune it | [labels_test.csv](labels_test.csv) |

Each job was labelled one by one as **relevant (1)** or **not (0)**, from its title, location and description only, before any score was computed. The full postings (`jobs_*.jsonl`) aren't committed: they are other companies' text. The label files keep the id, title, company, location and the reason for each "not relevant".

## Rubric: who the score is for

A 2026 computer-science graduate looking for a first full-time role in backend, Python or applied AI, in Hyderabad, Bengaluru, Gurugram or Noida, or remote from India.

A job is **relevant** only if all three hold:

1. **Role:** backend, Python, AI/ML, general software engineering, or full stack. Not QA or testing, support, DevOps or cloud infrastructure, data engineering or BI, security, hardware or firmware, sales or pre-sales, recruiting or teaching, and not niche platforms (Oracle, Snowflake, Power Apps, CRM).
2. **Level:** open to a fresher. Not relevant if the title is level II or above ("SDE 2", "Engineer II", "L3", "Senior"), or the posting asks for 2 or more years. If nothing is stated, it counts as open.
3. **Place:** one of the four cities (state codes "TS", "KA", "HR" and "UP" count, because those searches were for those cities), remote and open to India, or "India" with no city given. Pune, Mumbai, Chennai, Delhi and other cities are not relevant.

## Method

1. **Filters.** Today's filter rules are re-applied to what the first version let through. This counts how many listings they remove and whether any removed listing was relevant.
2. **Ranking.** The jobs that pass are ordered four ways and compared:
   - the match score ([matcher.py](../src/jobhunt/matcher.py)), with the demo profile
   - the first version's keyword score
   - newest first
   - random order

   For each ordering we measure:
   - **P@10 / P@20:** how many of the first 10 or 20 jobs are relevant. This is what you see without scrolling.
   - **Average precision:** precision averaged at each relevant job, over the whole list.
   - **AUC:** the chance that a random relevant job scores above a random irrelevant one. 0.5 is a coin flip.

Run it with `python scripts/evaluate.py test`. Results are in [results_test.json](results_test.json).

## Results (test set)

The filters dropped 3 of 100 listings: all 3 were irrelevant, and no relevant job was lost. Of the 97 jobs kept, 41 (42%) are relevant.

| Ordering | P@10 | P@20 | Avg precision | AUC |
|---|---|---|---|---|
| **Match score** | **0.70** | **0.60** | **0.60** | **0.67** |
| First version's keyword score | 0.40 | 0.50 | 0.44 | 0.53 |
| Newest first | 0.30 | 0.35 | 0.39 | 0.40 |
| Random order | 0.30 | 0.30 | 0.38 | 0.45 |
| Share of relevant jobs | 0.42 | 0.42 | 0.42 | 0.50 |

The AUC by kind of listing:

| Listings | Count | AUC |
|---|---|---|
| With a description | 40 | 0.75 |
| Title only (LinkedIn results from JobSpy usually have no description) | 57 | 0.68 |

### What changed between the dev and test runs

The dev set showed the first version giving **95/100** to an "ML Engineer" posting that asks for 5+ years, and 85 to level-II roles. Two changes followed:

- **Experience parsing.** `years_required()` reads the years a posting asks for, but only numbers tied to the word "experience". "Founded 20 years ago" doesn't count. Asking for 3 or more years costs 30 points, and 2 years costs 15.
- **Level-II titles** ("Engineer II", "SDE-2") cost 20 points. They aren't dropped, because some companies take strong freshers into them.

On the dev set, average precision went from 0.50 to 0.56 and AUC from 0.62 to 0.66. The test set was labelled after these changes.

## Limits

- **Small samples.** 100 jobs per set, so one job moves P@10 by 0.10. The ranking against the other orderings held on both sets, but the exact numbers have wide error bars.
- **One labeller, one rubric.** The labels reflect one person's target roles and cities. Someone else would label differently, and their profile should score differently too.
- **Mistakes that remain** (from [results_test.json](results_test.json)):
  - A posting titled "Python Developer" whose description begins "Senior Python Developer" scores 85. Seniority is only read from the title.
  - The experience penalty can be outweighed. An "Applied AI Engineer" asking for 5–8 years loses 30 points but still scores 55, because its skills match fully (60 + role 15 + location 10 − 30). A hard filter would fix it, but would also hide postings that state a range and still hire freshers.
  - Title-only listings with a generic title ("Programmer/Analyst", "Application Engineer - I") score 0–15. There's no text to match skills against, even when the role fits.
