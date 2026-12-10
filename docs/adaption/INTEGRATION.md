# Adaption integration — verified surface and limitations

Verified 2026-12-10 against https://docs.adaptionlabs.ai (quickstart, supported models, download pages) and by
introspecting the official `adaption` Python package v0.21.0 (`pip install "adaption>=0.7.0"`).

## Current account state (as reported by the project owner)
- Credits: 1,750 initially; 100 spent on dataset generation.
- Adaptive Data job `recruitment_fraud_assessment`, 1,000 synthetic instruction–response rows, running.
- No AutoScientist run has been started. No trained model exists.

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
3. **Inference**: the download is a LoRA adapter (`adapter_config.json`, `adapter_model.safetensors`,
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
