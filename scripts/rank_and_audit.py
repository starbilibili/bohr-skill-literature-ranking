"""Validate semantic judgments, resolve provenance and recompute every priority."""
import sys
sys.dont_write_bytecode=True
import math
from lib_common import *

LABELS={'core_evidence':'include','method_reference':'include','background_context':'include',
        'needs_human_review':'maybe','excluded_noise':'exclude'}
QUALITY=('missing_abstract','unreadable','scanned_no_text','damaged_pdf','encrypted_pdf','garbled_pdf')
PLACEHOLDER_RE=re.compile(r'^\s*(?i:todo|tbd|placeholder|待填|待补充|待完善|占位符|替换为规范\s*id|n/?a)\s*$|\b(?:TODO|TBD|(?i:placeholder))\b|待填|(?i:替换为规范\s*id)')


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
    field=re.sub(r'[\s-]+','_',clean(anchor.get('field')).casefold())
    apath=clean(anchor.get('path')).removeprefix('/input/').removeprefix('./')
    if field and field not in ('abstract','text','body'):
        from ingest_and_dedup import FIELDS
        alias_groups={g:set(FIELDS[g].split()) for g in ('year','type','journal','title')}
        alias_groups['language']={'language'}
        candidates=next((keys for keys in alias_groups.values() if field in keys),None)
        if candidates is not None and (not apath or apath==r['location']):
            matches=[(key,value) for key,value in r['original'].items()
                     if re.sub(r'[\s-]+','_',key.strip().casefold()) in candidates and normalize_text(q)==normalize_text(value)]
            if matches:
                key,value=next(((k,v) for k,v in matches if re.sub(r'[\s-]+','_',k.strip().casefold())==field),matches[0])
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
        if apath and apath!=path:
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
    details=[dict(canonical_id='',issue_type='inventory',field='',message=m,
                  fix_hint='Fix the input inventory issue and rerun ingest_and_dedup.py.') for m in blocks]
    def block(message,cid='',issue_type='judgment',field='',fix_hint='Fix the judgment and rerun rank_and_audit.py.'):
        blocks.append(message)
        details.append(dict(canonical_id=cid,issue_type=issue_type,field=field,message=message,fix_hint=fix_hint))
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
            block('invalid or duplicate judgment '+cid,cid,'judgment_structure','canonical_id',
                  'Use each real canonical_id from judgments_skeleton.json exactly once.')
        elif cid:
            byid[cid]=j
    rows,bad,queue=[],[],[]
    for item in inv['candidates']:
        cid=item['canonical_id']
        j=byid.pop(cid,{})
        mode='semantic' if j else 'heuristic_fallback' if baseline else 'unassessed'
        m=item['metadata']
        if not j:
            block(cid+' missing judgment',cid,'missing_judgment','',
                  'Fill the skeleton entry for this canonical_id with a real decision and quotes.')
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
            block(cid+' invalid labels or missing reason',cid,'invalid_labels','decision/tier/relevance/confidence/reason',
                  'Use the enum cheat sheet in judgments_guide.json and write a real reason.')
            dec,tier,conf,rel='maybe','needs_human_review','low','uncertain'
        supplied=j.get('scores') or j.get('dimension_scores') or {}
        if not isinstance(supplied,dict):
            supplied={}
        if mode=='semantic' and any(type(supplied.get(k)) not in (int,float) or not 0<=supplied[k]<=1 for k in w):
            block(cid+' incomplete or invalid scores',cid,'scores','scores',
                  'Provide all six dimension scores as numbers within [0,1].')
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
        if mode=='semantic':
            checks=[('reason',reason),('hard_exclusion',hard),('review_question',clean(j.get('review_question')))]
            checks+=[('evidence_anchors.quote',clean(x.get('quote'))) for x in seq(j.get('evidence_anchors')) if isinstance(x,dict)]
            checks+=[('conflict_resolution.'+k,clean(v)) for k,v in resolutions.items()]
            for name,value in checks:
                if value and PLACEHOLDER_RE.search(value):
                    block(cid+' placeholder text in '+name,cid,'placeholder',name,
                          'Replace placeholder text with a real evidence-backed statement.')
        conflict=[]
        for key,required in [('annotator_disagreement',item['opinions']),('metadata_vs_text_conflict',item['metadata_vs_text_conflicts']),
                             ('rubric_conflict',j.get('rubric_conflict') or resolutions.get('rubric_conflict'))]:
            if required:
                conflict.append(key)
                if not clean(resolutions.get(key)) or (dec!='maybe' and not anchors) or (dec=='maybe' and not review):
                    block(cid+' unresolved '+key,cid,'conflict_resolution',key,
                          'Write a full adjudication for '+key+' with source quotes or a review question.')
        if dec!='maybe' and any(not any(a['path']==c['source'] and not a.get('field') for a in anchors) for c in item['metadata_vs_text_conflicts']):
            block(cid+' missing original text anchor',cid,'missing_text_anchor','evidence_anchors',
                  'Add a non-reference body quote from the conflicting attachment file.')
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
        block('unknown IDs '+','.join(byid),'','unknown_ids','canonical_id',
              'Remove judgments whose canonical_id is not in the inventory.')
    if bad:
        block('unverified quotes','','unverified_quotes','evidence_anchors',
              'Quote exact non-reference text from the cited source_id and attachment.')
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
                change_records=['inventory and version linkage','semantic coverage check','anchor verification and reranking'],
                blocking_details=details)


