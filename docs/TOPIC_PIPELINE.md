# Topic ideation (first agent)

The first agent produces a ranked list of topic hypotheses. It does **not** perform live trend research, fact-check claims, or approve publication.

## Scoring

Each candidate receives five model-estimated scores from 0 to 10:

| Criterion | Weight |
|---|---:|
| Audience interest | 25% |
| Retention potential | 25% |
| Originality | 20% |
| Fact-checkability | 15% |
| Production feasibility | 15% |

The application calculates the weighted total deterministically. Model scores are editorial estimates, not measured analytics. A later research/fact-check stage must attach trustworthy sources before a script can enter production.

## Output

Each idea contains a working title, category, opening hook, short concept, audience fit, score breakdown, and rationale. Candidates are ranked highest-first.

## Limits

- Requests are limited to 1–20 candidates per call.
- Only `openrouter/free` or model IDs ending in `:free` are accepted; paid model IDs are rejected before network access.
- Invalid JSON or schema output fails the task visibly; it is not silently repaired into invented content.
- The agent must not describe a subject as trending without live evidence.
