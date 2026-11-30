import argparse
import json
import sys

from .settings import TITLE,case_records,inventory_records,parts_catalog,pending_workorders,read_json,source_records
from .flow import replay,run_search,sample_case
from .parts_issuance.ledger import IdempotencyBook, StockLedger
from .parts_issuance.service import issue_batch, reissue
from .workorder_intent.contracts import RequestError

STAGES=('request','snapshot','recall','eligibility','ranking','audit')


def parser():
    arguments=argparse.ArgumentParser(description=TITLE)
    commands=arguments.add_subparsers(dest='command',required=True)
    commands.add_parser('cases',help='列出内置单据')
    search=commands.add_parser('search',help='运行单据并输出业务复核单')
    search.add_argument('case',nargs='?',default='primary')
    search.add_argument('--stage',choices=STAGES,default='audit')
    search.add_argument('--ledger',help='指定业务台账 JSON')
    inspect=commands.add_parser('inspect',help='从外部 JSON 读取查询表单')
    inspect.add_argument('request')
    inspect.add_argument('--ledger',help='指定业务台账 JSON')
    inspect.add_argument('--stage',choices=STAGES,default='audit')
    assess=commands.add_parser('evaluate',help='与过滤后的关键词基线比较')
    assess.add_argument('--cutoff',type=int,default=5)
    assess.add_argument('--ledger',help='指定业务台账 JSON')
    issue=commands.add_parser('issue',help='对待派工单批量裁决并签发备件')
    issue.add_argument('--workorders',help='指定待派工单 JSON')
    issue.add_argument('--catalog',help='指定备件目录 JSON')
    issue.add_argument('--inventory',help='指定库存台账 JSON')
    issue.add_argument('--ledger',help='指定业务台账 JSON')
    retry=commands.add_parser('retry',help='对签发失败的工单重试（回放裁决，不重复扣库存）')
    retry.add_argument('dispatch_id')
    retry.add_argument('--workorders',help='指定待派工单 JSON')
    retry.add_argument('--catalog',help='指定备件目录 JSON')
    retry.add_argument('--inventory',help='指定库存台账 JSON')
    retry.add_argument('--ledger',help='指定业务台账 JSON')
    return arguments


def _issue_session(options):
    dispatches=read_json(options.workorders) if options.workorders else pending_workorders()
    catalog=parts_catalog(options.catalog)
    inventory=inventory_records(options.inventory)
    ledger=StockLedger(inventory['stock'],catalog)
    book=IdempotencyBook()
    report=issue_batch(dispatches,source_records(options.ledger),catalog,inventory,
                       ledger=ledger,book=book)
    return ledger,book,report


def execute(options):
    if options.command=='cases':
        return [{key:entry[key] for key in ('key','label','request')} for entry in case_records()]
    source=source_records(options.ledger)
    if options.command=='evaluate':
        return replay(case_records(),source,options.cutoff)
    if options.command=='issue':
        _,_,report=_issue_session(options)
        return report
    if options.command=='retry':
        ledger,book,report=_issue_session(options)
        before=ledger.movement_receipt()
        decision=reissue(options.dispatch_id,ledger,book)
        after=ledger.movement_receipt()
        return {'dispatch_id':options.dispatch_id,'replay':decision.as_receipt(),
                'stock_unchanged':before==after,'movements':after}
    request=read_json(options.request) if options.command=='inspect' else sample_case(options.case)['request']
    return run_search(request,source).stage(options.stage)


def main(argv=None):
    options=parser().parse_args(argv)
    try:
        report=execute(options)
    except RequestError as error:
        print(json.dumps({'code':'REQUEST_INVALID','fields':error.errors},ensure_ascii=False),file=sys.stderr)
        return 2
    except (ValueError,KeyError,OSError) as error:
        print(json.dumps({'code':'OPERATION_FAILED','reason':str(error)},ensure_ascii=False),file=sys.stderr)
        return 2
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__=='__main__':
    sys.exit(main())
