from __future__ import annotations
from collections import Counter, defaultdict

def _score_group(results):
    counts=Counter(r.outcome for r in results)
    applicable=sum(1 for r in results if r.outcome!='NOT_APPLICABLE')
    evaluated=counts['PASS']+counts['FAIL']+counts['PARTIAL']
    posture=round(((counts['PASS']+0.5*counts['PARTIAL'])/evaluated*100),2) if evaluated else 0.0
    coverage=round((evaluated/applicable*100),2) if applicable else 0.0
    evaluated_conf=[r.confidence for r in results if r.outcome in {'PASS','FAIL','PARTIAL'}]
    confidence=round(sum(evaluated_conf)/len(evaluated_conf),2) if evaluated_conf else 0.0
    return {'catalogue':len(results),'applicable':applicable,'not_applicable':counts['NOT_APPLICABLE'],'evaluated':evaluated,
            'posture':posture,'evidence_coverage':coverage,'confidence':confidence,'counts':dict(sorted(counts.items())),
            'reconciled':sum(counts.values())==len(results)}

def score(results):
    overall=_score_group(results)
    groups=defaultdict(list)
    for r in results: groups[r.domain].append(r)
    overall['domains']={name:_score_group(items) for name,items in sorted(groups.items())}
    return overall