def main():
    p=cli('case','work','rubric')
    p.add_argument('--judgments',type=Path,action='append')
    p.add_argument('--auto-baseline',action='store_true')
    p.add_argument('--top-k',type=int)
    p.add_argument('--json',action='store_true')
    a=p.parse_args()
    inv=read(a.work/'corpus_inventory.json')
    judgments=[]
    discovered=[path for path in sorted(a.work.glob('judgments*.json'))
                if not path.name.startswith(('judgments_skeleton','judgments_guide'))]
    for path in a.judgments or discovered:
        try:
            data=read(path)
            judgments+=seq(data.get('judgments',data) if isinstance(data,dict) else data)
        except (OSError,ValueError):
            inv['blocking_issues'].append('invalid judgment file '+path.name)
    audit=rank(inv,judgments,read(a.rubric) if a.rubric!=PROFILE else inv['profile'],a.top_k,a.auto_baseline)
    write(a.work/'ranked_audit.json',audit)
    if audit['status']=='partial':
        assessed=sum(r['assessment_mode']=='semantic' for r in audit['ranked_candidates'])
        canonical=audit['summary']['canonical']
        write_partial_checkpoint(a.work,audit['case_id'],'auto_baseline' if a.auto_baseline else 'gate_degraded',
                                 dict(audit['summary'],assessed=assessed,pending=canonical-assessed),
                                 'Semantic screening incomplete: {} blocking issue(s); {} of {} canonical records assessed.'.format(
                                     len(audit['blocking_issues']),assessed,canonical),
                                 audit['blocking_issues'],audit['advisory_issues'],
                                 'Fix blocking issues in judgments.json, then rerun rank_and_audit.py, compile_outputs.py and audit_and_gate.py.')
    if a.json:
        print(limited_json(dict(status=audit['status'],summary=audit['summary'],
                                blocking_count=len(audit['blocking_issues']),
                                blocking_details=audit['blocking_details'][:10],
                                unverified_quotes=audit['unverified_quotes'][:8],
                                human_review_queue_count=len(audit['human_review_queue']),
                                next_action='fix blocking issues in judgments.json and rerun rank_and_audit.py'
                                if audit['blocking_issues'] else 'run compile_outputs.py then audit_and_gate.py')))
    else:
        print(audit['summary'],audit['blocking_issues'])


if __name__=='__main__':
    main()
