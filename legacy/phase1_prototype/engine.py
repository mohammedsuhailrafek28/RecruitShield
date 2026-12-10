import re
from urllib.parse import urlparse
from collections import defaultdict

def assess(case):
    text=case.get('text','')
    rules={'advance_fee':r'(?i)(?:pay|deposit|transfer).{0,65}(?:registration fee|security deposit|training fee|processing fee)|(?:registration fee|security deposit).{0,40}(?:required|mandatory)', 'credential_request':r'(?i)(?:share|send|provide).{0,40}(?:otp|password|bank pin)', 'guaranteed_selection':r'(?i)guaranteed (?:selection|job)|no interview required'}
    signals=[]
    for kind, pattern in rules.items():
        m=re.search(pattern,text)
        if m: signals.append({'kind':kind,'quote':m.group(),'source':'user submission'})
    groups=defaultdict(list)
    for item in case.get('evidence',[]):
        claim=item.get('claim'); origin=item.get('origin','').strip().lower()
        if claim in ('company','vacancy','recruiter','authorization'):
            groups[claim].append((origin,item))
    claims={}
    for claim in ('company','vacancy','recruiter','authorization'):
        entries=groups[claim]; origins={o for o,i in entries if o}; st={i.get('stance') for o,i in entries if o}
        status='conflicting' if {'supports','contradicts'}<=st else 'contradicted' if 'contradicts' in st else 'reported_support' if 'supports' in st else 'unresolved'
        claims[claim]={'status':status,'declared_origins':len(origins),'observations':len(entries)}
    salary=case.get('salary',{}); comparison=None
    try:
        amount=float(salary['amount']); low=float(salary['low']); high=float(salary['high'])
        if 0<=low<=high and amount>=0: comparison={'amount':amount,'range':[low,high],'outside_range':not low<=amount<=high,'note':'User supplied comparable monthly INR figures; anomaly is not fraud evidence.'}
    except (KeyError,ValueError,TypeError): pass
    risk='high_risk_indicator' if any(s['kind'] in ('advance_fee','credential_request') for s in signals) else 'review_required' if signals or any(v['status'] in ('contradicted','conflicting') for v in claims.values()) else 'unresolved'
    return {'decision':risk,'signals':signals,'claims':claims,'salary':comparison,'model':'rules-only prototype; no trained model loaded','next_steps':['Confirm vacancy on the official careers page.','Confirm recruiter authorization through independently obtained company contact details.','Do not share credentials or pay recruitment fees before independent verification.'],'limitations':['Evidence is user-supplied, not independently fetched.','Declared origins are not verified and do not establish authenticity.','No absence of signals guarantees safety.']}
