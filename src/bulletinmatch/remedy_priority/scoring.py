def utility(notice, request, context):
    span = notice['last']-notice['first']+1
    precision = 1/(1+span/500)
    priority = notice['severity']/4
    effort = min(notice['minutes'],120)/120
    return .48*priority+.48*precision+.04*(1-effort), {'work_minutes':notice['minutes'],'serial_span':span}


def postprocess(ranked, request):
    check={}
    for remedy in ranked:
        for fault in remedy.evidence['matched_faults']:
            previous=check.get(fault)
            if previous is None or remedy.evidence['serial_span']<previous.evidence['serial_span']:
                check[fault]=remedy
    per_fault=[{'symptom':fault,'bulletin':remedy.key,'work_minutes':remedy.evidence['work_minutes']} for fault,remedy in sorted(check.items())]
    uncovered=sorted(set(request['faults'])-check.keys())
    return {'evidence_by_symptom':per_fault,'symptoms_needing_manual_triage':uncovered,'potential_overlap':len(ranked)>len({v.key for v in check.values()}),
            'with_onsite_authority':request['onsite'],'recommended_bulletin':ranked[0].key if ranked else None}
