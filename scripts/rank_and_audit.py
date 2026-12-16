"""Validate semantic judgments, resolve provenance and recompute every priority."""
import sys
sys.dont_write_bytecode=True
import math
from lib_common import *

LABELS={'core_evidence':'include','method_reference':'include','background_context':'include',
        'needs_human_review':'maybe','excluded_noise':'exclude'}
QUALITY=('missing_abstract','unreadable','scanned_no_text','damaged_pdf','encrypted_pdf','garbled_pdf')


def number(v,upper=1):
    try:
        n=float(v or 0)
        return max(0,min(upper,n)) if math.isfinite(n) else 0
    except (ValueError,TypeError):
        return 0


def locate(r,anchor):
    """Search within one source and one non-reference run. Recover start/end coordinates."""
    if not r or not isinstance(anchor,dict):
        return
    q=clean(anchor.get('quote'))
    if not q:
        return
    field=clean(anchor.get('field')).casefold()
    if field and field not in ('abstract','text','body'):
        from ingest_and_dedup import FIELDS
        allowed=set((FIELDS['year']+' '+FIELDS['type']+' '+FIELDS['journal']+' '+FIELDS['title']+' language').split())
        if field in allowed and (not anchor.get('path') or anchor['path']==r['location']):
            for key,value in r['original'].items():
                if key.casefold()==field and normalize_text(q)==normalize_text(value):
                    return dict(source_id=r['raw_id'],path=r['location'],entry=r['entry'],quote=q,field=key)
        return
    # Gate 3 replays resolved spans with both endpoints. A page alone scopes the search to that page.
    page=anchor.get('page')
    if page is not None:
        try:
            first_page,last_page=int(page),int(anchor.get('end_page',page))
        except (ValueError,TypeError,OverflowError):
            return
    groups=[]
    last=None
    for l in r['lines']:
        path=l.get('source',r['location'])
        if l['in_references'] or (page is not None and not first_page<=l['page']<=last_page):
            last=None
            continue
        if path!=last:
            groups.append([])
            last=path
        groups[-1].append(l)
    for lines in groups:
        path=lines[0].get('source',r['location'])
        if anchor.get('path') and anchor['path']!=path:
            continue
        if not quote_in_text(q,body(lines)):
            continue
        lo,hi=0,len(lines)-1
        while lo<hi:
            mid=(lo+hi)//2
            if quote_in_text(q,body(lines[:mid+1])):
                hi=mid
            else:
                lo=mid+1
        end=lo
        lo=0
        while lo<hi:
            mid=(lo+hi+1)//2
            if quote_in_text(q,body(lines[mid:end+1])):
                lo=mid
            else:
                hi=mid-1
        start=lines[lo]
        if any(anchor.get(k) and str(anchor[k])!=str(start[k]) for k in ('page','line')):
            continue
        return dict(source_id=r['raw_id'],path=path,entry=r['entry'],quote=q,page=start['page'],line=start['line'],
                    end_page=lines[end]['page'],end_line=lines[end]['line'])


def weights(profile):
    w=profile['weights']
    total=sum(w.values())
    return {k:v/total for k,v in w.items()}


def score(r,w):
    return round(max(0,min(100,100*sum(r['scores'][k]*v for k,v in w.items())-r['trap_penalty']-r['conflict_penalty'])),4)


def sortkey(r,profile,w):
    m=r['metadata']
    return (profile['stratum_order'].index(r['tier'])+1,-score(r,w),-r['hard_criteria_passed_count'],
            -r['evidence_strength_rank'],-profile['versions'].index(m['version']),
            -(m['year'] or 0) if r['scores']['time_scope_fit']==1 else 0,r['canonical_id'])


def stability(rows,profile,k):
    w=weights(profile)
    trials=[]
    for field in w:
        for factor in (.9,1.1):
            v=dict(w)
            v[field]*=factor
            alt=sorted(rows,key=lambda r:sortkey(r,profile,weights({'weights':v})))
            order=[r['rank'] for r in alt]
            n=len(order)
            inversions=sum(a>b for i,a in enumerate(order) for b in order[i+1:])
            hits=sum(x<=k for x in order[:k])
            trials.append(dict(field=field,factor=factor,kendall_tau=round(1-4*inversions/(n*(n-1)),6) if n>1 else 1,
                               top_k_jaccard=round(hits/(2*k-hits),6) if k else 1,
                               max_rank_drift=max([abs(i-x) for i,x in enumerate(order,1)] or [0])))
    return trials


