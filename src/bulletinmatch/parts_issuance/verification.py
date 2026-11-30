from ..flow import run_search
from .contracts import BulletinKit, OrderPlan, PartLine


def _load_kits(catalog):
    if not isinstance(catalog, dict) or not isinstance(catalog.get('bulletins'), list):
        raise ValueError('备件目录应包含 bulletins 列表')
    kits = {}
    known = {part['code'] for part in catalog.get('parts', ())}
    for entry in catalog['bulletins']:
        bulletin_id = entry['bulletin_id']
        if bulletin_id in kits:
            raise ValueError(f'公告 {bulletin_id} 在备件目录中重复登记')
        lines = []
        for line in entry['parts']:
            code, quantity = line['code'], line['quantity']
            if code not in known:
                raise ValueError(f'公告 {bulletin_id} 引用了未登记备件 {code}')
            if type(quantity) is not int or quantity <= 0:
                raise ValueError(f'公告 {bulletin_id} 的备件 {code} 数量必须为正整数')
            name = next((part['name'] for part in catalog['parts'] if part['code'] == code), code)
            lines.append(PartLine(code, name, quantity))
        kits[bulletin_id] = tuple(lines)
    return kits


def verify_order(dispatch, events, kits):
    """对单张待派工单重跑检索裁决，仅保留通过型号/序列号/症状核验的公告备件包。"""
    flow = run_search(dispatch['request'], events)
    receipt = flow.receipt()
    ordered_ids = [row['id'] for row in receipt['results']]
    skipped = []
    plans = []
    for rank, bulletin_id in enumerate(ordered_ids, 1):
        if bulletin_id not in kits:
            skipped.append(bulletin_id)
            continue
        plans.append(BulletinKit(bulletin_id, rank, kits[bulletin_id]))
    rejected = tuple(receipt['rejections'])
    return OrderPlan(dispatch['dispatch_id'], bool(dispatch.get('urgent', False)),
                     tuple(plans), tuple(skipped), rejected)


def build_plans(dispatches, events, catalog):
    kits = _load_kits(catalog)
    if not isinstance(dispatches, list) or not dispatches:
        raise ValueError('待派工单应为非空列表')
    ids = [row['dispatch_id'] for row in dispatches]
    if len(set(ids)) != len(ids):
        raise ValueError('待派工单号重复')
    return [verify_order(row, events, kits) for row in dispatches]
