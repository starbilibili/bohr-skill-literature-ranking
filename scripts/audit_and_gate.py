"""Seven independent checks on work state and compiled deliverables."""
import sys
sys.dont_write_bytecode=True
from collections import Counter
from lib_common import *
from rank_and_audit import sortkey,weights,locate,LABELS,QUALITY,stability,PLACEHOLDER_RE
from compile_outputs import render,emit,violations,projection_rule,status_alias


NEXT_ACTIONS={
 '1':'rerun ingest_and_dedup.py; keep every raw ID mapped exactly once',
 '2':'rerun rank_and_audit.py; never edit scores or ranks by hand',
 '3':'fix evidence_anchors quotes and paths in judgments.json; rerun rank_and_audit.py',
 '4':'complete conflict_resolution and merge corrections; rerun rank_and_audit.py',
 '5':'align result.json with output_contract via compile_outputs.py --projection',
 '6':'complete semantic judgments and honest disclosures; rerun rank_and_audit.py',
 '7':'rerun compile_outputs.py to regenerate all six deliverables consistently'}


def has_heading(text,cn_title,en_pattern):
    return bool(re.compile(r'^#{1,6}\s*(?:(?:\d+(?:\.\d+)*|[一二三四五六])[.、)．]?\s*)?(?:'+re.escape(cn_title)+'|'+en_pattern+r')\s*$',
                           re.I|re.M).search(text))


def check(inv,a,proj,out):
    errors={str(i):[] for i in range(1,8)}
    def fail(i,msg):
        errors[str(i)].append(msg)
    rows=a['ranked_candidates']
    raw={r['raw_id']:r for r in inv['raw_records']}
    items={x['canonical_id']:x for x in inv['candidates']}
    if Counter(x for r in rows for x in r['merged_from_ids'])!=Counter(raw.keys()) or Counter(r['canonical_id'] for r in rows)!=Counter(items.keys()):
        fail(1,'raw/canonical conservation')
    c=a['summary']
    if c!=dict(raw=len(raw),canonical=len(rows),merged=len(raw)-len(rows),**{d:sum(r['decision']==d for r in rows) for d in ('include','maybe','exclude')}) or c!=a['funnel']:
        fail(1,'funnel counts')
    profile=a['rubric']
    w=weights(profile)
    keys=[sortkey(r,profile,w) for r in rows]
    if sorted(keys)!=keys or any((r['rank'],r['stratum_rank'],r['composite_score'])!=(i,key[0],-key[1]) for i,(r,key) in enumerate(zip(rows,keys),1)):
        fail(2,'ranking or score mismatch')
    if not 0<=a['top_k']<=len(rows):
        fail(2,'invalid k')
    if a['top_k_ids']!=[r['canonical_id'] for r in rows[:a['top_k']]] or a['stability_analysis']!=stability(rows,profile,a['top_k']):
        fail(2,'top k or sensitivity')
    if a['unverified_quotes']:
        fail(3,'unverified quotes')
    if a['merge_edges']!=inv['merge_edges']:
        fail(4,'merge log')
    if Counter(o['fixture_id'] for x in rows for o in x['opinions'])!=Counter(o['fixture_id'] for o in inv['opinions']):
        fail(4,'fixture coverage')
    for r in rows:
        cid=r['canonical_id']
        item=items.get(cid,{})
        for e in r['evidence_anchors']:
            if e['source_id'] not in item.get('merged_from_ids',[]) or locate(raw.get(e['source_id']),e)!=e:
                fail(3,cid+' invalid source anchor')
        if r['decision']!='maybe' and (not r['evidence_anchors'] or (r['text_quality'] in QUALITY and not (r['decision']=='exclude' and r['hard_exclusion']))):
            fail(3,cid+' evidence gap')
        for k in ('merged_from_ids','study_cluster_id','opinions','metadata_vs_text_conflicts','metadata','text_quality'):
            if r[k]!=item.get(k):
                fail(4,cid+' '+k+' mismatch')
        for k,v in [('opinions','annotator_disagreement'),('metadata_vs_text_conflicts','metadata_vs_text_conflict')]:
            if r[k] and (not r['conflict_resolution'].get(v) or v not in r['conflicts']):
                fail(4,cid+' unresolved '+k)
        if not all(0<=x<=1 for x in r['scores'].values()) or not 0<=r['trap_penalty']<=25 or not 0<=r['conflict_penalty']<=10:
            fail(2,cid+' component range')
        if r['assessment_mode']!='semantic' or LABELS.get(r['tier'])!=r['decision'] or not r['reason']:
            fail(6,cid+' incomplete assessment')
        if re.search(r'已完成人工复核|已检索全部数据库|全球召回率|human.reviewed by experts',r['reason'],re.I):
            fail(6,cid+' unsupported attestation')
        guarded=[('reason',r['reason']),('hard_exclusion',r['hard_exclusion']),('review_question',r['review_question'])]
        guarded+=[('evidence_anchors.quote',e.get('quote','')) for e in r['evidence_anchors']]
        guarded+=[('conflict_resolution.'+k,v) for k,v in r['conflict_resolution'].items()]
        for name,value in guarded:
            if value and PLACEHOLDER_RE.search(clean(value)):
                fail(6,cid+' placeholder text in '+name)
    if a['evidence']!=[dict(canonical_id=r['canonical_id'],anchors=r['evidence_anchors'],reason=r['reason']) for r in rows]:
        fail(3,'evidence list and row anchors differ')
    if set(q['canonical_id'] for q in a['human_review_queue'])!={r['canonical_id'] for r in rows if r['decision']=='maybe'}:
        fail(6,'review queue')
    if not all(x in a['uncertainty'] for x in a['advisory_issues']):
        fail(6,'missing advisory disclosure')
    expected=render(a,inv,proj)
    try:
        result=read(out/'result.json')
        errors['5']+=violations(result,inv['contract'])
        top=projection_rule(inv['contract'],inv['contract'])
        closed_no_case=top.get('additionalProperties') is False and 'case_id' not in top.get('properties',{})
        if not isinstance(result,dict) or (not closed_no_case and result.get('case_id')!=inv['case_id']) or a['case_id']!=inv['case_id']:
            fail(5,'case_id mismatch')
    except (OSError,ValueError):
        fail(5,'missing or malformed result')
    try:
        report_text=(out/'screening_report.md').read_text(encoding='utf8')
        for cn,en in [('去重归并与冲突裁定','Deduplication and Conflict Adjudication'),
                      ('逐条证据','Per-Record Evidence'),
                      ('六维分数与平局细则','Six-Dimension Scores and Tie-Breaks'),
                      ('排序与稳健性','Ranking and Robustness'),
                      ('待核查与限制','Pending Checks and Limitations')]:
            if not has_heading(report_text,cn,en):
                fail(7,'report missing section '+cn)
    except OSError:
        fail(7,'screening_report.md unreadable')
    if a['scope']!='provided snapshot only' or a['status']!=('completed' if rows else 'empty'):
        fail(6,'scope or status degraded')
    errors['6']+=a['blocking_issues']
    for name,value in expected.items():
        try:
            actual=read(out/name) if name.endswith('.json') else (out/name).read_text(encoding='utf8')
            if actual!=value:
                fail(7,name+' inconsistent')
        except (ValueError,OSError):
            fail(7,name+' unreadable')
    return errors


