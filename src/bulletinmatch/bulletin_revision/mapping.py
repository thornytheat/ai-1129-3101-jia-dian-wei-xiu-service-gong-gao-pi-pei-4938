from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math

from .contracts import Isolation, ServiceBulletin, NoticeSnapshot

SCHEMA = {'models': ['text'],
 'first': 'int',
 'last': 'int',
 'required': ['text'],
 'contradicts': ['text'],
 'visit': 'bool',
 'severity': 'int',
 'minutes': 'int'}


def utc(value):
    if not isinstance(value,str):
        raise ValueError('记录缺少带时区时间')
    when=datetime.fromisoformat(value.replace('Z','+00:00'))
    if when.utcoffset() is None:
        raise ValueError('记录时间无时区')
    return when


def canonical(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def matches(value, spec):
    if spec == 'bool':
        return type(value) is bool
    if spec == 'int':
        return type(value) is int and 0<=value<=1_000_000_000
    if spec == 'number':
        return type(value) in (float,int) and math.isfinite(value) and 0<=value<=1_000_000_000
    if spec == 'text':
        return isinstance(value,str) and 0<len(value.strip())<=640
    if isinstance(spec,list) and isinstance(value,list):
        return len(value)<=48 and all(matches(remedy,spec[0]) for remedy in value)
    if isinstance(spec,tuple) and isinstance(value,list):
        return len(value)==len(spec) and all(matches(remedy,rules) for remedy,rules in zip(value,spec))
    return False


def record(key, payload, published, start, end):
    details=payload.get('facts')
    if not isinstance(details,dict) or any(not matches(details.get(field),typ) for field,typ in SCHEMA.items()):
        raise ValueError('业务字段缺失或类型异常')
    clean={field:details[field] for field in SCHEMA}
    errors=verify_facts(clean)
    if errors:
        raise ValueError('、'.join(errors))
    metadata=[payload.get(field) for field in ('title','index_text','group')]
    if not all(matches(value,'text') for value in metadata):
        raise ValueError('缺少名称、检索文本或来源')
    return ServiceBulletin(key,payload['revision'],published,start,end,payload['status'],*metadata,clean)


def materialize(records,as_of):
    candidates=defaultdict(list)
    flags=set()
    for event in records:
        if not isinstance(event,dict) or not matches(event.get('id'),'text'):
            flags.add(('未标识记录','标识缺失'))
            continue
        key=event['id']
        try:
            published=utc(event.get('published_at'))
            if published>as_of:
                continue
            start=utc(event.get('effective_from'))
            end=utc(event['effective_to']) if event.get('effective_to') is not None else None
            if end is not None and start>=end:
                raise ValueError('生效区间倒置')
            revision=event.get('revision')
            if type(revision) is not int or revision<1 or event.get('status') not in ('live','retired'):
                raise ValueError('修订或状态无效')
            if start<=as_of and (end is None or as_of<end):
                candidates[key].append((revision,published,start,end,event))
        except (ValueError,OverflowError) as error:
            flags.add((key,str(error)))
    visible=[]
    for key,versions in sorted(candidates.items()):
        newest=max((remedy[0],remedy[1]) for remedy in versions)
        current=[remedy for remedy in versions if remedy[:2]==newest]
        try:
            if len({canonical(remedy[4]) for remedy in current})>1:
                raise ValueError('同一修订存在冲突')
            _,published,start,end,event=current[0]
            if event['status']=='retired':
                flags.add((key,'已下架'))
                continue
            visible.append(record(key,event,published,start,end))
        except (TypeError,ValueError) as error:
            flags.add((key,str(error)))
    seal=hashlib.sha256(canonical([(v.key,v.revision,v.title,v.group,v.index_text,v.facts) for v in visible]).encode()).hexdigest()
    return NoticeSnapshot(tuple(visible),tuple(Isolation(*flag) for flag in sorted(flags)),seal)


def verify_facts(notice):
    checks=[(notice['first']<=notice['last'],'机身序列范围倒序'),
            (1<=notice['severity']<=4,'严重级别无效'),
            (notice['minutes']>0,'工时应大于零'),
            (bool(notice['models']),'缺少适用机型')]
    return [label for allowed,label in checks if not allowed]
