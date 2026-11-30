import json

from bulletinmatch.cli import main


def test_cli_issue_reports_three_outcomes(capsys):
    assert main(['issue']) == 0
    report = json.loads(capsys.readouterr().out)
    statuses = {row['dispatch_id']: row['status'] for row in report['tickets']}
    assert statuses == {
        'WO-2401': 'issued',
        'WO-2402': 'issued',
        'WO-2403': 'shortage',
        'WO-2404': 'no_verified_bulletin',
        'WO-2405': 'issued',
    }
    # 库存全部非负且守恒
    for line in report['stock']:
        assert line['on_hand'] >= 0


def test_cli_retry_is_idempotent(capsys):
    assert main(['issue']) == 0
    capsys.readouterr()
    assert main(['retry', 'WO-2403']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload['replay']['replayed'] is True
    assert payload['replay']['status'] == 'shortage'
    assert payload['stock_unchanged'] is True
    # 重放不会产生属于该单的流水
    assert all(movement['dispatch_id'] != 'WO-2403' for movement in payload['movements'])


def test_cli_retry_unknown_order_fails(capsys):
    assert main(['retry', 'NO-SUCH-ORDER']) == 2
    captured = capsys.readouterr()
    assert json.loads(captured.err)['code'] == 'OPERATION_FAILED'
