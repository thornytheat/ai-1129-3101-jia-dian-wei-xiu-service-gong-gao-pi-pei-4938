from dataclasses import replace

from .contracts import DispatchDecision, KitAttempt
from .ledger import IdempotencyBook, StockLedger
from .verification import build_plans

URGENT_FIRST = '紧急单优先：按紧急标记、派工单号排序后依次裁决'


def _arbitration_order(plans):
    return sorted(plans, key=lambda plan: (not plan.urgent, plan.dispatch_id))


def issue_one(plan, ledger, book):
    """对单张工单按首选到次选顺序裁决，全程在库存锁内，保证检查与扣减原子。"""
    replayed = book.recall(plan.dispatch_id)
    if replayed is not None:
        return replayed

    with ledger.lock:
        cached = book.recall(plan.dispatch_id)
        if cached is not None:
            return cached

        if not plan.has_verified_basis:
            reason = '没有通过型号、序列号和症状核验的公告可作为领件依据'
            if plan.skipped_bulletins:
                reason = f'{reason}；已核验公告 {list(plan.skipped_bulletins)} 未登记备件目录'
            decision = DispatchDecision(plan.dispatch_id, plan.urgent, 'no_verified_bulletin',
                                        None, None, tuple(), tuple(), reason, False)
            book.remember(plan.dispatch_id, decision)
            return decision

        attempts = []
        for kit in plan.kits:
            lines = kit.parts
            if ledger.has(lines):
                ledger.reserve(plan.dispatch_id, kit.bulletin_id, lines)
                note = '首选公告库存充足' if kit.rank == 1 else '首选公告缺件，按系统裁决改用次选公告'
                attempt = KitAttempt(kit.bulletin_id, kit.rank, 'reserved', tuple(), note)
                attempts.append(attempt)
                decision = DispatchDecision(plan.dispatch_id, plan.urgent, 'issued', kit.bulletin_id,
                                            kit.rank, lines, tuple(attempts), None, False)
                book.remember(plan.dispatch_id, decision)
                return decision

            missing = ledger.shortages(lines)
            note = '库存不足，尝试下一候选公告'
            attempts.append(KitAttempt(kit.bulletin_id, kit.rank, 'insufficient_stock', missing, note))

        reason = '已核验公告的备件库存均不足'
        decision = DispatchDecision(plan.dispatch_id, plan.urgent, 'shortage', None, None,
                                    tuple(), tuple(attempts), reason, False)
        book.remember(plan.dispatch_id, decision)
        return decision


def issue_batch(dispatches, events, catalog, inventory, ledger=None, book=None):
    plans = build_plans(dispatches, events, catalog)
    ledger = ledger or StockLedger(inventory['stock'], catalog)
    book = book or IdempotencyBook()
    ordered = _arbitration_order(plans)
    decisions = [issue_one(plan, ledger, book) for plan in ordered]
    return build_report(plans, decisions, ledger)


def reissue(dispatch_id, ledger, book):
    """失败后重试：回放已有裁决，不重复扣库存。"""
    decision = book.recall(dispatch_id)
    if decision is None:
        raise KeyError(dispatch_id)
    return replace(decision, replayed=True)


def build_report(plans, decisions, ledger):
    plan_index = {plan.dispatch_id: plan for plan in plans}
    tickets = []
    for decision in decisions:
        plan = plan_index[decision.dispatch_id]
        tickets.append({
            **decision.as_receipt(),
            'verified_bulletins': [kit.as_receipt() for kit in plan.kits],
            'bulletins_without_parts': list(plan.skipped_bulletins),
            'rejected_bulletins': plan.rejected_bulletins,
        })
    issued = [row for row in tickets if row['status'] == 'issued']
    shortage = [row for row in tickets if row['status'] == 'shortage']
    no_basis = [row for row in tickets if row['status'] == 'no_verified_bulletin']
    return {
        'policy': URGENT_FIRST,
        'arbitration_order': [plan.dispatch_id for plan in _arbitration_order(plans)],
        'summary': {
            'total': len(tickets),
            'issued': len(issued),
            'shortage': len(shortage),
            'no_verified_bulletin': len(no_basis),
        },
        'tickets': tickets,
        'stock': ledger.stock_receipt(),
        'movements': ledger.movement_receipt(),
    }
