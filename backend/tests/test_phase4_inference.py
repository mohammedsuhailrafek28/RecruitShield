"""Phase 4: text-only Gemma 3 extraction, complete adapter attachment, identical base/trained serving, JSON stop rule.

The heavy tests build a tiny random Gemma 3 (no download) and skip when torch/transformers/peft are not installed."""

import json
import shutil
from pathlib import Path

import pytest

from recruitshield.adaption import adapter
from recruitshield.adaption.inference import _adapter_dir_of, default_serialization, json_object_closed

ROOT = Path(__file__).resolve().parents[2]
REAL = ROOT / "models" / "adaption" / "38df1a96"
MODS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def test_json_stop_rule_is_string_aware():
    assert json_object_closed('{"a": "x}y", "b": {"c": 1}} and then rambling')
    assert not json_object_closed('{"a": {"b": 1}')
    assert not json_object_closed("no json here")
    assert json_object_closed('Sure: {"risk_category": "unresolved"}')


def test_zstd_export_is_refused_with_instructions(tmp_path):
    p = tmp_path / "export.tgz"
    p.write_bytes(b"\x28\xb5\x2f\xfd" + b"\0" * 16)
    with pytest.raises(ValueError, match="zstd"):
        _adapter_dir_of(p)
    assert adapter.inspect_checkpoint(p)["is_lora_adapter"] is None


def test_serialization_default_order(tmp_path, monkeypatch):
    monkeypatch.delenv("RECRUITSHIELD_ADAPTION_SERIALIZATION", raising=False)
    assert default_serialization(tmp_path) == "chat"
    (tmp_path / "rs_serialization.json").write_text(json.dumps({"selected": "plain"}))
    assert default_serialization(tmp_path) == "plain"
    monkeypatch.setenv("RECRUITSHIELD_ADAPTION_SERIALIZATION", "chat_double_bos")
    assert default_serialization(tmp_path) == "chat_double_bos"


