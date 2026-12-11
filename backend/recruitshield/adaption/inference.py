"""Inference path for the Adaption-trained model.

Adaption's download is a LoRA checkpoint archive (adapter_config.json,
adapter_model.safetensors, tokenizer.json, trainer_state.json) per
https://docs.adaptionlabs.ai/autoscientist/download-the-model/. Adaption does
not document serving it. These files are the Hugging Face PEFT adapter format,
so the planned path is the standard PEFT one:

    base = AutoModelForCausalLM.from_pretrained(<base model>)
    model = PeftModel.from_pretrained(base, <adapter dir>)   # is_trainable=False

Compatibility is UNVERIFIED until a real checkpoint is inspected: the base
model identifier in adapter_config.json, licence/gating of the base weights,
and the chat template must be checked. Heavy dependencies are optional
(`pip install -e "backend[inference]"`).
"""

from __future__ import annotations

import json
import os
import re
import tarfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from ..core.schemas import InvestigationRequest, ModelAdvice
from . import contract

_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)
RISK_ALIASES = {"high_risk_indicator": "high_risk_indicator", "high_risk_indicators": "high_risk_indicator", "high": "high_risk_indicator",
                "review_required": "review_required", "review": "review_required", "unresolved": "unresolved", "insufficient_evidence": "unresolved",
                "no_major_indicators": "no_major_indicators", "no_major_indicators_observed": "no_major_indicators"}
DIM_KEYS = {"company_existence": ("company_existence", "company"), "vacancy_existence": ("vacancy_existence", "vacancy"),
            "recruiter_identity": ("recruiter_identity", "recruiter"), "recruiter_authorization": ("recruiter_authorization", "authorization")}


class Advisor(Protocol):
    source: str

    def advise(self, req: InvestigationRequest, evidence_summary: str) -> ModelAdvice: ...


def _find(obj: Any, names: tuple[str, ...]) -> Any:
    if isinstance(obj, dict):
        for n in names:
            if n in obj:
                return obj[n]
        for v in obj.values():
            r = _find(v, names)
            if r is not None:
                return r
    return None


def parse_model_output(text: str, source: str) -> ModelAdvice:
    s = text.strip()
    m = _FENCE.search(s)
    if m:
        s = m.group(1)
    obj: Any = None
    try:
        obj = json.loads(s)
    except json.JSONDecodeError:
        i, j = s.find("{"), s.rfind("}")
        if 0 <= i < j:
            try:
                obj = json.loads(s[i : j + 1])
            except json.JSONDecodeError:
                obj = None
    if not isinstance(obj, dict):
        return ModelAdvice(source=source, parse_ok=False, raw=text[:2000])
    risk = _find(obj, ("risk_category", "risk", "label", "decision"))
    if isinstance(risk, dict):
        risk = risk.get("category") or risk.get("label")
    dims = {}
    for k, aliases in DIM_KEYS.items():
        v = _find(obj, aliases)
        if isinstance(v, dict):
            v = v.get("status")
        if v is not None:
            dims[k] = str(v)
    raw_spans = _find(obj, ("supporting_spans", "evidence_spans", "spans"))
    spans: list[str] = []
    if isinstance(raw_spans, list):
        for x in raw_spans:
            t = x if isinstance(x, str) else (x.get("text") or x.get("quote") or x.get("span")) if isinstance(x, dict) else None
            if isinstance(t, str):
                spans.append(t)
    conf = _find(obj, ("confidence", "probability"))
    return ModelAdvice(source=source, parse_ok=True, contract_errors=contract.validate_output(obj),
                       risk_label=RISK_ALIASES.get(str(risk).lower()) if risk is not None else None,
                       dims=dims, spans=spans, confidence=float(conf) if isinstance(conf, (int, float)) else None, raw=text[:2000])


def material_text(req: InvestigationRequest) -> str:
    return "\n".join(x for x in [f"Job description: {req.job_text}" if req.job_text else "",
                                  f"Recruiter communication: {req.recruiter_message}" if req.recruiter_message else "",
                                  f"Company named: {req.company_name}" if req.company_name else "",
                                  f"Vacancy named: {req.vacancy_title}" if req.vacancy_title else ""] if x)


def build_prompt(req: InvestigationRequest, evidence_summary: str) -> str:
    """The single inference contract (contract.TEMPLATE) used for base and trained models alike."""
    return contract.render(material_text(req), evidence_summary)