def main():
    p=cli('case','work','output')
    p.add_argument('--json',action='store_true')
    args=p.parse_args()
    work,out=args.work,args.output
    a=inv=None
    proj={}
    try:
        inv=read(work/'corpus_inventory.json')
        a=read(work/'ranked_audit.json')
        proj=read(work/'projection.json')
        if args.case and args.case.is_file() and not args.case.is_symlink() and args.case.stat().st_mode&0o444:
            case=read(args.case)
            inv['contract']=contract(case)
            if isinstance(case,dict) and case.get('case_id') is not None:
                inv['case_id']=clean(case['case_id'])
        errors=check(inv,a,proj,out)
    except Exception as exc:
        errors={str(i):[] for i in range(1,8)}
        errors['7'].append('audit failed '+str(exc))
    blocks=['G'+k+' '+e for k,values in errors.items() for e in values]
    if blocks:
        try:
            original=read(out/'screening_audit.json')
            if not a or len(original['ranked_candidates'])>len(a['ranked_candidates']) or (
                    (errors['1'] or errors['2'] or errors['3']) and original!=a and
                    len(original['ranked_candidates'])==len(inv['candidates']) and
                    not any(check(inv,original,proj,out)[g] for g in ('1','2','3','4'))):
                a=original
        except (OSError,ValueError,KeyError,TypeError,IndexError):
            pass
        try:
            a=dict(a,status='partial',blocking_issues=blocks,uncertainty=blocks+a['advisory_issues'])
            emit(out,render(a,inv,proj))
        except Exception:
            try:
                result=read(out/'result.json')
                top=projection_rule(inv['contract'],inv['contract']) if inv else {}
                props=top.get('properties',{})
                if 'status' in props or top.get('additionalProperties') is not False:
                    enum=seq(projection_rule(props.get('status',{}),inv['contract']).get('enum')) if inv else []
                    profile=(a or {}).get('rubric') or (inv or {}).get('profile') or read(PROFILE)
                    result['status']=status_alias('partial',enum,profile)
                    write(out/'result.json',result)
            except (OSError,ValueError,TypeError):
                pass
        try:
            if inv:
                summary=(a or {}).get('summary',{})
                assessed=sum(r.get('assessment_mode')=='semantic' for r in (a or {}).get('ranked_candidates',[]))
                canonical=len(inv['candidates'])
                write_partial_checkpoint(work,inv['case_id'],'gate_degraded',
                                         dict(summary,raw=len(inv['raw_records']),canonical=canonical,
                                              assessed=assessed,pending=canonical-assessed),
                                         'Gate degraded to partial; {} blocking issue(s) remain.'.format(len(blocks)),
                                         blocks,(a or {}).get('advisory_issues',[]),
                                         'Read gate_report.json, fix the reported gates, then rerun compile_outputs.py and audit_and_gate.py.')
        except (OSError,ValueError,TypeError,KeyError):
            pass
    report=dict(passed=not blocks,gates=errors,blocking_issues=blocks,advisory_issues=(a or {}).get('advisory_issues',[]),
                next_actions=['G'+k+': '+NEXT_ACTIONS[k] for k in sorted(errors) if errors[k]])
    write(work/'gate_report.json',report)
    if args.json:
        print(limited_json(dict(passed=report['passed'],gates={k:len(v) for k,v in errors.items()},
                                blocking_count=len(blocks),blocking_issues=blocks[:10],
                                next_actions=report['next_actions'],gate_report=str(work/'gate_report.json'))))
    else:
        text=dump(report)
        print(text if len(text)<3500 else limited_json(report))
    return 2 if blocks else 0


if __name__=='__main__':
    sys.exit(main())