def _tiny(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("peft")
    tr = pytest.importorskip("transformers")
    if not hasattr(tr, "Gemma3ForConditionalGeneration"):
        pytest.skip("transformers without Gemma 3")
    from peft import LoraConfig, get_peft_model
    from transformers import Gemma3Config, Gemma3ForCausalLM, Gemma3ForConditionalGeneration

    from recruitshield.adaption.inference import text_only_gemma3

    tc = dict(vocab_size=512, hidden_size=64, intermediate_size=128, num_hidden_layers=4, num_attention_heads=2, num_key_value_heads=1,
              head_dim=32, sliding_window=8, max_position_embeddings=256)
    vc = dict(hidden_size=32, intermediate_size=64, num_hidden_layers=1, num_attention_heads=2, image_size=28, patch_size=14)
    torch.manual_seed(0)
    cfg = Gemma3Config(text_config=tc, vision_config=vc, mm_tokens_per_image=4)
    cg = Gemma3ForConditionalGeneration(cfg).eval()
    x = torch.randint(5, 500, (1, 16))
    with torch.no_grad():
        ref = cg(input_ids=x).logits
    txt = text_only_gemma3(cg)
    ref_model = Gemma3ForCausalLM(cg.config.text_config).eval()
    ref_model.load_state_dict(txt.state_dict())
    pm = get_peft_model(ref_model, LoraConfig(r=4, lora_alpha=8, target_modules=MODS, task_type="CAUSAL_LM", init_lora_weights=False))
    with torch.no_grad():
        want = pm(input_ids=x).logits
    d = tmp_path / "adapter"
    pm.save_pretrained(d)
    return torch, cfg, txt, x, ref, want, d


def test_text_only_extraction_matches_and_adapter_attaches_fully(tmp_path):
    torch, cfg, txt, x, ref, want, d = _tiny(tmp_path)
    from peft import PeftModel
    from transformers import Gemma3ForCausalLM

    from recruitshield.adaption.inference import verify_adapter_loaded

    assert isinstance(txt, Gemma3ForCausalLM)
    assert txt.lm_head.weight.data_ptr() == txt.model.embed_tokens.weight.data_ptr()
    with torch.no_grad():
        assert torch.allclose(txt(input_ids=x).logits, ref, atol=1e-5)
    m = PeftModel.from_pretrained(txt, str(d), is_trainable=False).eval()
    chk = verify_adapter_loaded(m, d)
    assert chk["ok"] and chk["n_missing"] == 0 and chk["lora_modules_attached"] == 4 * 7
    with torch.no_grad():
        got = m(input_ids=x).logits
        with m.disable_adapter():
            base = m(input_ids=x).logits
    assert torch.allclose(got, want, atol=1e-5)  # adapter applied exactly as trained
    assert torch.allclose(base, ref, atol=1e-5)  # disabled adapter == unadapted base model
    assert (got - base).abs().max() > 1e-3


def test_multimodal_layout_would_silently_drop_the_adapter(tmp_path):
    """Negative control: the reason text_only_gemma3 exists. PEFT only warns; verify_adapter_loaded catches it."""
    torch, cfg, txt, x, ref, want, d = _tiny(tmp_path)
    from peft import PeftModel
    from transformers import Gemma3ForConditionalGeneration

    from recruitshield.adaption.inference import verify_adapter_loaded

    m = PeftModel.from_pretrained(Gemma3ForConditionalGeneration(cfg).eval(), str(d))
    assert not verify_adapter_loaded(m, d)["ok"]


@pytest.mark.skipif(not (REAL / "tokenizer.json").exists(), reason="real adapter export not present (gitignored)")
def test_real_adapter_tokenizer_serializations():
    tr = pytest.importorskip("transformers")
    from recruitshield.adaption.inference import SERIALIZATIONS, serialize, target_ids

    tok = tr.AutoTokenizer.from_pretrained(REAL)
    got = {m: tok.decode(serialize(tok, "Hello", m)) for m in SERIALIZATIONS}
    assert got == {"chat": "<bos>[INST] Hello [/INST]", "chat_double_bos": "<bos><bos>[INST] Hello [/INST]", "plain": "<bos>Hello", "plain_nl": "<bos>Hello\n"}
    assert tok.decode(target_ids(tok, "{}", "chat")) == " {} <eos>"
    cfg = json.loads((REAL / "adapter_config.json").read_text())
    assert cfg["r"] == 32 and cfg["lora_alpha"] == 64 and sorted(cfg["target_modules"]) == sorted(MODS)


def test_status_reports_real_adapter_honestly(tmp_path, monkeypatch):
    d = tmp_path / "ckpt"
    d.mkdir()
    (d / "adapter_config.json").write_text(json.dumps({"base_model_name_or_path": "x/base", "peft_type": "LORA", "r": 32, "lora_alpha": 64}))
    (d / "adapter_model.safetensors").write_bytes(b"\0")
    monkeypatch.setenv("RECRUITSHIELD_ADAPTION_CHECKPOINT", str(d))
    out = adapter.trained_model_output()
    assert "r=32" in out.detail and "alpha=64" in out.detail
    shutil.rmtree(d)


# ---------------------------------------------------------------- Phase 4B
def test_training_aligned_prompt_matches_training_rows_and_keeps_submitted_facts():
    from recruitshield.adaption.inference import TRAINING_EVIDENCE_NOTE, build_prompt
    from recruitshield.core.schemas import InvestigationRequest

    case = json.loads((ROOT / "demo" / "cases" / "01_genuine_company_impersonating_recruiter.json").read_text())
    req = InvestigationRequest.model_validate(case["request"])
    p = build_prompt(req, "- [official_website/user_reported] company_existence: supports â€” x", fmt="training_aligned")
    assert TRAINING_EVIDENCE_NOTE in p and "(none beyond the case material)" in p
    assert "/user_reported]" not in p and ": supports â€”" not in p  # no rules-engine evidence lines
    assert "ravi.menon@harlowe-instruments-careers.example" in p and "nobody named Ravi Menon" in p
    old = build_prompt(req, "- [official_website/user_reported] company_existence: supports â€” x", fmt="evidence_lines")
    assert "/user_reported]" in old  # the Phase 4 format is still reproducible


def test_training_rows_never_contained_evidence_lines():
    f = ROOT / "data" / "scenarios" / "v2" / "dataset_final_train.jsonl"
    if not f.exists():
        pytest.skip("final dataset not present (gitignored)")
    assert not any("- [" in json.loads(x)["instruction"] for x in f.read_text(encoding="utf-8").splitlines() if x.strip())


@pytest.mark.skipif(not (REAL / "tokenizer.json").exists(), reason="real adapter tokenizer not present (gitignored)")
def test_cancel_prefill_and_lock_on_tiny_model(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    pytest.importorskip("peft")
    from peft import LoraConfig, get_peft_model
    from transformers import Gemma3Config, Gemma3ForCausalLM, Gemma3ForConditionalGeneration

    from recruitshield.adaption.inference import PREFILL_TEXT, LocalPeftAdvisor, text_only_gemma3

    tc = dict(vocab_size=262208, hidden_size=32, intermediate_size=64, num_hidden_layers=2, num_attention_heads=2, num_key_value_heads=1,
              head_dim=16, sliding_window=8, max_position_embeddings=2048, query_pre_attn_scalar=16)
    vc = dict(hidden_size=32, intermediate_size=64, num_hidden_layers=1, num_attention_heads=2, image_size=28, patch_size=14)
    torch.manual_seed(0)
    cg = Gemma3ForConditionalGeneration(Gemma3Config(text_config=tc, vision_config=vc, mm_tokens_per_image=4))
    cg.save_pretrained(tmp_path / "base")
    ref = Gemma3ForCausalLM(cg.config.text_config)
    ref.load_state_dict(text_only_gemma3(cg).state_dict())
    ad = tmp_path / "adapter"
    get_peft_model(ref, LoraConfig(r=4, lora_alpha=8, target_modules=MODS, task_type="CAUSAL_LM", init_lora_weights=False)).save_pretrained(ad)
    for f in ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "chat_template.jinja"):
        shutil.copy(REAL / f, ad / f)
    adv = LocalPeftAdvisor(ad, str(tmp_path / "base"), serialization="chat", max_new_tokens=12)
    a = adv.generate_with_stats("Hello")
    assert a["output_tokens"] <= 12 and not a["cancelled"] and adv.adapter_check["ok"]
    adv.prefill = True
    b = adv.generate_with_stats("Hello")
    assert b["text"].startswith(PREFILL_TEXT) and b["prefill"]
    adv.cancel()  # a cancel requested before a call must not leak into the next generation
    c = adv.generate_with_stats("Hello")
    assert not c["cancelled"]
    import threading
    import time

    stopped = {}
    adv.prefill = False
    t = threading.Thread(target=lambda: stopped.update(adv.generate_with_stats("Hello", max_new_tokens=1500)))
    t.start()
    time.sleep(1.0)
    adv.cancel()  # what the pipeline does when RECRUITSHIELD_MODEL_TIMEOUT_S expires
    t.join(120)
    assert stopped["cancelled"] and stopped["output_tokens"] < 1500


def _tiny_advisor(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("peft")
    if not (REAL / "tokenizer.json").exists():
        pytest.skip("real adapter tokenizer not present (gitignored)")
    from peft import LoraConfig, get_peft_model
    from transformers import Gemma3Config, Gemma3ForCausalLM, Gemma3ForConditionalGeneration

    from recruitshield.adaption.inference import LocalPeftAdvisor, text_only_gemma3

    tc = dict(vocab_size=262208, hidden_size=32, intermediate_size=64, num_hidden_layers=2, num_attention_heads=2, num_key_value_heads=1,
              head_dim=16, sliding_window=8, max_position_embeddings=4096, query_pre_attn_scalar=16)
    vc = dict(hidden_size=32, intermediate_size=64, num_hidden_layers=1, num_attention_heads=2, image_size=28, patch_size=14)
    torch.manual_seed(1)
    cg = Gemma3ForConditionalGeneration(Gemma3Config(text_config=tc, vision_config=vc, mm_tokens_per_image=4))
    cg.save_pretrained(tmp_path / "base")
    ref = Gemma3ForCausalLM(cg.config.text_config)
    ref.load_state_dict(text_only_gemma3(cg).state_dict())
    ad = tmp_path / "adapter"
    get_peft_model(ref, LoraConfig(r=4, lora_alpha=8, target_modules=MODS, task_type="CAUSAL_LM", init_lora_weights=False)).save_pretrained(ad)
    for f in ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "chat_template.jinja"):
        shutil.copy(REAL / f, ad / f)
    adv = LocalPeftAdvisor(ad, str(tmp_path / "base"), serialization="chat")
    adv.ensure_loaded()
    return torch, adv


def _script_generate(adv, torch, segments):
    """Replace model.generate with a script: each call appends the tokens of the next segment (simulates model text)."""
    queue = list(segments)

    def fake_generate(input_ids, max_new_tokens, **kw):
        seg = queue.pop(0)
        new = adv._tok(seg, add_special_tokens=False)["input_ids"][:max_new_tokens]
        return torch.cat([input_ids, torch.tensor([new], device=input_ids.device)], dim=1)

    adv._model.generate = fake_generate
    return queue


def test_schema_guided_enum_choice_is_the_models_argmax(tmp_path):
    torch, adv = _tiny_advisor(tmp_path)
    from recruitshield.adaption import contract
    from recruitshield.adaption.inference import serialize

    _script_generate(adv, torch, ['"Please pay the joining fee today."] trailing', 'It asks for a fee." more', 'Company unverified." x'])
    out = adv.generate_schema_guided("Hello case")
    obj = json.loads(out["text"])
    assert out["complete"] and contract.validate_output(obj) == []
    assert list(obj) == ["risk_category", "company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization",
                         "supporting_spans", "explanation", "uncertainty"]
    assert obj["supporting_spans"] == ["Please pay the joining fee today."] and obj["explanation"] == "It asks for a fee."
    # brute force: full-sequence log-probabilities of each risk option after the forced prefix
    ids = serialize(adv._tok, "Hello case", "chat") + adv._tok(' {"risk_category": "', add_special_tokens=False)["input_ids"]
    best, best_lp = None, None
    for o in ("high_risk_indicator", "review_required", "no_major_indicators", "unresolved"):
        c = adv._tok(o + '"', add_special_tokens=False)["input_ids"]
        with torch.no_grad():
            lp = torch.log_softmax(adv._model(input_ids=torch.tensor([ids + c], device=adv._model.device)).logits.float(), -1)[0]
        tot = sum(float(lp[len(ids) + j - 1, t]) for j, t in enumerate(c))
        assert abs(tot - out["enum_scores"]["risk_category"][o]) < 1e-2
        if best_lp is None or tot > best_lp:
            best, best_lp = o, tot
    assert obj["risk_category"] == best


def test_schema_guided_never_repairs_unterminated_free_text(tmp_path):
    torch, adv = _tiny_advisor(tmp_path)
    from recruitshield.adaption import contract

    _script_generate(adv, torch, ['"a span that never closes, "another'])
    out = adv.generate_schema_guided("Hello case")
    assert not out["complete"]
    assert contract.extract_json(out["text"]) is None or contract.validate_output(contract.extract_json(out["text"]))
    assert contract.validate_output(contract.extract_json(out["text"])) != []


def test_schema_guided_invalid_span_list_stays_invalid(tmp_path):
    torch, adv = _tiny_advisor(tmp_path)
    from recruitshield.adaption import contract

    _script_generate(adv, torch, ['"one" "two"] x', 'Because." x', 'None." x'])  # missing comma between spans: malformed list
    out = adv.generate_schema_guided("Hello case")
    assert contract.extract_json(out["text"]) is None  # whole object fails to parse; reported as invalid, not fixed
