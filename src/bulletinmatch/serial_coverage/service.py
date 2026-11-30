from collections import Counter

from .contracts import SerialDecision, Eligibility
from .rules import screen, collection_requirements


def assess(request,view,recall):
    by_key={notice.key:notice for notice in view.rows}
    admitted=[]
    rejected=[]
    seen=set()
    for specimen in recall.results:
        if specimen.key in seen:
            raise ValueError(f'重复候选 {specimen.key}')
        entry=by_key.get(specimen.key)
        if entry is None:
            raise ValueError(f'候选未出现在查询时刻快照 {specimen.key}')
        seen.add(entry.key)
        source=entry.business_row()
        evidence=dict(specimen.evidence)
        reasons=tuple(dict.fromkeys(screen(source,request.fault_requirements,evidence)))
        if reasons:
            evidence['review_requirements']=collection_requirements(source,request.fault_requirements,evidence)
        outcome=SerialDecision(entry.key,entry.title,entry.revision,entry.group,reasons,specimen.relevance,source,evidence)
        if outcome.allowed:
            admitted.append(outcome)
        else:
            rejected.append(outcome)
    return Eligibility(tuple(admitted),tuple(rejected))


def rejection_summary(result):
    tally=Counter(label for shop_rule in result.rejected for label in shop_rule.reasons)
    primary=Counter(shop_rule.reasons[0] for shop_rule in result.rejected)
    return {'candidate_count':result.considered,'passed_count':len(result.admitted),
            'rejected_count':len(result.rejected),'first_cause':dict(primary.most_common()),
            'all_causes':dict(tally.most_common())}


def compatible_ids(result):
    return tuple(shop_rule.key for shop_rule in result.admitted)


REVIEW_DIMENSIONS = {'技师权限': ['需上门权限'], '症状证据': ['缺少必要症状', '与已核实症状冲突'], '硬件身份': ['型号不符', '超出序列范围']}


def review_matrix(batch):
    groups={}
    dimensions={reason:dimension for dimension,reasons in REVIEW_DIMENSIONS.items() for reason in reasons}
    for outcome in batch.rejected:
        if not outcome.reasons:
            continue
        for reason in outcome.reasons:
            category=dimensions.get(reason,'需人工复核')
            record=groups.setdefault(category,{'records':set(),'reasons':set(),'critical':[]})
            record['records'].add(outcome.key)
            record['reasons'].add(reason)
            if reason==outcome.reasons[0]:
                record['critical'].append(outcome.key)
    return [{'domain':name,'candidate_ids':sorted(evidence['records']),'reasons':sorted(evidence['reasons']),
             'primary_count':len(evidence['critical']),
             'related_count':len(evidence['records']),
             'needs_joint_review':len(evidence['reasons'])>1,
             'all_records_blocked':len(evidence['critical'])==len(evidence['records']),
             'first_blocked_ids':sorted(evidence['critical'])} for name,evidence in sorted(groups.items())]
