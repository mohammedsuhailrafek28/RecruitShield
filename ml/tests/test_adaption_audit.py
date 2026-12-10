import json

from recruitshield_ml.adaption_data.audit import audit, language_profile, write_artifact

BASE = ("A recruiter named Kavya from Orbitline Textiles messages a candidate about a junior merchandiser role in Tiruppur, asks to "
        "schedule a phone screen next week and shares the official careers page link for reference.")


def row(sid, prompt, risk="review_required", resp_extra="", dims=None, spans=None):
    t = {"scenario_id": sid, "risk_category": risk, "provenance": "synthetic",
         "identity": dims or {"company_existence": "supported", "vacancy_existence": "supported", "recruiter_identity": "unresolved", "recruiter_authorization": "unresolved"},
         "supporting_spans": spans if spans is not None else ["junior merchandiser role"], "rationale": resp_extra}
    return {"instruction": prompt, "response": json.dumps(t)}


def test_language_profile():
    assert language_profile("Poštovani kandidate, za ovo radno mjesto je potrebno da uplatite naknadu za prijavu.")["lang"] == "croatian_likely"
    assert language_profile(BASE)["lang"] == "english"


def test_audit_flags_and_artifact(tmp_path):
    rows = [
        row("s1", BASE),
        row("s1", BASE.replace("schedule a phone screen", "pay a training fee of 2,000 rupees before"), risk="high_risk_indicator", spans=["pay a training fee"]),
        row("s2", "Poštovani kandidate, za radno mjesto je potrebno da uplatite naknadu od 50 eura za prijavu u tvrtka sustav.", spans=[]),
        row("s3", BASE.replace("Kavya", "Ravi"), resp_extra="This company is fake and the recruiter is a scammer."),
        row("s4", BASE.replace("Kavya", "Hema") + " ", resp_extra="No website was found, therefore this is clearly a fraud."),
        row("s5", BASE.replace("Kavya", "Asha"), resp_extra="The offer is definitely legitimate."),
        row("s6", BASE),  # exact duplicate of row 0 (different scenario)
        row("s7", "Kindly pay the registration fee of Rs 1500 to confirm your interview slot with our hiring desk today.", risk="unresolved", spans=["registration fee"]),
        row("s8", BASE.replace("Kavya", "Ilango"), dims={"company_existence": "supported", "vacancy_existence": "supported", "recruiter_identity": "contradicted", "recruiter_authorization": "verified"}),
        row("s9", BASE.replace("Kavya", "Meena"), spans=["not in the prompt at all"]),
    ]
    src = tmp_path / "export.jsonl"
    src.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    before = src.read_bytes()
    rep, acc, rej = audit(src)
    assert rep["source_unmodified"] and src.read_bytes() == before
    rr = rep["rejection_reasons"]
    for key in ("croatian_language_detected", "unsupported_fraud_conclusion", "missing_evidence_treated_as_fraud", "unsupported_legitimacy_conclusion",
                "exact_duplicate", "label_inconsistent:high_indicator_labelled_unresolved", "label_inconsistent:authorized_but_recruiter_contradicted",
                "evidence_span_not_in_prompt"):
        assert rr.get(key, 0) >= 1, key
    assert {r["index"] for r in acc} == {0, 1}
    assert rep["counterfactual"]["groups_with_partner"] == 1 and rep["accepted_meets_sft_minimum"] is False
    out = tmp_path / "validated"
    write_artifact(rep, acc, rej, out)
    assert len((out / "accepted_all.jsonl").read_text().splitlines()) == 2
    assert (out / "adaption_upload_all_accepted.csv").read_text().startswith("instruction,response")
    assert src.read_bytes() == before


def test_benchmark_contamination_detected(tmp_path):
    from recruitshield_ml.adaption_data import audit as mod
    bench = [json.loads(line) for line in mod.BENCH.read_text().splitlines()]
    leaked = bench[0]["request"]["job_text"] + " " + bench[0]["request"].get("recruiter_message", "")
    src = tmp_path / "x.jsonl"
    src.write_text(json.dumps(row("z1", leaked, spans=[])) + "\n", encoding="utf-8")
    rep, acc, _ = audit(src)
    assert rep["benchmark_contamination_rows"] == 1 and not acc
