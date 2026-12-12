"""Inference path for the Adaption-trained model.

Adaption's download is a LoRA checkpoint archive (adapter_config.json,
adapter_model.safetensors, tokenizer.json, trainer_state.json) per
https://docs.adaptionlabs.ai/autoscientist/download-the-model/. Adaption does
not document serving it. These files are the Hugging Face PEFT adapter format,
and they are served with PEFT.

Verified against the real export (run 38df1a96, Phase 4): LoRA r=32 on the
seven projection modules of all 34 layers of the *text-only* Gemma 3 4B
(Gemma3ForCausalLM). The adapter names ``togethercomputer/gemma-3-4b-pt``
(not public); the public ``google/gemma-3-4b-pt`` is multimodal, so its text
model is extracted (``text_only_gemma3``) before the adapter is attached, and
every adapter tensor is checked after loading (``verify_adapter_loaded``).
Heavy dependencies are optional (`pip install -e "backend[inference]"`).
"""

from __future__ import annotations

import json
import os
import re
import tarfile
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


PROMPT_FORMATS = ("training_aligned", "evidence_lines")
TRAINING_EVIDENCE_NOTE = "Case material (facts and checks as reported in the case; not independently retrieved by the assessor):"
_SOURCE_WORDS = {"official_website": "Official website", "official_careers_page": "Official careers page", "company_confirmation": "Company check",
                 "job_board": "Job board listing", "job_posting_url": "Job posting", "company_registry": "Company register", "linkedin": "Professional networking profile",
                 "news": "News report", "user_reported": "Reported by the candidate"}


def material_training_aligned(req: InvestigationRequest) -> str:
    """The submitted case rendered the way all 1,622 training rows were (scenarios/generate.py): a case-material note, then plain
    text. User-reported checks become plain bullets in the material. Nothing derived by the rules engine is added: the model reads
    only what was submitted, and the rules evidence stays in the rules channel."""
    lines = [TRAINING_EVIDENCE_NOTE]
    if req.job_text:
        lines.append(f"Job description: {req.job_text}")
    if req.recruiter_message:
        lines.append(f"Recruiter communication: {req.recruiter_message}")
    who = " ".join(x for x in [req.recruiter.name or "", f"<{req.recruiter.email}>" if req.recruiter.email else ""] if x)
    if who:
        lines.append(f"Recruiter contact: {who}")
    if req.company_name:
        lines.append(f"Company named: {req.company_name}" + (f" (website domain {req.company_domain})" if req.company_domain else ""))
    if req.vacancy_title:
        lines.append(f"Vacancy named: {req.vacancy_title}" + (f", {req.vacancy_location}" if req.vacancy_location else ""))
    if req.salary.text:
        lines.append(f"Salary stated: {req.salary.text}")
    for e in req.user_evidence:
        if e.supporting_text.strip():
            lines.append(f"- {_SOURCE_WORDS.get(e.source_type.value, e.source_type.value.replace('_', ' ').capitalize())}: {e.supporting_text.strip()}")
    return "\n".join(lines)


def prompt_format() -> str:
    fmt = os.environ.get("RECRUITSHIELD_PROMPT_FORMAT", "training_aligned")
    if fmt not in PROMPT_FORMATS:
        raise ValueError(f"RECRUITSHIELD_PROMPT_FORMAT must be one of {PROMPT_FORMATS}")
    return fmt


def build_prompt(req: InvestigationRequest, evidence_summary: str, fmt: str | None = None) -> str:
    """The inference contract (contract.TEMPLATE) used for base and trained models alike.

    training_aligned (default since Phase 4B): the input distribution the adapter was trained on.
    evidence_lines   (Phase 4 original): rules-engine evidence lines in the <evidence> block. No training row had this
                     format; on it the model copied tags/lines into spans (reports/model_eval/phase4b/defects_phase4_original.json).
    """
    fmt = fmt or prompt_format()
    if fmt == "training_aligned":
        return contract.render(material_training_aligned(req), "(none beyond the case material)")
    return contract.render(material_text(req), evidence_summary)


