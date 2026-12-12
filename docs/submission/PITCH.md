# RecruitShield: pitch (AI BuildFest 2026, Track 01, PS01)

> Every number in this pitch comes from a committed report. The model results are on a **selected 50-case subset of a
> frozen, synthetic, developer-authored benchmark**. They show how the design behaves; they are **not** real-world accuracy.

## One line

RecruitShield investigates a recruitment offer the way a careful analyst would. It checks the company, the vacancy, the
recruiter and the recruiter's authority separately, and it lets a fine-tuned model raise the alarm only when the model
can quote the scam from the message.

## 60-second version

Recruitment scams rarely invent a company. They borrow a real one. A genuine employer and a genuine vacancy are used to
make a fake recruiter look legitimate, and a scam score that looks at the advert alone cannot see that.

RecruitShield asks four separate questions:

- Does the company exist?
- Does the vacancy exist?
- Is the recruiter who they claim to be?
- Is that recruiter authorised to hire for this role?

Evidence for one question never counts for another. Ten copies of one listing count as one source, and "not enough
evidence" is a real answer, never a guess.

Deterministic rules decide by default. On top of them sits a Gemma 3 4B model that we fine-tuned with Adaption
AutoScientist on 1,622 controlled, fictional cases. It runs locally on an 8 GB laptop GPU. It may raise risk only by
quoting the suspicious mechanism word for word from the submitted text, and it can never lower a verdict or vouch for
anyone.

The results come from a 50-case slice of our frozen synthetic benchmark:

- The rules alone caught **0 of 20** scams written in unfamiliar wording. The guarded hybrid caught **13 of 20**.
- It wrongly escalated **0 of 20** legitimate-but-unusual offers.
- It still abstained on **10 of 10** cases with missing evidence.
- Every one of the model's **13** verdict changes was correct.

## Three-minute version (structure)

1. **The problem (30 s).** Someone receives a "selected for Machine Learning Intern" message from a real steel company,
   asking them to deposit a cheque and forward the balance. The company is real; the recruiter is not.
   Posting-level detectors (the EMSCAD line of work) classify the advert, which here is genuine.
2. **The idea (40 s).** Four identity questions; copies collapse into one origin; abstention as an output.
   Show the workspace: company and vacancy supported, recruiter contradicted.
3. **The model, kept on a leash (40 s).**
   - The base Gemma model produced **0/50** valid outputs on our contract.
   - The Adaption-trained adapter produced **50/50** valid outputs and on its own matched the benchmark label in **49/50**.
   - We still do not let it decide. It can only escalate with a verbatim, mechanism-bearing quote (safeguards E1–E6).
   - Show demo case 07 live: rules say "insufficient evidence"; the model quotes the cheque sentence; the final verdict is
     "high-risk indicators", with the quote.
4. **The evidence (40 s).**
   - Rules 30/50; trained model alone 49/50; deployed hybrid 43/50.
   - Unseen mechanisms flagged: 0/20, 19/20 and 13/20 respectively.
   - 0/20 false escalations on hard negatives; 10/10 abstention on missing evidence.
   - 13 model-driven changes, all correct; paired exact McNemar test, hybrid vs rules, p = 0.0002.
   - The configuration was fixed on development cases before the frozen run. The safeguard declined 6 of the model's 19
     catches because its quotes were not verbatim, which is the price of never escalating on invented evidence.
5. **Honesty (30 s).** The benchmark is synthetic and we wrote it. 82 frozen cases are not yet model-evaluated. Adaption's
   98% win rate is a preference metric, not accuracy. Real-world validation is next.

## Closing line

"Not every path leads to opportunity. RecruitShield shows which parts of the path hold up, which do not, and which nobody
has checked yet."
