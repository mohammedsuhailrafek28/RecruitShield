# Adaption integration — verified surface and limitations

Verified 2026-12-10 against https://docs.adaptionlabs.ai (quickstart, supported models, download pages) and by
introspecting the official `adaption` Python package v0.21.0 (`pip install "adaption>=0.7.0"`).

## Current account state (as reported by the project owner)
- Credits: 1,750 initially; 100 spent on dataset generation.
- Adaptive Data job `recruitment_fraud_assessment` finished: 1,000 rows, dataset ID `f799cb80-38bf-480b-abd9-31074cdad92f`.
  The export file has not yet been provided to this repository, so it has not been audited.
- No AutoScientist run has been started. No trained model exists.

## Minimum dataset and augmentation (re-verified 2026-12-11)
- Instruction (SFT) runs need at least 1,000 *effective* rows; alignment (DPO) runs need 12,000 effective
  preference pairs (docs: Running AutoScientist).
- Augmented rows count toward the effective minimum. `augmentation_domain_rows` / `augmentation_general_rows`
  on `autoscientist.create`, or `datasets.augment` beforehand; 20,000 domain rows is a recommended target,
  not a requirement (docs: Data augmentation).
- The docs imply AutoScientist holds out its own evaluation set (the DPO fraction "applies to the pairs left
  after the evaluation holdout"); the holdout size is not documented.
- Pricing is not documented in the pages reviewed, but the SDK (`DatasetAugmentParams`, v0.21.0) has
  `estimate=True`, which "validates the request and returns the estimated credit cost without starting a run or
  creating a dataset". `python -m recruitshield_ml.adaption_data.estimate --dataset-id <ID>` uses it.
- Consequence: if the audit rejects any rows, the accepted set falls below 1,000 and needs augmentation (quote
  first) or regeneration. Keeping a local hold-out from the same 1,000 rows is not affordable; independent
  evaluation is RECRUIT-BENCH v1 (frozen, fictional) plus EMSCAD-derived and real consented cases.

## Verified calls used
| Purpose | Call | Credits |
|---|---|---|
| Dataset status | `client.datasets.get_status(dataset_id)` → `status`, `row_count`, `error_data` | read-only |
| Dataset download | `client.datasets.download(dataset_id, file_format="jsonl")` → `.write_to_file(path)` | read-only |
| Run status | `client.autoscientist.get(experiment_id)` → `status`, `best_win_rate`, `download_available` | read-only |
| Checkpoint | `client.autoscientist.with_streaming_response.download(id)` → `.stream_to_file("x.tgz")` | read-only |
| Training (**paid**) | `client.autoscientist.create(dataset_id=…, model=…, max_iterations=…, target_win_rate=…)` | **spends credits — guarded** |

Upload format from the quickstart: CSV with `instruction`/`response` columns, `processing_mode="raw"`,
`column_mapping={"prompt": "instruction", "completion": "response"}`. `ml/.../validate.py` exports
`data/adaption/train_instruction_response.csv` in exactly this layout.

## Constraints that affect the plan
1. **Minimum rows**: SFT needs ≥ 1,000 rows for every listed base model (docs: supported models; the runtime
   `autoscientist.list_models()` is authoritative). The generated set is exactly 1,000 rows, so holding out a
   local validation/test split from it leaves the training portion **below** the minimum. Options (owner decides):
   a) train on all 1,000 synthetic rows and evaluate only on independent data (EMSCAD-derived and real cases)
   plus the counterfactual suite; b) generate more rows; c) use AutoScientist's augmentation parameters
   (`augmentation_domain_rows`, `augmentation_general_rows`), which the quickstart recommends but which may consume credits.
2. **Credit cost of a training run** is not documented on the pages reviewed. Check in the app before launching.
3. **Inference** (status 2026-12-11: still undocumented by Adaption; the Inference Stacks pages list hosted
   models only and never mention AutoScientist outputs): the download is a LoRA adapter (`adapter_config.json`, `adapter_model.safetensors`,
   `tokenizer.json`, `trainer_state.json`). The docs reviewed do not describe serving it or say whether the base
   model weights are included. Local inference (e.g. transformers + PEFT with the base model named in
   `adapter_config.json`) is plausible but **unverified**; GPU/RAM needs depend on the chosen base model. Until a
   path is verified, the UI shows the Adaption channel as "not available".