SERIALIZATIONS = ("chat", "chat_double_bos", "plain", "plain_nl")
# Optional (RECRUITSHIELD_JSON_PREFILL=1): every training completion starts with this text; forcing it is a format constraint only.
PREFILL_TEXT = ' {"risk_category": "'


def serialize(tok: Any, prompt: str, mode: str) -> list[int]:
    """Token ids of the generation prefix for one prompt. The same function serves the base and the trained model.

    chat            : the adapter's own chat template (Llama-2 style ``<bos>[INST] â€¦ [/INST]``), no extra BOS
    chat_double_bos : the same text tokenized with special tokens added (a second BOS)
    plain / plain_nl: the contract prompt as plain text after BOS (optionally followed by a newline)

    Security (ENDGAME): the case text is user-submitted. It is tokenized with ``split_special_tokens=True`` so a literal
    "<eos>", "<start_of_turn>" or any of the tokenizer's 6,415 added tokens inside a job ad or message stays plain text and can
    never act as a control token. Only the template's own markers are special. For all 1,622 training prompts the ids are
    identical to whole-string tokenization (verified), so serialization is unchanged for normal input.
    """
    if mode in ("chat", "chat_double_bos"):
        ph = "\x00RS_PROMPT\x00"
        text = tok.apply_chat_template([{"role": "user", "content": ph}], tokenize=False)
        before, after = text.split(ph)
        lead = before[len(before.rstrip(" ")):]  # keep the template's trailing space with the content (same merge as whole-string)
        return (list(tok(before.rstrip(" "), add_special_tokens=(mode == "chat_double_bos"))["input_ids"])
                + list(tok(lead + prompt, add_special_tokens=False, split_special_tokens=True)["input_ids"])
                + list(tok(after, add_special_tokens=False)["input_ids"]))
    if mode in ("plain", "plain_nl"):
        return list(tok(prompt + ("\n" if mode == "plain_nl" else ""), add_special_tokens=True, split_special_tokens=True)["input_ids"])
    raise ValueError(f"unknown serialization {mode!r}; expected one of {SERIALIZATIONS}")


def target_ids(tok: Any, response: str, mode: str) -> list[int]:
    """Completion tokens as each serialization would have trained them (used only by the training-row probe)."""
    text = f" {response} {tok.eos_token}" if mode.startswith("chat") else f"{response}{tok.eos_token}"
    return list(tok(text, add_special_tokens=False)["input_ids"])


def json_object_closed(text: str) -> bool:
    """True once the first top-level JSON object in ``text`` is complete (string-aware brace matching)."""
    depth, in_str, esc, seen = 0, False, False, False
    for ch in text:
        if in_str:
            esc = (not esc) and ch == "\\"
            if ch == '"' and not esc:
                in_str = False
            continue
        if ch == '"':
            in_str, esc = True, False
        elif ch == "{":
            depth, seen = depth + 1, True
        elif ch == "}" and seen:
            depth -= 1
            if depth == 0:
                return True
    return False


def text_only_gemma3(cg: Any) -> Any:
    """Return Gemma 3's text model as ``Gemma3ForCausalLM`` (module paths ``model.layers.Nâ€¦``).

    The Adaption adapter was trained on the text-only class (its config.json says Gemma3ForCausalLM, and its LoRA keys
    are ``base_model.model.model.layers.Nâ€¦``). The public ``google/gemma-3-4b-pt`` is multimodal, and in transformers 5.x
    its text model sits at ``model.language_model``. Loading the adapter there would leave every LoRA key unmatched.
    This reuses the already loaded (optionally 4-bit) text modules and lm_head: no weights are copied or changed.
    """
    import torch
    from transformers import Gemma3ForCausalLM

    old = getattr(cg, "language_model", None)
    if isinstance(old, Gemma3ForCausalLM):  # transformers 4.50/4.51 layout
        return old
    lm = getattr(getattr(cg, "model", None), "language_model", None)
    if lm is None:
        raise ValueError("Unrecognised Gemma 3 layout: no model.language_model")
    with torch.device("meta"):
        out = Gemma3ForCausalLM(cg.config.text_config)
    out.model = lm
    out.lm_head = cg.lm_head
    out.generation_config = cg.generation_config
    for attr in ("is_quantized", "quantization_method", "is_loaded_in_4bit", "is_loaded_in_8bit", "hf_quantizer"):
        if hasattr(cg, attr):
            setattr(out, attr, getattr(cg, attr))
    dmap = getattr(cg, "hf_device_map", None)
    if dmap:
        out.hf_device_map = {k.replace("model.language_model", "model"): v for k, v in dmap.items() if k.startswith(("model.language_model", "lm_head"))} or dmap
    if any(p.is_meta for p in out.parameters()):
        raise RuntimeError("text-only extraction left meta parameters")
    return out.eval()


