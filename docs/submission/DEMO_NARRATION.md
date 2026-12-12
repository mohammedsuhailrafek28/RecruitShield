# Demo narration (target 4:00, recorded at 1920×1080 or 1280×720, release UI on :3100)

This supersedes `DEMO_RECORDING_OUTLINE.md`, which was written before the trained model was evaluated.

## Before recording

1. `scripts\start-release.ps1 -SelfTest` reports `trained_ran=True`. Checklist A passes.
2. **Start case 07 about 2 minutes before you need it**, because the model takes about 50 s. Open Demonstration cases →
   07 model cheque overpayment → Load → Start, and keep that tab open. Everything shown is still live output from this
   machine.
3. Prepare the tabs: the landing page (`/`), the Demonstration cases page, and Research & model.
4. Close notifications. Browser zoom 100%.

**Say at the start:** "All companies, people and domains in this demo are fictional. Evidence marked user-reported is
what a user says they found, not a live check."

## Script

| Time | Screen | Narration (say roughly this) |
|---|---|---|
| 0:00–0:35 | Landing, chapters 1→3 (scroll slowly) | "Recruitment scams rarely invent a company. They borrow a real one, so a real company and a real vacancy make a fake recruiter look legitimate. *[ch.2]* RecruitShield checks four things separately: the company, the vacancy, the recruiter's identity and the recruiter's authority. Support for one never counts for another. *[ch.3]* And three listings copied from one advert are one source, not three." |
| 0:35–0:50 | Chapters 4→6 | "A contradiction is evidence against. A gap is only uncertainty, and we show them differently. *[ch.5]* Rules decide; a trained model can only add an alarm it can quote. *[ch.6]* What holds up is shown; what doesn't stays visibly unresolved." |
| 0:50–1:40 | Case 01 (run live; rules only, instant) → Workspace | "A fictional QA Engineer offer from Harlowe Instruments. Company: supported. Vacancy: supported. Recruiter identity: **contradicted**. The recruiter writes from harlowe-instruments-careers, a look-alike of the real domain, and the user reports that the company's HR replied that nobody by that name works there. That is user-reported evidence, labelled as such. Authorisation: insufficient evidence. Verdict: review required, with the next steps a careful candidate should take." |
| 1:40–2:00 | Relationships tab | "Every pillar traces back to independent origins. Copies would collapse into one node here before anything is counted." |
| 2:00–2:50 | Case 07 tab (already completed) → Workspace → Decision comparison | "Now a scam the rules can't see. A 'selected' message asks the candidate to deposit an ₹85,000 cheque and send the balance to a vendor. There is no fee keyword, so the rules alone say insufficient evidence. Our Gemma 3 4B model, fine-tuned with Adaption AutoScientist and running locally on this laptop's 8 GB GPU, flags it, and it has to **quote** the mechanism. The quote is checked word for word against the message; only then is the verdict raised to high-risk. The model can never lower a verdict or vouch for anyone." *(If this run's quote was rejected, say instead: "This time the model's quote didn't match the text exactly, so the safeguard kept the rules verdict. That's the safeguard working: no quote, no escalation.")* |
| 2:50–3:30 | Research & model, frozen-subset table | "We measured this on a 50-case slice of our frozen benchmark. It is synthetic and we wrote it, so this is not real-world accuracy. On scams worded in unfamiliar ways, rules caught 0 of 20 and the guarded hybrid caught 13 of 20. Legitimate but unusual offers wrongly escalated: 0 of 20. Missing evidence: abstained 10 of 10. All 13 model-driven changes were correct; paired exact McNemar test, p = 0.0002. The base model, without Adaption training, produced no valid output." |
| 3:30–3:50 | Report tab → print preview | "Every investigation exports a report: assessment, pillars, evidence with provenance, model contribution, open questions and the limits of what we know." |
| 3:50–4:00 | Back to the workspace | "RecruitShield doesn't call anyone a fraud. It shows which parts of the path hold up, and which nobody has checked yet." |

## Do not say

- "98% accurate". The 98% is Adaption's preference win rate on our own data.
- "Detects X% of scams". There is no real-world measurement.
- "Verified recruiter". The system never verifies through the model, and user-reported evidence is not a live check.
- Any result for the 82 frozen cases that were not model-evaluated.

## If something fails during recording

| Failure | Do this |
|---|---|
| Case 07 still running | Show case 03 (financial request, rules catch it). Return to 07 when it finishes |
| Trained model unavailable | Run case 07 anyway (the rules say insufficient evidence; the channel says the trained model did not run, which is honest). For the model contribution, open Demonstration cases → 06 → "Recorded GPU runs" → Phase 4: a recorded, labelled escalation with its grounded quote. Say "recorded on this laptop's GPU on 11 December, with an earlier prompt format" |
| 3D landing stutters | Turn on the lightweight toggle, or skip to 0:50 and describe the four questions over the workspace |
