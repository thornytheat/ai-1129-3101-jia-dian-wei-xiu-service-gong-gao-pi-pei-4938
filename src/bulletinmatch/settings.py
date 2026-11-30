from pathlib import Path
import json

TITLE='家电维修服务公告匹配'
ROLE='售后技师'
FORM='维修工单'
SCENARIO='型号序列窗、正负症状、修订公告替换'
SAMPLE_DATA=Path(__file__).resolve().parents[2]/'sample_data'
CATALOG_FILE=SAMPLE_DATA/'维修公告修订单.json'
CASE_FILE=SAMPLE_DATA/'reference_requests.json'
PARTS_CATALOG_FILE=SAMPLE_DATA/'spare_parts_catalog.json'
INVENTORY_FILE=SAMPLE_DATA/'inventory_ledger.json'
WORKORDER_FILE=SAMPLE_DATA/'pending_workorders.json'
WORKBENCH=Path(__file__).resolve().parents[2]/'workbench'


def read_json(path):
    with Path(path).open(encoding='utf-8') as stream:
        return json.load(stream,parse_constant=invalid_constant)


def invalid_constant(value):
    raise ValueError(f'JSON 中禁止非有限值 {value}')


def source_records(path=None):
    rows=read_json(path or CATALOG_FILE)
    if not isinstance(rows,list):
        raise ValueError('业务台账应为 JSON 列表')
    return rows


def case_records():
    rows=read_json(CASE_FILE)
    if not isinstance(rows,list) or len({row['key'] for row in rows})!=len(rows):
        raise ValueError('样例编号重复或格式错误')
    return rows


def parts_catalog(path=None):
    return read_json(path or PARTS_CATALOG_FILE)


def inventory_records(path=None):
    return read_json(path or INVENTORY_FILE)


def pending_workorders(path=None):
    rows=read_json(path or WORKORDER_FILE)
    if not isinstance(rows,list):
        raise ValueError('待派工单应为 JSON 列表')
    return rows