def verify_adapter_loaded(peft_model: Any, adapter_dir: Path) -> dict[str, Any]:
    """Compare every tensor in adapter_model.safetensors with the parameter PEFT actually attached."""
    import torch
    from safetensors.torch import load_file

    file_sd = load_file(str(adapter_dir / "adapter_model.safetensors"))
    params = dict(peft_model.named_parameters())
    matched, missing, mismatched = 0, [], []
    for k, v in file_sd.items():
        name = k.replace(".lora_A.weight", ".lora_A.default.weight").replace(".lora_B.weight", ".lora_B.default.weight")
        p = params.get(name)
        if p is None:
            missing.append(k)
        elif not torch.allclose(p.detach().float().cpu(), v.float(), atol=1e-6):
            mismatched.append(k)
        else:
            matched += 1
    lora_modules = sum(1 for n, _ in peft_model.named_modules() if n.endswith(".lora_A.default"))
    return {"file_tensors": len(file_sd), "matched": matched, "missing": missing[:10], "n_missing": len(missing),
            "mismatched": mismatched[:10], "n_mismatched": len(mismatched), "lora_modules_attached": lora_modules,
            "ok": matched == len(file_sd) and lora_modules * 2 == len(file_sd)}


def _adapter_dir_of(checkpoint: Path) -> Path:
    p = checkpoint
    if p.is_file():
        with p.open("rb") as fh:
            magic = fh.read(4)
        if magic == b"\x28\xb5\x2f\xfd":
            raise ValueError(f"{p.name} is a zstd-compressed tar (Adaption's export format). Extract it first, e.g. "
                             f"`tar --zstd -xf {p.name} -C models/adaption/<run>` (Windows: `tar -xf`), and point to the folder.")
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


def default_serialization(adapter_dir: Path | None) -> str:
    """Env override, else the probe's result saved next to the adapter, else the adapter's chat template."""
    env = os.environ.get("RECRUITSHIELD_ADAPTION_SERIALIZATION")
    if env:
        return env
    if adapter_dir is not None and (adapter_dir / "rs_serialization.json").exists():
        return str(json.loads((adapter_dir / "rs_serialization.json").read_text(encoding="utf-8"))["selected"])
    return "chat"


def _end_of_json_string(seg: str) -> int | None:
    """Index just past the closing quote of a JSON string value whose opening quote was already emitted."""
    esc = False
    for i, ch in enumerate(seg):
        if esc:
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == '"':
            return i + 1
    return None


def _end_of_json_list(seg: str) -> int | None:
    """Index just past the ']' that closes a JSON list whose '[' was already emitted (string-aware)."""
    in_str = esc = False
    depth = 0
    for i, ch in enumerate(seg):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            if depth == 0:
                return i + 1
            depth -= 1
    return None


def decoding_mode() -> str:
    m = os.environ.get("RECRUITSHIELD_DECODING", "free")
    if m not in ("free", "schema"):
        raise ValueError("RECRUITSHIELD_DECODING must be 'free' or 'schema'")
    return m


