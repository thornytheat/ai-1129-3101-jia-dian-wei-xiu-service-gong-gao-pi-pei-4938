import pytest

from bulletinmatch.settings import (
    inventory_records, parts_catalog, pending_workorders, source_records,
)
from bulletinmatch.parts_issuance.ledger import IdempotencyBook, StockLedger, StockError
from bulletinmatch.parts_issuance.service import issue_batch, issue_one, reissue
from bulletinmatch.parts_issuance.verification import build_plans


@pytest.fixture(scope='module')
def catalog():
    return parts_catalog()


@pytest.fixture(scope='module')
def inventory():
    return inventory_records()


@pytest.fixture(scope='module')
def events():
    return source_records()


@pytest.fixture(scope='module')
def dispatches():
    return pending_workorders()


def _ticket(report, dispatch_id):
    return next(row for row in report['tickets'] if row['dispatch_id'] == dispatch_id)


def _stock(report, code):
    return next(row['on_hand'] for row in report['stock'] if row['code'] == code)


def test_only_verified_bulletins_are_issued(events, catalog, inventory, dispatches):
    report = issue_batch(dispatches, events, catalog, inventory)
    # WO-2404 为未知型号，没有任何通过核验的公告，不能据此领件
    ticket = _ticket(report, 'WO-2404')
    assert ticket['status'] == 'no_verified_bulletin'
    assert ticket['bulletin_id'] is None
    assert ticket['issued_parts'] == []
    # 所有已签发公告都必须来自核验通过的备件包
    for row in report['tickets']:
        if row['status'] == 'issued':
            allowed = {kit['bulletin_id'] for kit in row['verified_bulletins']}
            assert row['bulletin_id'] in allowed


def test_urgent_order_takes_preferred_and_normal_order_falls_back(events, catalog, inventory, dispatches):
    report = issue_batch(dispatches, events, catalog, inventory)
    urgent = _ticket(report, 'WO-2401')
    normal = _ticket(report, 'WO-2402')
    assert urgent['urgent'] is True
    assert urgent['bulletin_id'] == 'B-13' and urgent['rank'] == 1
    assert {line['code'] for line in urgent['issued_parts']} == {'P-101', 'P-102'}
    # 紧急单先领走 B-13 的稀缺件 P-101，普通单首选缺件后由系统裁决改用次选 B-18
    assert normal['status'] == 'issued'
    assert normal['bulletin_id'] == 'B-18' and normal['rank'] == 2
    first_attempt = normal['attempts'][0]
    assert first_attempt['bulletin_id'] == 'B-13'
    assert first_attempt['outcome'] == 'insufficient_stock'
    assert [line['code'] for line in first_attempt['shortages']] == ['P-101']


def test_shortage_order_records_every_candidate_and_no_deduction(events, catalog, inventory, dispatches):
    report = issue_batch(dispatches, events, catalog, inventory)
    shortage = _ticket(report, 'WO-2403')
    assert shortage['status'] == 'shortage'
    assert shortage['bulletin_id'] is None
    assert shortage['attempts'][0]['outcome'] == 'insufficient_stock'
    assert {line['code'] for line in shortage['attempts'][0]['shortages']} == {'P-201', 'P-202'}
    # 缺件单不应产生任何库存流水
    assert all(movement['dispatch_id'] != 'WO-2403' for movement in report['movements'])


def test_stock_conservation_and_never_negative(events, catalog, inventory, dispatches):
    report = issue_batch(dispatches, events, catalog, inventory)
    initial = {row['code']: row['on_hand'] for row in inventory['stock']}
    for code, opening in initial.items():
        issued = sum(m['quantity'] for m in report['movements'] if m['code'] == code)
        assert _stock(report, code) == opening - issued
        assert _stock(report, code) >= 0


def test_retry_does_not_deduct_inventory_twice(events, catalog, inventory, dispatches):
    ledger = StockLedger(inventory['stock'], catalog)
    book = IdempotencyBook()
    report = issue_batch(dispatches, events, catalog, inventory, ledger=ledger, book=book)
    movements_after_batch = ledger.movement_receipt()
    stock_after_batch = ledger.snapshot()

    replayed = reissue('WO-2403', ledger, book)
    assert replayed.replayed is True
    assert replayed.status == 'shortage'
    assert ledger.movement_receipt() == movements_after_batch
    assert ledger.snapshot() == stock_after_batch

    # 已成功的工单重试同样只是回放，不重复扣减
    issued = reissue('WO-2401', ledger, book)
    assert issued.replayed is True and issued.status == 'issued'
    assert ledger.movement_receipt() == movements_after_batch


def test_arbitration_order_puts_urgent_first(events, catalog, inventory, dispatches):
    report = issue_batch(dispatches, events, catalog, inventory)
    order = report['arbitration_order']
    assert order[0] == 'WO-2401'
    urgent_positions = [i for i, name in enumerate(order)
                        if _ticket(report, name)['urgent']]
    assert urgent_positions == [0]


def test_concurrent_issuance_never_oversells(catalog):
    # 三个线程争抢仅 1 件的稀缺备件，只允许一单成功，库存不得为负
    stock = [{'code': 'P-101', 'on_hand': 1}, {'code': 'P-102', 'on_hand': 5}]
    ledger = StockLedger(stock, catalog)
    plans = build_plans([
        {'dispatch_id': f'C-{i}', 'urgent': False, 'request': {
            'text': 'XW-71 排水 水泵', 'as_of': '2026-11-29T11:00:00+08:00', 'top_k': 5,
            'criteria': {'model': 'XW-71', 'serial': 10820, 'faults': ['排水', '异响'],
                         'excluded': ['进水'], 'onsite': True}}}
        for i in range(3)
    ], source_records(), catalog)
    book = IdempotencyBook()

    import threading
    outcomes = []
    def worker(plan):
        outcomes.append(issue_one(plan, ledger, book))
    threads = [threading.Thread(target=worker, args=(plan,)) for plan in plans]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    reserved = [d for d in outcomes if d.status == 'issued']
    assert len(reserved) == 1
    assert ledger.snapshot()['P-101'] == 0
    assert all(on_hand >= 0 for on_hand in ledger.snapshot().values())
    p101_moves = [m for m in ledger.movements() if m.code == 'P-101']
    assert len(p101_moves) == 1


def test_invalid_inventory_is_rejected(catalog):
    bad = [{'code': 'P-101', 'on_hand': -1}]
    with pytest.raises(StockError):
        StockLedger(bad, catalog)
    with pytest.raises(StockError):
        StockLedger([{'code': 'P-101', 'on_hand': 1}, {'code': 'P-101', 'on_hand': 2}], catalog)


def test_duplicate_dispatch_ids_are_rejected(events, catalog):
    dispatches = pending_workorders()
    duplicated = dispatches + [dispatches[0]]
    with pytest.raises(ValueError):
        issue_batch(duplicated, events, catalog, inventory_records())
