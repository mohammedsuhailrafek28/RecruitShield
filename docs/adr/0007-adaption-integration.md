# ADR-0007 — Adaption integration boundary

Status: accepted

Only SDK calls verified against the official `adaption` package (introspected v0.21.0) and docs.adaptionlabs.ai
are used: `datasets.get_status`, `datasets.download(file_format=…)`, `autoscientist.get`,
`autoscientist.with_streaming_response.download`, `autoscientist.create`.

- No credentials are required for local development; `ADAPTION_API_KEY` is read from the environment.
- Paid actions (`autoscientist.create`) require an explicit `i_authorize_credit_spend=True` argument **and**
  `RECRUITSHIELD_ALLOW_PAID_ADAPTION_JOBS=1`. The app never calls it.
- The downloaded artifact is a LoRA checkpoint archive (`adapter_config.json`, `adapter_model.safetensors`,
  `tokenizer.json`, `trainer_state.json`). Adaption does not document how to serve it, so local inference is an
  open integration task; the adapter only inspects the archive.
- An offline mock (`RECRUITSHIELD_ADAPTION_MODE=mock`) exists for tests/UI and is always labelled
  `adaption_mock_offline` with a warning.
