from .contracts import RequestError, WorkOrder
from .parsing import MAX_TEXT, instant, fragments, tokenize, typed


FIELD_RULES = {'model': ('text', '型号'),
 'serial': ('int', '机身序列号'),
 'faults': ('tags', '已确认症状'),
 'excluded': ('tags', '已排除症状'),
 'onsite': ('bool', '有上门权限')}
BUSINESS_LIMITS = {'serial': (1, 99999999)}


def parse(payload):
    if not isinstance(payload,dict):
        raise RequestError({'request':'请求应为对象'})
    problems={}
    text=payload.get('text','')
    top_k=payload.get('top_k',8)
    fault_requirements=payload.get('criteria')
    if not isinstance(text,str) or len(text)>MAX_TEXT:
        problems['text']=f'查询文本不得超过 {MAX_TEXT} 字符'
    if type(top_k) is not int or not 1<=top_k<=30:
        problems['top_k']='应为 1 至 30 的整数'
    try:
        moment=instant(payload.get('as_of'))
    except ValueError as error:
        problems['as_of']=str(error)
    if not isinstance(fault_requirements,dict):
        raise RequestError({**problems,'criteria':'业务条件应为对象'})
    values={}
    for key,(kind,label) in FIELD_RULES.items():
        if key not in fault_requirements:
            problems[key]=f'缺少{label}'
            continue
        try:
            values[key]=typed(fault_requirements[key],kind)
        except ValueError as error:
            problems[key]=f'{label}{error}'
    for key,(lower,upper) in BUSINESS_LIMITS.items():
        if key in values and not lower<=values[key]<=upper:
            problems[key]=f'{FIELD_RULES[key][1]}应在 {lower} 到 {upper} 之间'
    for extra in sorted(fault_requirements.keys()-FIELD_RULES.keys()):
        problems[extra]='未知业务条件'
    if problems:
        raise RequestError(problems)
    verify_business_fields(values)
    return WorkOrder(text,moment,values,tokenize(text),top_k)


def describe_request(request):
    return {'text':request.text,'as_of':request.as_of.isoformat(),'top_k':request.top_k,
            'criteria':request.fault_requirements,'terms':[{'term':span.term,'offset':[span.start,span.end],
             'excerpt':span.excerpt(request.text)} for span in request.terms]}


def verify_business_fields(business):
    invalid={}
    if set(business['faults']) & set(business['excluded']):
        invalid['faults']='同一症状同时被标记为确认和排除'
    if invalid:
        raise RequestError(invalid)
