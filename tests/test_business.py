from copy import deepcopy

import pytest

from bulletinmatch.flow import sample_run,run_search
from bulletinmatch.settings import case_records,source_records
from bulletinmatch.fault_signature.matching import serial_distance


def test_business_counterexample():
    assert serial_distance(10820,10500,10820)==0
    assert serial_distance(10821,10500,10820)==1
    assert serial_distance(10499,10500,10820)==1


def test_secondary_case_retrieves_alternative():
    receipt=sample_run('secondary').receipt()
    assert 'B-18' in receipt['audit']['selection_order']
    assert receipt['audit']['status']=='可复核'


def test_primary_has_explainable_rejection():
    receipt=sample_run('primary').receipt()
    reason='超出序列范围'
    assert any(reason in item['reasons'] for item in receipt['rejections'])


def test_future_payload_cannot_change_current_business_result():
    events=source_records(); request=case_records()[0]['request']
    adjusted=deepcopy(events)
    for row in adjusted:
        if row.get('future_fixture'):
            row['facts']={}
            row['title']='尚未公布的替换记录'
    assert run_search(request,events).receipt()==run_search(request,adjusted).receipt()


def test_all_review_cases_produce_stable_outputs():
    for entry in case_records():
        initial=run_search(entry['request'],source_records()).receipt()
        flipped=run_search(entry['request'],source_records()[::-1]).receipt()
        assert initial==flipped
