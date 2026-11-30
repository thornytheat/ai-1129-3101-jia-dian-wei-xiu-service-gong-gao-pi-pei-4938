from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .flow import replay, run_search, sample_case, sample_run
from .parts_issuance.ledger import IdempotencyBook, StockError, StockLedger
from .parts_issuance.service import issue_batch, issue_one, reissue
from .settings import TITLE, ROLE, FORM, SCENARIO, case_records, inventory_records, parts_catalog, pending_workorders, source_records
from .workorder_intent.contracts import RequestError
from .workorder_intent.service import FIELD_RULES, describe_request, parse
from threading import Lock


class SearchBody(BaseModel):
    model_config=ConfigDict(extra='forbid')
    text: str=Field(default='',max_length=640)
    as_of: str=Field(description='带时区的业务查询时点')
    fault_requirements: dict[str,Any]=Field(alias="criteria")
    top_k: int=Field(default=8,ge=1,le=30,strict=True)


class RetryBody(BaseModel):
    model_config=ConfigDict(extra='forbid')
    dispatch_id: str=Field(min_length=1,max_length=64)


app=FastAPI(title=TITLE,description=f'{ROLE}依据{FORM}开展检索和候选复核。{SCENARIO}。',version='1.0.0',redoc_url=None)
Stage=Literal['request','snapshot','recall','eligibility','ranking','audit']

# 批次会话：保留库存台账与幂等裁决，供失败重试回放，避免重复扣库存。
_SESSIONS={}
_SESSION_LOCK=Lock()
_SESSION_LIMIT=32


@app.exception_handler(RequestError)
async def invalid_query(request:Request,error:RequestError):
    return JSONResponse(status_code=422,content={'code':'REQUEST_INVALID','fields':error.errors})


@app.get('/healthz')
def ready():
    return {'status':'ok','service':TITLE,'records_loaded':len(source_records())}


@app.get('/api/v1/schema')
def query_schema():
    return {'title':TITLE,'form':FORM,'fields':[{'name':name,'type':kind,'label':label} for name,(kind,label) in FIELD_RULES.items()]}


@app.get('/api/v1/cases')
def cases():
    return [{'key':row['key'],'label':row['label'],'request':row['request']} for row in case_records()]


@app.get('/api/v1/cases/{key}/result')
def case_result(key:str,stage:Stage='audit'):
    try:
        return sample_run(key).stage(stage)
    except KeyError as error:
        raise HTTPException(404,detail='查询样例不存在') from error


@app.post('/api/v1/workorder_intent')
def understand(body:SearchBody):
    return describe_request(parse(body.model_dump(by_alias=True)))


@app.post('/api/v1/bulletin_revision')
def catalog_preview(body:SearchBody):
    from .bulletin_revision.service import snapshot,snapshot_receipt
    request=parse(body.model_dump(by_alias=True))
    return snapshot_receipt(snapshot(source_records(),request.as_of))


@app.post('/api/v1/fault_signature')
def candidates(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).stage('recall')


@app.post('/api/v1/serial_coverage')
def eligibility(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).stage('eligibility')


@app.post('/api/v1/remedy_priority')
def ranking(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).stage('ranking')


@app.post('/api/v1/service_review')
@app.post('/api/v1/search')
def search(body:SearchBody):
    return run_search(body.model_dump(by_alias=True),source_records()).receipt()


@app.get('/api/v1/evaluate')
def evaluate(cutoff:int=Query(5,ge=1,le=30)):
    return replay(case_records(),source_records(),cutoff)


@app.exception_handler(StockError)
async def invalid_stock(request:Request,error:StockError):
    return JSONResponse(status_code=400,content={'code':'STOCK_LEDGER_INVALID','reason':str(error)})


@app.get('/api/v1/workorders')
def workorders():
    return pending_workorders()


@app.post('/api/v1/parts_issuance')
def parts_issuance():
    dispatches=pending_workorders()
    ledger=StockLedger(inventory_records()['stock'],parts_catalog())
    book=IdempotencyBook()
    report=issue_batch(dispatches,source_records(),parts_catalog(),inventory_records(),
                       ledger=ledger,book=book)
    batch_id=uuid4().hex
    with _SESSION_LOCK:
        if len(_SESSIONS)>=_SESSION_LIMIT:
            _SESSIONS.pop(next(iter(_SESSIONS)))
        _SESSIONS[batch_id]={'ledger':ledger,'book':book,'report':report}
    return {'batch_id':batch_id,**report}


@app.post('/api/v1/parts_issuance/{batch_id}/retry')
def parts_retry(batch_id:str,body:RetryBody):
    with _SESSION_LOCK:
        session=_SESSIONS.get(batch_id)
    if session is None:
        raise HTTPException(404,detail='签发批次不存在或已过期')
    try:
        decision=reissue(body.dispatch_id,session['ledger'],session['book'])
    except KeyError as error:
        raise HTTPException(404,detail='工单不在该批次中') from error
    return {'batch_id':batch_id,'replay':decision.as_receipt(),
            'stock':session['ledger'].stock_receipt(),
            'movements':session['ledger'].movement_receipt()}


@app.get('/api/v1/parts_issuance/{batch_id}')
def parts_status(batch_id:str):
    with _SESSION_LOCK:
        session=_SESSIONS.get(batch_id)
    if session is None:
        raise HTTPException(404,detail='签发批次不存在或已过期')
    return {'batch_id':batch_id,**session['report']}
