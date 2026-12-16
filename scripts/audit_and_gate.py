"""Seven independent checks on work state and compiled deliverables."""
import sys
sys.dont_write_bytecode=True
from collections import Counter
from lib_common import *
from rank_and_audit import sortkey,weights,locate,LABELS,QUALITY,stability
from compile_outputs import render,emit,violations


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
        if not isinstance(result,dict) or result.get('case_id')!=inv['case_id'] or a['case_id']!=inv['case_id']:
            fail(5,'case_id mismatch')
    except (OSError,ValueError):
        fail(5,'missing or malformed result')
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
                result['status']='partial'
                write(out/'result.json',result)
            except (OSError,ValueError,TypeError):
                pass
    report=dict(passed=not blocks,gates=errors,blocking_issues=blocks,advisory_issues=(a or {}).get('advisory_issues',[]))
    write(work/'gate_report.json',report)
    print(dump(report))
    return 2 if blocks else 0


if __name__=='__main__':
    sys.exit(main())
