import spaces
import os
import hashlib
from pathlib import Path

import gradio as gr
from huggingface_hub import snapshot_download

from recruitshield.adaption.inference import (
    LocalPeftAdvisor,
    build_prompt,
    parse_model_output,
    serialize,
)
from recruitshield.core.schemas import InvestigationRequest

os.environ["RECRUITSHIELD_PROMPT_FORMAT"] = "training_aligned"
os.environ["RECRUITSHIELD_ADAPTION_SERIALIZATION"] = "chat"
os.environ["RECRUITSHIELD_DECODING"] = "free"
os.environ["RECRUITSHIELD_JSON_PREFILL"] = "0"
os.environ["RECRUITSHIELD_COMPUTE_DTYPE"] = "bfloat16"

BASE_MODEL = "google/gemma-3-4b-pt"
ADAPTER_REPO = "hail28/RecruitShield-Gemma3-4B-Adapter"

adapter_path = Path(snapshot_download(
    repo_id=ADAPTER_REPO,
    token=os.environ["HF_TOKEN"],
))

for line in (adapter_path / "SHA256SUMS").read_text().splitlines():
    expected, name = line.split(maxsplit=1)
    name = name.lstrip("*")
    actual = hashlib.sha256(
        (adapter_path / name).read_bytes()
    ).hexdigest()
    if actual.lower() != expected.lower():
        raise RuntimeError("Checkpoint integrity failure")

advisor = LocalPeftAdvisor(
    checkpoint=adapter_path,
    base_model=BASE_MODEL,
    load_in_4bit=True,
    max_new_tokens=384,
    serialization="chat",
)

advisor.ensure_loaded()

@spaces.GPU(duration=60)
def investigate(job_text, recruiter_message, company_name, vacancy_title):
    fields = [job_text, recruiter_message, company_name, vacancy_title]

    if sum(len(x or "") for x in fields) > 12000:
        raise gr.Error("Input exceeds the permitted length.")

    if not (job_text.strip() or recruiter_message.strip()):
        raise gr.Error("Enter a job listing or recruiter message.")

    req = InvestigationRequest(
        job_text=job_text,
        recruiter_message=recruiter_message,
        company_name=company_name or None,
        vacancy_title=vacancy_title or None,
        live_providers=False,
    )

    prompt = build_prompt(req, "", fmt="training_aligned")

    if len(serialize(advisor._tok, prompt, "chat")) > 4096:
        raise gr.Error("Input exceeds the token limit.")

    result = advisor.generate_with_stats(prompt)
    raw = result["text"]

    try:
        advice = parse_model_output(raw, "adaption_trained")
        parsed = advice.model_dump()
    except (TypeError, ValueError):
        parsed = {"parse_ok": False, "error": "Invalid model output"}

    return raw, {
        "assessment": parsed,
        "generation": {
            k: v for k, v in result.items() if k != "text"
        },
        "adapter_verified": advisor.adapter_check["ok"],
        "mode": "Model advisory only",
    }

with gr.Blocks(title="RecruitShield") as demo:
    gr.Markdown(
        "# RECRUITSHIELD\n"
        "Adaption-trained Gemma 3 4B | Recruitment Risk Intelligence\n\n"
        "Research demonstration. Use synthetic or redacted inputs only. "
        "Model advice is not independent verification or a final fraud verdict."
    )

    job = gr.Textbox(label="Job description", lines=5)
    message = gr.Textbox(label="Recruiter communication", lines=5)
    company = gr.Textbox(label="Company name")
    vacancy = gr.Textbox(label="Vacancy title")

    run = gr.Button("Analyze recruitment case", variant="primary")

    raw = gr.Textbox(label="Raw trained-model response", lines=12)
    structured = gr.JSON(label="Structured model advice")

    run.click(
        investigate,
        inputs=[job, message, company, vacancy],
        outputs=[raw, structured],
        concurrency_limit=1,
        api_name=False,
    )

import hmac

@spaces.GPU(duration=60)
def remote_generate(prompt):
    result = advisor.generate_with_stats(prompt)
    return {
        "text": result["text"],
        "adapter_verified": bool(advisor.adapter_check["ok"]),
        "adapter": result["adapter"],
        "cancelled": result["cancelled"],
        "seconds": result["seconds"],
        "serialization": result["serialization"],
    }

def authenticated_inference(prompt, api_key):
    expected = os.environ.get("RECRUITSHIELD_REMOTE_API_KEY", "")

    if not expected or not hmac.compare_digest(
        str(api_key).encode(), expected.encode()
    ):
        raise gr.Error("Unauthorized")

    if not isinstance(prompt, str) or len(prompt) > 16000:
        raise gr.Error("Invalid input length")

    if len(serialize(advisor._tok, prompt, "chat")) > 4096:
        raise gr.Error("Input exceeds token limit")

    return remote_generate(prompt)

with demo:
    remote_prompt = gr.Textbox(visible=False)
    remote_key = gr.Textbox(visible=False, type="password")
    remote_output = gr.JSON(visible=False)
    remote_button = gr.Button(visible=False)

    remote_button.click(
        authenticated_inference,
        inputs=[remote_prompt, remote_key],
        outputs=remote_output,
        api_name="remote_inference",
        concurrency_limit=1,
        api_visibility="undocumented",
    )

demo.queue(max_size=8).launch()