class LocalPeftAdvisor:
    """Base Gemma 3 4B PT plus the Adaption LoRA adapter (optional deps: torch, transformers, peft[, bitsandbytes]).

    Base-vs-trained comparisons use ONE loaded model: the trained output runs with the adapter enabled, the base output
    with ``disable_adapter()``. Weights, quantization, tokenizer, serialization, prompt and decoding are identical, so a
    difference can only come from the LoRA weights. ``base_view()`` returns the unadapted system as its own advisor.
    """

    def __init__(self, checkpoint: Path | None, base_model: str | None = None, load_in_4bit: bool = False,
                 max_new_tokens: int = int(contract.GENERATION["max_new_tokens"]), serialization: str | None = None) -> None:
        self.source = "adaption_trained" if checkpoint is not None else "base_unadapted"
        self.checkpoint = checkpoint
        self.base_model = base_model
        self.load_in_4bit = load_in_4bit
        self.max_new_tokens = max_new_tokens
        self.serialization = serialization
        self.adapter_dir: Path | None = None
        self.adapter_check: dict[str, Any] | None = None
        self.load_seconds: float | None = None
        self._model: Any = None
        self._tok: Any = None
        self.device_map: dict[str, str] = {}
        import threading

        self._lock = threading.Lock()  # one generation at a time on the GPU
        self._load_lock = threading.Lock()
        self._cancel = threading.Event()
        self.prefill = os.environ.get("RECRUITSHIELD_JSON_PREFILL", "0") == "1"

    def ensure_loaded(self) -> None:
        with self._load_lock:
            if self._model is None:
                self.load()

    def cancel(self) -> None:
        """Ask a running generation to stop at the next token (used when the pipeline's timeout expires)."""
        self._cancel.set()

    def _adapter_dir(self) -> Path:
        assert self.checkpoint is not None
        return _adapter_dir_of(self.checkpoint)

    def load(self) -> None:
        import time

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        t0 = time.perf_counter()
        adir = self._adapter_dir() if self.checkpoint is not None else None
        self.adapter_dir = adir
        cfg = json.loads((adir / "adapter_config.json").read_text(encoding="utf-8")) if adir else {}
        base = self.base_model or cfg.get("base_model_name_or_path")
        if not base:
            raise ValueError("Base model unknown: set RECRUITSHIELD_ADAPTION_BASE_MODEL.")
        if torch.cuda.is_available():
            # Windows can back cudaMalloc with shared system RAM ("sysmem fallback"): Phase 4 saw 13 GiB reserved on an 8 GiB card.
            # Capping the caching allocator makes it free cached blocks (or fail loudly) instead of spilling over PCIe.
            frac = float(os.environ.get("RECRUITSHIELD_CUDA_MEM_FRACTION", "0.92"))
            if 0 < frac < 1:
                torch.cuda.set_per_process_memory_fraction(frac)
        # one GPU, no silent CPU/disk offload (an offloaded layer makes every token cross PCIe)
        # Compute dtype: bfloat16 is the evaluated configuration (RTX 5050). GPUs without native bf16 (e.g. T4, sm_75) use
        # float16 - a separately identified serving configuration, not part of the evaluated results.
        # RECRUITSHIELD_COMPUTE_DTYPE=auto|bfloat16|float16 (auto: bf16 when supported).
        want = os.environ.get("RECRUITSHIELD_COMPUTE_DTYPE", "auto")
        if torch.cuda.is_available():
            cdt = torch.float16 if want == "float16" or (want == "auto" and not torch.cuda.is_bf16_supported()) else torch.bfloat16
        else:
            cdt = torch.float32
        self.compute_dtype = str(cdt).replace("torch.", "")
        kwargs: dict[str, Any] = {"device_map": {"": 0} if torch.cuda.is_available() else "auto", "dtype": cdt}
        if self.load_in_4bit:
            from transformers import BitsAndBytesConfig

            kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=cdt)
        self._tok = AutoTokenizer.from_pretrained(adir if (adir and (adir / "tokenizer.json").exists()) else base)
        model = _load_base(base, kwargs, AutoModelForCausalLM)
        if adir:
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, str(adir), is_trainable=False)
            self.adapter_check = verify_adapter_loaded(model, adir)
            if not self.adapter_check["ok"]:
                raise RuntimeError(f"Adapter did not load completely: {self.adapter_check}")
            if os.environ.get("RECRUITSHIELD_LORA_DTYPE", "float32") == "bfloat16":  # optional speed setting; measured, not default
                for n, prm in model.named_parameters():
                    if "lora_" in n:
                        prm.data = prm.data.to(torch.bfloat16)
        self._model = model.eval()
        self.device_map = {str(k): str(v) for k, v in (getattr(model.get_base_model() if adir else model, "hf_device_map", None) or {}).items()}
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        if self.serialization is None:
            self.serialization = default_serialization(adir) if (adir or getattr(self._tok, "chat_template", None)) else "plain"
        self.load_seconds = round(time.perf_counter() - t0, 2)

    def _ctx(self, use_adapter: bool) -> Any:
        import contextlib

        if not use_adapter and hasattr(self._model, "disable_adapter"):
            return self._model.disable_adapter()
        return contextlib.nullcontext()

    def generate_with_stats(self, prompt: str, use_adapter: bool | None = None, max_new_tokens: int | None = None) -> dict[str, Any]:
        import time

        import torch
        from transformers import StoppingCriteria, StoppingCriteriaList

        self.ensure_loaded()
        use_adapter = (self.source == "adaption_trained") if use_adapter is None else use_adapter
        tok = self._tok
        assert self.serialization is not None
        ids = serialize(tok, prompt, self.serialization)
        prefix = PREFILL_TEXT if self.prefill else ""
        if prefix:  # identical for base and trained; the forced text is part of the returned output, never hidden
            ids = ids + list(tok(prefix, add_special_tokens=False)["input_ids"])
        input_ids = torch.tensor([ids], device=self._model.device)
        n_in = len(ids)
        cancel = self._cancel
        use_stop = bool(contract.GENERATION.get("stop_after_json_object"))

        class _Stop(StoppingCriteria):  # identical for every system; recorded in contract.GENERATION
            def __call__(self, input_ids: Any, scores: Any, **kw: Any) -> Any:
                if cancel.is_set():
                    return True
                if not use_stop or "}" not in tok.decode(input_ids[0][-1:]):  # cheap: full check only after a closing brace
                    return False
                return json_object_closed(prefix + tok.decode(input_ids[0][n_in:], skip_special_tokens=True))

        with self._lock:
            cancel.clear()
            if torch.cuda.is_available():
                torch.cuda.synchronize()
            t0 = time.perf_counter()
            with torch.inference_mode(), self._ctx(use_adapter):
                out = self._model.generate(input_ids=input_ids, attention_mask=torch.ones_like(input_ids),
                                           max_new_tokens=max_new_tokens or self.max_new_tokens, do_sample=False,
                                           stopping_criteria=StoppingCriteriaList([_Stop()]), pad_token_id=tok.pad_token_id)
            if torch.cuda.is_available():
                torch.cuda.synchronize()
            secs = time.perf_counter() - t0
            cancelled = cancel.is_set()
        new = out[0][n_in:]
        return {"text": prefix + str(tok.decode(new, skip_special_tokens=True)), "prompt_tokens": n_in, "output_tokens": int(new.shape[0]),
                "seconds": round(secs, 3), "adapter": use_adapter, "serialization": self.serialization, "prefill": bool(prefix), "cancelled": cancelled}

    def generate(self, prompt: str) -> str:
        if decoding_mode() == "schema":
            return str(self.generate_schema_guided(prompt)["text"])
        return str(self.generate_with_stats(prompt)["text"])

    def advise(self, req: InvestigationRequest, evidence_summary: str) -> ModelAdvice:
        return parse_model_output(self.generate(build_prompt(req, evidence_summary)), self.source)

    def complete(self, prompt: str) -> str:
        return self.generate(prompt)

    def base_view(self) -> _BaseView:
        return _BaseView(self)

    def generate_schema_guided(self, prompt: str, use_adapter: bool | None = None) -> dict[str, Any]:
        """Schema-guided slot decoding (opt-in: RECRUITSHIELD_DECODING=schema; a separate, labelled configuration).

        The fixed skeleton of every training completion is forced: the same 8 keys in the same order and JSON separators
        (all 1,622 training responses share it). Each enum field is filled with the model's own highest-probability VALID value
        (sequence log-probability over the allowed values). Spans, explanation and uncertainty are generated freely by the model
        with their own termination rule and budget. Free text is never repaired: if a span list does not parse or a budget runs
        out, the returned text is invalid and is reported as such. Targets observed Phase 4 failures: invalid status words,
        malformed span lists, runaway spans, empty output and prompt echo.
        """
        import time

        import torch

        self.ensure_loaded()
        use_adapter = (self.source == "adaption_trained") if use_adapter is None else use_adapter
        tok, model = self._tok, self._model
        assert self.serialization is not None
        ids = serialize(tok, prompt, self.serialization)
        n_prompt = len(ids)
        text = ""
        free_tokens = 0
        enum_scores: dict[str, dict[str, float]] = {}

        def put(s: str) -> None:
            nonlocal text
            ids.extend(tok(s, add_special_tokens=False)["input_ids"])
            text += s

        def choose(field: str, options: tuple[str, ...]) -> None:
            cand = [list(tok(o + '"', add_special_tokens=False)["input_ids"]) for o in options]
            k = max(len(c) for c in cand)
            pad = tok.pad_token_id if tok.pad_token_id is not None else 0
            batch = torch.tensor([ids + c + [pad] * (k - len(c)) for c in cand], device=model.device)
            with torch.inference_mode(), self._ctx(use_adapter):
                logits = model(input_ids=batch, attention_mask=(batch != -1).long(), logits_to_keep=k + 1).logits.float()
            lp = torch.log_softmax(logits, dim=-1)  # position j predicts token j+1 of the kept window
            scores = []
            for i, c in enumerate(cand):
                scores.append(sum(float(lp[i, j, t]) for j, t in enumerate(c)))
            enum_scores[field] = {o: round(sc, 4) for o, sc in zip(options, scores, strict=True)}
            put(options[max(range(len(options)), key=lambda i: scores[i])] + '"')

        def free(stop: Any, budget: int) -> bool:
            nonlocal free_tokens
            from transformers import StoppingCriteria, StoppingCriteriaList

            n0 = len(ids)
            cancel = self._cancel

            class _S(StoppingCriteria):
                def __call__(self, input_ids: Any, scores: Any, **kw: Any) -> Any:
                    return cancel.is_set() or stop(tok.decode(input_ids[0][n0:], skip_special_tokens=True)) is not None

            inp = torch.tensor([ids], device=model.device)
            with torch.inference_mode(), self._ctx(use_adapter):
                out = model.generate(input_ids=inp, attention_mask=torch.ones_like(inp), max_new_tokens=budget, do_sample=False,
                                     stopping_criteria=StoppingCriteriaList([_S()]), pad_token_id=tok.pad_token_id)
            seg = tok.decode(out[0][n0:], skip_special_tokens=True)
            free_tokens += int(out.shape[1] - n0)
            cut = stop(seg)
            put(seg if cut is None else seg[:cut])  # re-tokenized; text is exactly what the model produced up to the stop point
            return cut is not None

        with self._lock:
            self._cancel.clear()
            t0 = time.perf_counter()
            complete = True
            put(' {"risk_category": "')
            choose("risk_category", ("high_risk_indicator", "review_required", "no_major_indicators", "unresolved"))
            for d in ("company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization"):
                put(f', "{d}": "')
                choose(d, ("supported", "contradicted", "conflicting", "unresolved"))
            put(', "supporting_spans": [')
            complete &= free(_end_of_json_list, 256)
            put(', "explanation": "') if complete else None
            complete = complete and free(_end_of_json_string, 160)
            if complete:
                put(', "uncertainty": "')
                complete = free(_end_of_json_string, 96)
            if complete:
                put("}")
            secs = time.perf_counter() - t0
        return {"text": text, "prompt_tokens": n_prompt, "output_tokens": free_tokens, "forced_and_enum_tokens": len(ids) - n_prompt - free_tokens,
                "seconds": round(secs, 3), "adapter": use_adapter, "serialization": self.serialization, "decoding": "schema", "complete": complete,
                "enum_scores": enum_scores, "cancelled": self._cancel.is_set(), "prefill": False}

    def response_nll(self, prompt: str, response: str, mode: str, use_adapter: bool = True) -> float:
        """Mean negative log-likelihood of ``response`` given ``prompt`` under serialization ``mode`` (probe only)."""
        import torch

        self.ensure_loaded()
        p, t = serialize(self._tok, prompt, mode), target_ids(self._tok, response, mode)
        ids = torch.tensor([p + t], device=self._model.device)
        labels = ids.clone()
        labels[0, : len(p)] = -100
        with torch.inference_mode(), self._ctx(use_adapter):
            return float(self._model(input_ids=ids, labels=labels).loss)


