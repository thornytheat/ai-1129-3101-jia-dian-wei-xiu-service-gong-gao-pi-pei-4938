from collections import Counter
from dataclasses import replace
from math import isfinite

from .contracts import RemedyChoice, Selection
from .scoring import utility, postprocess

BUSINESS_MIX=0.82
REPEAT_COST=0.015


def scored(shop_rule,request):
    strength,new_evidence=utility(shop_rule.business_row,request.fault_requirements,shop_rule.evidence)
    if not isfinite(strength) or not 0<=strength<=1+1e-10:
        raise ValueError(f'业务得分超出范围 {shop_rule.key}')
    combined=BUSINESS_MIX*strength+(1-BUSINESS_MIX)*shop_rule.relevance
    return RemedyChoice(shop_rule.key,shop_rule.title,shop_rule.group,shop_rule.revision,combined,
                  shop_rule.relevance,strength,{**shop_rule.evidence,**new_evidence})


def marginal(remedy,counts):
    repeats=counts[remedy.group]
    return remedy.score-REPEAT_COST*min(repeats,2)


def select(request,eligible):
    remaining=[scored(shop_rule,request) for shop_rule in eligible.admitted]
    groups=Counter()
    ordered=[]
    while remaining:
        best=min(remaining,key=lambda remedy:(-marginal(remedy,groups),-remedy.utility,remedy.key))
        score=marginal(best,groups)
        ordered.append(replace(best,score=score,evidence={**best.evidence,'same_source_before':groups[best.group]}))
        groups[best.group]+=1
        remaining.remove(best)
    top=tuple(ordered[:request.top_k]); alternatives=tuple(ordered[request.top_k:])
    shop_rule=postprocess(top,request.fault_requirements)
    return Selection(top,alternatives,shop_rule)


def text_baseline(eligible,recall,top_k):
    allowed={remedy.key for remedy in eligible.admitted}
    return [key for key in recall.channels.get('text',()) if key in allowed][:top_k]


TRADEOFF_FIELDS = (('work_minutes', 'estimated_work_min'),
 ('serial_span', 'notice_serial_coverage'))


def shortlist_tradeoffs(selection):
    cards=[]
    offering=selection.ordered
    for idea in offering:
        entry={'candidate':idea.key,'group':idea.group}
        for key, label in TRADEOFF_FIELDS:
            entry[label]=idea.evidence[key]
        entry['rank_score']=round(idea.score,6)
        entry['business_weight']=round(idea.utility,6)
        cards.append(entry)
    if not offering:
        return {'leading':None,'score_margin':None,'review_options':[]}
    lead,*remaining=offering
    margin=max(0,lead.score-remaining[0].score) if remaining else None
    return {'leading':lead.key,'score_margin':round(margin,6) if margin is not None else None,
            'review_options':cards,'fallback_sources':sorted({remedy.group for remedy in remaining if remedy.group!=lead.group})}
