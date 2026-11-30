from ..workorder_intent.service import tokenize
from collections import Counter
from math import exp
from math import log1p
from statistics import fmean
import re


def lexical(request, records):
    terms=request.distinct_terms
    if not terms or not records:
        return {}
    bags={notice.key:Counter(word.term for word in tokenize(notice.index_text)) for notice in records}
    titles={notice.key:Counter(word.term for word in tokenize(notice.title)) for notice in records}
    mean=fmean(sum(vector.values()) for vector in bags.values()) or 1
    frequencies=Counter(word for vector in bags.values() for word in vector.keys()&terms)
    total=len(bags)
    scores={}
    for key,vector in bags.items():
        length_penalty=1.1*(.28+.72*sum(vector.values())/mean)
        contribution=0.0
        for word in sorted(terms):
            n=frequencies[word]
            presence=vector[word]+.6*titles[key][word]
            if not presence:
                continue
            idf=log1p((total-n+.5)/(n+.5))
            contribution+=idf*(2.1*presence)/(presence+length_penalty)
        if contribution>0:
            scores[key]=contribution
    return scores


def model_key(value):
    return re.sub(r'[-\s]', '', value).casefold()


def serial_distance(serial, start, end):
    if serial < start:
        return start-serial
    if serial > end:
        return serial-end
    return 0


def signal(notice, request, world):
    target = model_key(request['model'])
    applicable = any(model_key(name) == target for name in notice['models'])
    matched = set(notice['required']) & set(request['faults'])
    distance = serial_distance(request['serial'], notice['first'], notice['last'])
    if not applicable and not matched:
        return 0, {'model_match': False}
    return 3*applicable+2*len(matched)+exp(-distance/500), {
        'model_match': applicable, 'serial_distance': distance, 'matched_faults': sorted(matched),
    }