class _BaseView:
    """The unadapted base model served from the same loaded weights (adapter disabled)."""

    source = "base_unadapted"

    def __init__(self, parent: LocalPeftAdvisor) -> None:
        self._p = parent

    def generate_with_stats(self, prompt: str, max_new_tokens: int | None = None) -> dict[str, Any]:
        return self._p.generate_with_stats(prompt, use_adapter=False, max_new_tokens=max_new_tokens)

    def complete(self, prompt: str) -> str:
        if decoding_mode() == "schema":
            return str(self._p.generate_schema_guided(prompt, use_adapter=False)["text"])
        return str(self.generate_with_stats(prompt)["text"])

    def cancel(self) -> None:
        self._p.cancel()

    def advise(self, req: InvestigationRequest, evidence_summary: str) -> ModelAdvice:
        return parse_model_output(self.complete(build_prompt(req, evidence_summary)), self.source)


def _load_base(base: str, kwargs: dict[str, Any], auto_causal: Any) -> Any:
    """Gemma 3 4B is multimodal on the Hub; the adapter targets the text-only class, so serve the text model."""
    from transformers import AutoConfig

    cfg = AutoConfig.from_pretrained(base)
    if getattr(cfg, "model_type", "") == "gemma3" and hasattr(cfg, "vision_config"):
        from transformers import Gemma3ForConditionalGeneration

        cg = Gemma3ForConditionalGeneration.from_pretrained(base, **kwargs)
        model = text_only_gemma3(cg)
        del cg
        return model
    return auto_causal.from_pretrained(base, **kwargs)


