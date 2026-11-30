from fastapi.testclient import TestClient

from bulletinmatch.api import app

client = TestClient(app)


def test_parts_issuance_endpoint_returns_arbitration_report():
    response = client.post('/api/v1/parts_issuance')
    assert response.status_code == 200
    body = response.json()
    assert body['summary'] == {'total': 5, 'issued': 3, 'shortage': 1,
                               'no_verified_bulletin': 1}
    assert body['arbitration_order'][0] == 'WO-2401'
    ticket = next(row for row in body['tickets'] if row['dispatch_id'] == 'WO-2404')
    assert ticket['status'] == 'no_verified_bulletin'
    assert all(line['on_hand'] >= 0 for line in body['stock'])


def test_retry_replays_without_extra_movement():
    batch = client.post('/api/v1/parts_issuance').json()
    batch_id = batch['batch_id']
    before = client.get(f'/api/v1/parts_issuance/{batch_id}').json()['movements']

    retry = client.post(f'/api/v1/parts_issuance/{batch_id}/retry',
                        json={'dispatch_id': 'WO-2403'})
    assert retry.status_code == 200
    payload = retry.json()
    assert payload['replay']['replayed'] is True
    assert payload['replay']['status'] == 'shortage'
    assert payload['movements'] == before


def test_retry_unknown_batch_and_order_are_404():
    batch = client.post('/api/v1/parts_issuance').json()
    assert client.post('/api/v1/parts_issuance/missing/retry',
                       json={'dispatch_id': 'WO-2403'}).status_code == 404
    assert client.post(f"/api/v1/parts_issuance/{batch['batch_id']}/retry",
                       json={'dispatch_id': 'GHOST'}).status_code == 404


def test_workorders_listed():
    response = client.get('/api/v1/workorders')
    assert response.status_code == 200
    assert {row['dispatch_id'] for row in response.json()} == {
        'WO-2401', 'WO-2402', 'WO-2403', 'WO-2404', 'WO-2405'}
