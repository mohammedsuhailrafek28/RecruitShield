# Model card: RecruitShield assessor (Adaption AutoScientist LoRA on Gemma 3 4B PT)

**Model:** `adaption_gemma_3_4b_pt_recruitshield_final_v2_0_38df1a96`. Full provenance and hashes are in
`configs/adaption/model_provenance_38df1a96.json`.

## What it is

| | |
|---|---|
| Type | PEFT LoRA adapter (not merged weights) |
| Base | Gemma 3 4B **pretrained** (PT), text model. The adapter names `togethercomputer/gemma-3-4b-pt`, which is not public; it is served on `google/gemma-3-4b-pt`, with an architecture check at load time |
| Trained by | Adaption AutoScientist, supervised fine-tuning, best of its iterations |
| LoRA (from the artifact) | r 32, alpha 64, dropout 0.05, on q/k/v/o/gate/up/down projections in all 34 layers |
| Schedule (from trainer_state) | 4 epochs, 84 steps, peak LR 1e-4 with cosine decay to 1e-5; train loss 0.671 → 0.002; eval loss 0.040 → 0.0067 on an internal holdout of about 7 rows |
| Data | 1,622 synthetic, fictional recruitment cases (`recruitshield-final-v2-049031fb`, sha256 `049031fb…`). Raw prompt→completion, no augmentation |
| Output | JSON under rs-contract-1.1: risk_category, four identity dimensions, verbatim supporting spans, explanation, uncertainty |
| Licence | Gemma terms apply to the base weights (ai.google.dev/gemma/terms) |

The launch screen showed r16 / 1 epoch / LR 5e-5. The artifact was trained with the best iteration's settings above.

## Intended use

The model is one advisory channel inside RecruitShield. It can raise the verdict only when it cites verbatim text describing
an actionable fraud mechanism (E1/E6). It can never lower an evidence-based verdict (E3). It can never create identity
support (E4), and it keeps an abstention when it has nothing grounded to add (E5). It is not a standalone fraud classifier.

## Evaluation

- **Platform win rate:** base 2 / adapted 98 (rounded), with a reported gain of 97.7%. This is Adaption's preference metric on its own holdout of this dataset. It is **not** fraud-detection accuracy. See `docs/adaption/AUTOSCIENTIST_EVALUATION.md`.
- **Independent evaluation:** the frozen RECRUIT-BENCH v1 (132 synthetic cases) is scored for rules-only, the EMSCAD baseline, the base model, the trained model and the hybrid system. Results are in `reports/model_eval/phase4/comparison.md` once the GPU run has produced them. **Not yet run.**
- **Real-world (EMSCAD) model evaluation:** not run in Phase 4.

## Known limitations

- It was trained and evaluated only on synthetic, fictional cases written by the developer, so real-world transfer is unmeasured.
- The internal eval loss is computed on about 7 rows, and the train loss reaches 0.002, so memorisation of the training distribution is possible.
- 4-bit quantization at inference differs from the bf16 training precision.
- The base checkpoint is a public equivalent of the one named in the adapter, verified by architecture rather than by weight hash.