class LocalPeftAdvisor:
    """Loads a base model, optionally with the Adaption LoRA adapter (optional deps: torch, transformers, peft).

    With ``checkpoint=None`` it serves the *unadapted* base model under the identical contract, which is
    the comparison system for evaluation (source "base_unadapted")."""

    def __init__(self, checkpoint: Path | None, base_model: str | None = None, load_in_4bit: bool = False,
                 max_new_tokens: int = int(contract.GENERATION["max_new_tokens"])) -> None:
        self.source = "adaption_trained" if checkpoint is not None else "base_unadapted"
        self.checkpoint = checkpoint
        self.base_model = base_model
        self.load_in_4bit = load_in_4bit
        self.max_new_tokens = max_new_tokens
        self._model: Any = None
        self._tok: Any = None

    def _adapter_dir(self) -> Path:
        assert self.checkpoint is not None
        p = self.checkpoint
        if p.is_file():
            out = p.with_suffix("").with_suffix("")
            if not out.exists():
                with tarfile.open(p, "r:gz") as tf:
                    for m in tf.getmembers():  # refuse traversal/links regardless of Python version
                        if m.name.startswith(("/", "\\")) or ".." in Path(m.name).parts or m.issym() or m.islnk():
                            raise ValueError(f"unsafe member in checkpoint archive: {m.name}")
                    tf.extractall(out)
            p = out
        cfg = next(p.rglob("adapter_config.json"), None)
        if cfg is None:
            raise FileNotFoundError("adapter_config.json not found in checkpoint")
        return cfg.parent

    def load(self) -> None:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        adir = self._adapter_dir() if self.checkpoint is not None else None
        cfg = json.loads((adir / "adapter_config.json").read_text(encoding="utf-8")) if adir else {}
        base = self.base_model or cfg.get("base_model_name_or_path")
        if not base:
            raise ValueError("Base model unknown: set RECRUITSHIELD_ADAPTION_BASE_MODEL.")
        kwargs: dict[str, Any] = {"device_map": "auto", "torch_dtype": torch.bfloat16 if torch.cuda.is_available() else torch.float32}
        if self.load_in_4bit:
            from transformers import BitsAndBytesConfig

            kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
        tok_src = adir if (adir and (adir / "tokenizer.json").exists()) else base
        self._tok = AutoTokenizer.from_pretrained(tok_src)
        model = _load_base(base, kwargs, AutoModelForCausalLM)
        self._model = PeftModel.from_pretrained(model, str(adir), is_trainable=False) if adir else model
        self._model.eval()

    def generate(self, prompt: str) -> str:
        if self._model is None:
            self.load()
        tok = self._tok
        if getattr(tok, "chat_template", None):
            text = tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True)
        else:
            text = prompt
        inputs = tok(text, return_tensors="pt").to(self._model.device)
        out = self._model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=contract.GENERATION["do_sample"])
        return str(tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True))

    def advise(self, req: InvestigationRequest, evidence_summary: str) -> ModelAdvice:
        return parse_model_output(self.generate(build_prompt(req, evidence_summary)), self.source)

    def complete(self, prompt: str) -> str:
        return self.generate(prompt)


def _load_base(base: str, kwargs: dict[str, Any], auto_causal: Any) -> Any:
    """Gemma 3 4B/12B/27B are multimodal (Gemma3ForConditionalGeneration, transformers >= 4.50 per the model card);
    the text-only causal class does not cover them. The adapter must be applied to the same class used in training,
    which Adaption does not document — verify against adapter_config.json target module paths."""
    from transformers import AutoConfig

    cfg = AutoConfig.from_pretrained(base)
    if getattr(cfg, "model_type", "") == "gemma3" and hasattr(cfg, "vision_config"):
        from transformers import Gemma3ForConditionalGeneration

        return Gemma3ForConditionalGeneration.from_pretrained(base, **kwargs)
    return auto_causal.from_pretrained(base, **kwargs)


@lru_cache(maxsize=1)
def configured_advisor() -> Advisor | None:
    ckpt = os.environ.get("RECRUITSHIELD_ADAPTION_CHECKPOINT")
    if not ckpt or not Path(ckpt).exists():
        return None
    return LocalPeftAdvisor(Path(ckpt), os.environ.get("RECRUITSHIELD_ADAPTION_BASE_MODEL"),
                            load_in_4bit=os.environ.get("RECRUITSHIELD_ADAPTION_4BIT") == "1")
