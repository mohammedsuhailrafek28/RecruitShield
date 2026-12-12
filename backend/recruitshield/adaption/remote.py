"""Remote inference using the deployed RecruitShield ZeroGPU service."""

from __future__ import annotations

import os

from ..core.schemas import InvestigationRequest, ModelAdvice
from .inference import build_prompt, parse_model_output


class RemotePeftAdvisor:
    source = "adaption_trained"

    def __init__(self):
        self.space = "hail28/RecruitShield"
        self.api_key = os.environ["RECRUITSHIELD_REMOTE_API_KEY"]
        self.timeout = float(
            os.environ.get("RECRUITSHIELD_REMOTE_TIMEOUT_S", "90")
        )

    def advise(
        self,
        req: InvestigationRequest,
        evidence_summary: str,
    ) -> ModelAdvice:
        from gradio_client import Client

        prompt = build_prompt(
            req,
            evidence_summary,
            fmt="training_aligned",
        )

        if len(prompt) > 16000:
            raise RuntimeError("Remote inference input exceeds limit")

        job = None

        try:
            client = Client(self.space, token=os.environ.get("HF_TOKEN"), verbose=False)

            endpoints = [
                d for d in client.config.get("dependencies", [])
                if d.get("api_name") == "remote_inference"
            ]

            if len(endpoints) != 1:
                raise RuntimeError("Remote endpoint unavailable")

            job = client.submit(
                prompt,
                self.api_key,
                fn_index=endpoints[0]["id"],
            )

            result = job.result(timeout=self.timeout)

        except Exception:
            if job is not None:
                try:
                    job.cancel()
                except Exception:
                    pass

            raise RuntimeError(
                "Remote inference unavailable or timed out"
            ) from None

        if not isinstance(result, dict):
            raise RuntimeError("Invalid remote response")

        if (
            result.get("adapter_verified") is not True
            or result.get("adapter") is not True
            or result.get("cancelled") is not False
            or result.get("serialization") != "chat"
        ):
            raise RuntimeError("Remote model verification failed")

        raw = result.get("text")

        if not isinstance(raw, str) or not raw.strip():
            raise RuntimeError("Empty remote model response")

        try:
            return parse_model_output(raw, self.source)
        except (TypeError, ValueError):
            return ModelAdvice(
                source=self.source,
                parse_ok=False,
                raw=raw[:2000],
            )
