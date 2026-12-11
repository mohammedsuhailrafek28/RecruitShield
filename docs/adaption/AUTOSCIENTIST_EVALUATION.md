# What Adaption's "97.7% gain" and "98% win rate" mean, and what they don't

**What the downloaded evaluation export contains:** `win-rates.png` (sha256 `00abc0f8…`), a bar chart titled "AutoScientist
Win Rate — On your dataset" with base **2** and adapted **98**, both rounded. It contains no sample size, judge or method.

**What the Adaption SDK (0.21.0) documents:**
- An AutoScientist run is an iterative loop. The default is 3 iterations, with a target win rate of 0.8 for larger Gemma models.
- Each trained iteration is compared against the starting model.
- The run records `best_win_rate`, and `best_hyperparams` are the settings "the downloadable artifact was trained with".
- Evaluation uses a holdout of the dataset ("after the evaluation holdout").

**What the trainer state contains:** an eval loss every 16 steps on a small holdout (about 7 rows, derived from the reported runtime and throughput).

## Interpretation

| Question | Answer |
|---|---|
| Meaning of the 98% | A win rate of the adapted model against the base model on held-out rows **of our own synthetic dataset**. The SDK calls it a win rate but does not document the judge or the comparison procedure; most likely it is the share of pairwise comparisons the adapted answer won |
| Meaning of the 97.7% gain | Not defined in the export. It does not equal the gap between two complementary rounded rates (98 − 2 = 96, and any exact rates that round to 98/2 give a gap between 95 and 97). Treat it as Adaption's own summary figure |
| Sample size | Not in the export. `scripts/adaption_run_info.py` records `best_win_rate` and the run settings, but the API does not document the holdout size |
| Train/eval separation | Yes at row level (a holdout exists), but the holdout comes from the same synthetic generator and templates as the training rows |
| Domain evaluation | Not provided by the platform. RECRUIT-BENCH v1 (frozen, separately authored) and EMSCAD are the independent checks |

**Reporting rule:** never present the 98% as fraud-detection accuracy. It shows that the model learned the output format and
the labelling of our dataset better than the untrained pretrained model, which is expected for a pretrained (non-chat) base.
Detection quality comes only from RECRUIT-BENCH and EMSCAD.
