def screen(notice, request, context):
    reasons = []
    if not context.get('model_match'):
        reasons.append('型号不符')
    if context.get('serial_distance') != 0:
        reasons.append('超出序列范围')
    if set(notice['required']).difference(request['faults']):
        reasons.append('缺少必要症状')
    if set(notice['contradicts']).intersection(request['faults']) or set(notice['required']).intersection(request['excluded']):
        reasons.append('与已核实症状冲突')
    if notice['visit'] and not request['onsite']:
        reasons.append('需上门权限')
    return reasons


def collection_requirements(notice, fault_requirements, context):
    return {'serial_delta':context.get('serial_distance'),'unchecked_faults':sorted(set(notice['required'])-set(fault_requirements['faults'])),
            'denied_faults':sorted(set(notice['required'])&set(fault_requirements['excluded'])),
            'visit_cannot_be_substituted':notice['visit'] and not fault_requirements['onsite'],
            'accepted_models':notice['models']}