_ADVISOR_LOCK = __import__("threading").Lock()
_ADVISOR: list[Any] = []  # [advisor or None] once created


def configured_advisor() -> Advisor | None:
    """One advisor (and so one model in VRAM) per process, even when the first requests arrive concurrently."""
    with _ADVISOR_LOCK:
        if not _ADVISOR:
            if os.environ.get("RECRUITSHIELD_REMOTE_INFERENCE") == "1":
                from .remote import RemotePeftAdvisor
                _ADVISOR.append(RemotePeftAdvisor())
                return _ADVISOR[0]
            ckpt = os.environ.get("RECRUITSHIELD_ADAPTION_CHECKPOINT")
            _ADVISOR.append(None if not ckpt or not Path(ckpt).exists() else
                            LocalPeftAdvisor(Path(ckpt), os.environ.get("RECRUITSHIELD_ADAPTION_BASE_MODEL"),
                                             load_in_4bit=os.environ.get("RECRUITSHIELD_ADAPTION_4BIT") == "1"))
        return _ADVISOR[0]


def _reset_configured_advisor() -> None:  # tests only
    with _ADVISOR_LOCK:
        _ADVISOR.clear()


configured_advisor.cache_clear = _reset_configured_advisor  # type: ignore[attr-defined]  # keeps the lru_cache-era test API
