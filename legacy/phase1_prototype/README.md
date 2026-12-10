# RecruitShield — phase 1 prototype
Python 3.10+; no external dependencies. Run `python app.py` and open http://127.0.0.1:8765. Run `python -m unittest -v` for tests.

This is a rules-only prototype, not a trained classifier or an independent verification service. Evidence and monthly INR salary ranges are manually entered. Source origins are declared by the user and not automatically inferred. Never treat the absence of a warning as proof of safety. Do not enter private identifiers or credentials.

## Adaption plan
Open Invent a Dataset and use the prompt in adaption_prompt.txt. Review generated data before training; keep paired scenarios and their variants in the same split. Hold out real, independently labelled examples before augmentation. Open Train with AutoScientist to inspect supported formats, models, budgets, and export options. Do not start paid jobs until credits and limits are confirmed. No platform API, checkpoint, or training has been verified in this prototype.