## Safety rails in code
- `launch_autoscientist()` refuses unless called with `i_authorize_credit_spend=True` **and**
  `RECRUITSHIELD_ALLOW_PAID_ADAPTION_JOBS=1`. No code path in the app calls it.
- Mock adapter only with `RECRUITSHIELD_ADAPTION_MODE=mock`, labelled `adaption_mock_offline` with a warning.
- Synthetic training data and independent real-world evaluation are kept in separate directories and code paths.

## Next steps once generation finishes
```
python -m recruitshield_ml.adaption_data.fetch --dataset-id <ID>
python -m recruitshield_ml.adaption_data.validate data/adaption/recruitment_fraud_assessment.jsonl
```
Review `data/adaption/validation_report.json` (parse rate, label validity, span grounding, pair integrity,
real-entity watch-list hits, provenance labels) before deciding on training.

## Inference integration path (prepared, unverified)
`backend/recruitshield/adaption/inference.py` loads the adapter the standard Hugging Face PEFT way
(`AutoModelForCausalLM.from_pretrained(base)` then `PeftModel.from_pretrained(base, adapter_dir, is_trainable=False)`),
using the tokenizer shipped in the archive. Install with `pip install -e "backend[inference]"` (+ `inference-4bit`).
Configure with `RECRUITSHIELD_ADAPTION_CHECKPOINT` (archive or folder), optional
`RECRUITSHIELD_ADAPTION_BASE_MODEL`, `RECRUITSHIELD_ADAPTION_4BIT=1`, and `RECRUITSHIELD_PROMPT_TEMPLATE`
(must match the training instruction format once the dataset is inspected). Archive extraction rejects absolute
paths, `..` and links.

Hardware (owner's PC: RTX 5050 8 GB VRAM, ~16 GB RAM): choose a base model of ≤ 4B parameters for local
inference — e.g. Qwen 3.5 0.8B (fp16), Llama 3.2 3B or Gemma 3 4B (4-bit). Larger supported bases (Llama 3.3 70B,
gpt-oss 120B, …) cannot be served locally on this machine. Confirm sizes with `autoscientist.list_models()`.

The model's output changes the final category under the evidence constraints in ADR-0009; it is not a side panel.

## Recommended authorized training plan (not executed)
1. Fetch the export, run `python -m recruitshield_ml.adaption_data.audit <file>`; fix or regenerate rejects.
2. Quote augmentation with `estimate.py` to reach ≥ 1,000 effective rows (or more) and record the credit cost.
3. After the owner's explicit approval: `autoscientist.create(dataset_id=…, model=<≤4B base>, augmentation_*=…)`
   with `i_authorize_credit_spend=True` and `RECRUITSHIELD_ALLOW_PAID_ADAPTION_JOBS=1`.
4. Download the checkpoint, inspect it, run RECRUIT-BENCH v1 as `rules+adaption_trained` and compare with `rules-v0.1`.

## Phase 2B additions
- Shared inference contract: `backend/recruitshield/adaption/contract.py` (`rs-contract-1.1`; 1.1 adds the `no_major_indicators` risk class, see ADR 0011). Training rows built by
  `transform.py` and evaluation prompts use the same template, decoding and schema.
- Evaluate identically:
  `python -m recruitshield_ml.model_eval.evaluate --suite synthetic --system base-<model> --runner hf --base <hf id>`
  `python -m recruitshield_ml.model_eval.evaluate --suite synthetic --system trained-<run> --runner hf --base <hf id> --adapter <ckpt>`
  (also `--suite dev`, `--suite emscad [--limit N]`).
- Before training, run `audit` and `transform` on the export; upload `data/adaption/inference_aligned/adaption_upload.csv`
  only after reviewing `transform_report.json`.


## Dataset V2 (Phase 2D)

Training data is now produced by the controlled generator (`ml/recruitshield_ml/scenarios/`) under `docs/datasets/LABEL_POLICY.md`.
Adaption's role is prompt rephrasing with local label re-attachment (`docs/adaption/ENHANCEMENT_BRIEF.md`). Status and gates: `docs/status/PHASE2D_STATUS.md`.