def rank(inv,judgments,profile,top=None,baseline=False):
    blocks=list(inv['blocking_issues'])
    advice=list(inv['advisory_issues'])
    raw={r['raw_id']:r for r in inv['raw_records']}
    order=inv.get('stratum_order')
    if isinstance(order,dict):
        order=sorted(order,key=order.get)
    if order and sorted(order)==sorted(LABELS):
        profile=dict(profile,stratum_order=order)
    w=weights(profile)
    byid={}
    for j in judgments:
        cid=clean(j.get('canonical_id')) if isinstance(j,dict) else ''
        if not cid or cid in byid:
            blocks.append('invalid or duplicate judgment '+cid)
        elif cid:
            byid[cid]=j
    rows,bad,queue=[],[],[]
    for item in inv['candidates']:
        cid=item['canonical_id']
        j=byid.pop(cid,{})
        mode='semantic' if j else 'heuristic_fallback' if baseline else 'unassessed'
        m=item['metadata']
        if not j:
            blocks.append(cid+' missing judgment')
            j=dict(decision='maybe',tier='needs_human_review',confidence='low',relevance='uncertain',
                   reason='No semantic assessment',scores={'question_alignment':len(tokens(m['title'])&tokens(inv['question']))/max(1,len(tokens(inv['question'])))} if baseline else {})
        dec=clean(j.get('decision'))
        tier=clean(j.get('tier') or j.get('stratum'))
        conf=clean(j.get('confidence')) or 'low'
        reason=clean(j.get('reason') or j.get('rationale'))
        rel=clean(j.get('relevance')) or {'core_evidence':'direct','excluded_noise':'irrelevant','needs_human_review':'uncertain'}.get(tier,'indirect')
        if (LABELS.get(tier)!=dec or conf not in ('low','medium','high') or not reason
                or rel not in ('direct','indirect','irrelevant','uncertain')
                or (dec=='include' and rel=='irrelevant')):
            blocks.append(cid+' invalid labels or missing reason')
            dec,tier,conf,rel='maybe','needs_human_review','low','uncertain'
        supplied=j.get('scores') or j.get('dimension_scores') or {}
        if not isinstance(supplied,dict):
            supplied={}
        if mode=='semantic' and any(type(supplied.get(k)) not in (int,float) or not 0<=supplied[k]<=1 for k in w):
            blocks.append(cid+' incomplete or invalid scores')
        scores={k:number(supplied.get(k)) for k in w}
        anchors=[]
        for a in seq(j.get('evidence_anchors')):
            sid=clean(a.get('source_id')) if isinstance(a,dict) else ''
            hit=locate(raw.get(sid),a) if sid in item['merged_from_ids'] else None
            if hit:
                anchors.append(hit)
            else:
                bad.append(dict(canonical_id=cid,anchor=a))
        hard=clean(j.get('hard_exclusion'))
        verified_exclusion=bool(hard and dec=='exclude' and anchors and any(a.get('field') for a in anchors))
        weak=item['text_quality'] in QUALITY or not anchors or all(a.get('field') for a in anchors)
        review=clean(j.get('review_question'))
        if weak and not verified_exclusion and dec!='maybe':
            advice.append(cid+' insufficient evidence, moved to maybe')
            dec,tier,conf,rel='maybe','needs_human_review','low','uncertain'
        if weak and not verified_exclusion:
            conf='low'
        resolutions=j.get('conflict_resolution') or {}
        resolutions=dict(resolutions) if isinstance(resolutions,dict) else {}
        conflict=[]
        for key,required in [('annotator_disagreement',item['opinions']),('metadata_vs_text_conflict',item['metadata_vs_text_conflicts']),
                             ('rubric_conflict',j.get('rubric_conflict') or resolutions.get('rubric_conflict'))]:
            if required:
                conflict.append(key)
                if not clean(resolutions.get(key)) or (dec!='maybe' and not anchors) or (dec=='maybe' and not review):
                    blocks.append(cid+' unresolved '+key)
        if dec!='maybe' and any(not any(a['path']==c['source'] and not a.get('field') for a in anchors) for c in item['metadata_vs_text_conflicts']):
            blocks.append(cid+' missing original text anchor')
        if weak:
            conflict.append('insufficient_evidence')
            if not clean(resolutions.get('insufficient_evidence')):
                resolutions['insufficient_evidence']='核实材料与缺失字段 '+', '.join(item['missing_fields'] or ['primary evidence'])
        if dec=='maybe':
            review=review or '请补查摘要或原文，确认对象和研究设计是否符合标准。'
            queue.append(dict(canonical_id=cid,question=review,missing_fields=item['missing_fields']))
        traps=seq(j.get('traps') or j.get('keyword_traps'))
        trap_default=25 if traps else 0
        conflict_default=10 if conflict and dec=='maybe' else 0
        row=dict(item,assessment_mode=mode,decision=dec,tier=tier,confidence=conf,relevance=rel,reason=reason,
                 evidence_anchors=anchors,criteria=seq(j.get('criteria')),hard_exclusion=hard,review_question=review,
                 conflicts=conflict,conflict_resolution=resolutions,traps=traps,scores=scores,
                 hard_criteria_passed_count=int(number(j.get('hard_criteria_passed_count'),1000)),
                 evidence_strength_rank=int(number(j.get('evidence_strength_rank'),5)),
                 trap_penalty=number(j['trap_penalty'] if j.get('trap_penalty') not in (None,[], '') else trap_default,25),
                 conflict_penalty=number(j['conflict_penalty'] if j.get('conflict_penalty') not in (None,[], '') else conflict_default,10),
                 sources=[dict(source_id=x,path=raw[x]['location'],entry=raw[x]['entry'],input_id=raw[x]['metadata']['id'],
                               attachments=raw[x]['attachments']) for x in item['merged_from_ids']])
        row['composite_score']=score(row,w)
        row['stratum_rank']=sortkey(row,profile,w)[0]
        rows.append(row)
    if byid:
        blocks.append('unknown IDs '+','.join(byid))
    if bad:
        blocks.append('unverified quotes')
    rows.sort(key=lambda x:sortkey(x,profile,w))
    for i,r in enumerate(rows,1):
        r['rank']=i
    k=min(len(rows),int(number(top if top is not None else inv['top_k'] if inv['top_k'] is not None else 5,len(rows))))
    counts=dict(raw=len(raw),canonical=len(rows),merged=len(raw)-len(rows),**{d:sum(r['decision']==d for r in rows) for d in ('include','maybe','exclude')})
    if queue:
        advice.append(str(len(queue))+' pending human review')
    status='partial' if blocks else 'completed' if rows else 'empty'
    return dict(case_id=inv['case_id'],status=status,question=inv['question'],queries=inv['queries'],scope='provided snapshot only',
                summary=counts,funnel=counts,top_k=k,top_k_ids=[r['canonical_id'] for r in rows[:k]],ranked_candidates=rows,
                human_review_queue=queue,stability_analysis=stability(rows,profile,k),rubric=profile,merge_edges=inv['merge_edges'],
                skipped=inv['skipped'],unverified_quotes=bad,blocking_issues=blocks,advisory_issues=advice,uncertainty=blocks+advice,
                evidence=[dict(canonical_id=r['canonical_id'],anchors=r['evidence_anchors'],reason=r['reason']) for r in rows],
                sources=[dict(raw_id=k,path=v['location'],entry=v['entry']) for k,v in raw.items()],
                change_records=['inventory and version linkage','semantic coverage check','anchor verification and reranking'])


def main():
    p=cli('case','work','rubric')
    p.add_argument('--judgments',type=Path,action='append')
    p.add_argument('--auto-baseline',action='store_true')
    p.add_argument('--top-k',type=int)
    a=p.parse_args()
    inv=read(a.work/'corpus_inventory.json')
    judgments=[]
    for path in a.judgments or sorted(a.work.glob('judgments*.json')):
        try:
            data=read(path)
            judgments+=seq(data.get('judgments',data) if isinstance(data,dict) else data)
        except (OSError,ValueError):
            inv['blocking_issues'].append('invalid judgment file '+path.name)
    audit=rank(inv,judgments,read(a.rubric) if a.rubric!=PROFILE else inv['profile'],a.top_k,a.auto_baseline)
    write(a.work/'ranked_audit.json',audit)
    print(audit['summary'],audit['blocking_issues'])


if __name__=='__main__':
    main()
