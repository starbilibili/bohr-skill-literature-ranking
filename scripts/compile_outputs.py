"""Map canonical results onto a case-specific contract without losing the audit."""
import sys
sys.dont_write_bytecode=True
from lib_common import *

ALIASES={
 'results':'ranked_candidates','records':'ranked_candidates','candidates':'ranked_candidates',
 'ranking':'ranked_candidates','rankings':'ranked_candidates','screening_results':'ranked_candidates',
 'ranked_results':'ranked_candidates','papers':'ranked_candidates','items':'ranked_candidates',
 'screened_records':'ranked_candidates','ranked_papers':'ranked_candidates','all_records':'ranked_candidates',
 'screening_decisions':'ranked_candidates','main_result':'ranked_candidates',
 'query':'queries','search_queries':'queries','research_question':'question','search_scope':'scope',
 'evidence_records':'evidence','source_locations':'sources','uncertainties':'uncertainty','limitations':'uncertainty',
 'warnings':'advisory_issues','changes':'change_records','change_log':'change_records','run_status':'status',
 'metrics':'funnel','counts':'funnel','review_queue':'human_review_queue','deduplication':'merge_edges',
 'omissions':'skipped','top_k_results':'top_candidates','k':'top_k','score':'composite_score','label':'decision',
 'rationale':'reason','priority':'rank','paper_id':'id','record_id':'id','candidate_id':'id','source_id':'id',
 'total':'canonical','total_records':'raw','total_candidates':'canonical','raw_count':'raw',
 'canonical_count':'canonical','included_count':'include','excluded_count':'exclude','maybe_count':'maybe',
 'included':'include','excluded':'exclude','pending':'maybe','top_k_candidates':'top_candidates',
 'candidate_set':'ranked_candidates','screening_table':'ranked_candidates','ranked_list':'ranked_candidates',
 'deduplication_log':'merge_edges','audit_trail':'change_records','uncertainty_notes':'uncertainty',
 'source_trace':'sources','screening_status':'decision','relevance_label':'relevance','priority_rank':'rank'}
TYPES={'string':str,'integer':int,'number':(int,float),'object':dict,'array':list,'boolean':bool,'null':type(None)}


SCHEMA_KEYS = set('type enum const nullable properties required items anyOf oneOf allOf $ref minimum maximum minLength maxLength minItems maxItems additionalProperties'.split())


def type_name(s):
    m=re.match(r'\s*(\w+)\b',s.lower())
    return m[1] if m and m[1] in TYPES else ''


def schema(spec):
    if isinstance(spec,str):
        typ=type_name(spec)
        return {'type':typ} if typ in TYPES else {}
    if isinstance(spec,list):
        spec={'fields':spec}
    if not isinstance(spec,dict):
        return {}
    # 'items' is also a common field name in shorthand result contracts.
    explicit=SCHEMA_KEYS-{'type','required','additionalProperties','items'}
    types=seq(spec.get('type'))
    if (not spec or 'text_spec' in spec or explicit.intersection(spec)
            or (types and all(isinstance(t,str) and t in TYPES for t in types))
            or (isinstance(spec.get('items'),dict) and set(spec)<= {'items','$defs','$schema','description'})):
        return spec
    fields=spec.get('fields',spec.get('required_fields',spec))
    if isinstance(fields,list):
        fields={x.get('name',x.get('field')) if isinstance(x,dict) else x:x if isinstance(x,dict) else {} for x in fields}
    if not isinstance(fields,dict):
        return {'text_spec':str(fields)}
    metadata={'required','additionalProperties','description','$schema','$defs','definitions','title_spec'}
    props={k:v for k,v in fields.items() if k and k not in metadata}
    if not {'fields','required_fields','required'}.intersection(spec):
        if not props or not all((isinstance(v,str) and type_name(v)) or
                                (isinstance(v,dict) and SCHEMA_KEYS.intersection(v)) for v in props.values()):
            return {'text_spec':dump(spec)}
    return dict(type='object',properties=props,required=spec.get('required',list(props)),
                additionalProperties=spec.get('additionalProperties',True))


def resolve(rule,root):
    # Follow local JSON Pointers only. Leave broken/cyclic references visible to Gate 5.
    rule=schema(rule)
    seen=set()
    while '$ref' in rule:
        ref=rule['$ref']
        if not isinstance(ref,str) or not ref.startswith('#/') or ref in seen:
            break
        seen.add(ref)
        target=root
        try:
            for part in ref[2:].split('/'):
                part=part.replace('~1','/').replace('~0','~')
                target=target[int(part)] if isinstance(target,list) and part.isdigit() else target[part]
        except (KeyError,IndexError,TypeError,ValueError):
            break
        rule={**schema(target),**{k:v for k,v in rule.items() if k!='$ref'}}
    return rule


def projection_rule(rule,root):
    rule=resolve(rule,root)
    for union in ('anyOf','oneOf'):
        branches=[resolve(s,root) for s in rule.get(union,[])]
        if any('null' in seq(s.get('type')) for s in branches):
            non_null=[s for s in branches if s.get('type')!='null']
            base=non_null[0] if len(non_null)==1 else {}
            rule={**base,**rule,'nullable':True}
    return rule


def get(obj,path):
    for k in path.split('.'):
        if isinstance(obj,dict):
            obj=obj.get(k)
        elif isinstance(obj,list) and k.isdigit() and int(k)<len(obj):
            obj=obj[int(k)]
        else:
            return None
    return obj


def compatible(v,t):
    return t in TYPES and isinstance(v,TYPES[t]) and not (t in ('integer','number') and isinstance(v,bool))


def status_alias(value,enum,profile):
    aliases=profile['status']
    if value in enum:
        return value
    for kind in {'empty':['empty','completed'],'failed':['failed','partial'],'partial':['partial','failed']}.get(value,[value]):
        for s in enum:
            if str(s).casefold().replace('-','_').replace(' ','_') in aliases.get(kind,[]):
                return s
    return value


def project(data,spec,projection,profile):
    root=dict(data)
    root['included']=[r for r in data.get('ranked_candidates',[]) if r.get('decision')=='include']
    root['excluded']=[r for r in data.get('ranked_candidates',[]) if r.get('decision')=='exclude']
    root['pending']=[r for r in data.get('ranked_candidates',[]) if r.get('decision')=='maybe']
    root['top_candidates']=data.get('ranked_candidates',[])[:data.get('top_k',0)]
    def convert(value,rule,key='',path=''):
        rule=projection_rule(rule,spec)
        types=seq(rule.get('type'))
        if value is None:
            return None
        if key in ('status','run_status') and isinstance(value,str):
            value=status_alias(value,rule.get('enum',[]),profile)
        if 'string' in types and not any(compatible(value,t) for t in types):
            if isinstance(value,dict):
                return ' · '.join(str(k)+'='+str(v) for k,v in value.items() if isinstance(v,(int,str,float)))
            if isinstance(value,list):
                return ' | '.join(convert(x,'string') or '' for x in value)
            return str(value)
        if isinstance(value,list):
            return [convert(x,rule.get('items',{}),'',path+'[]') for x in value]
        if isinstance(value,dict):
            props=rule.get('properties',{})
            obj={} if rule.get('additionalProperties') is False else dict(value)
            for name in dict.fromkeys(list(props)+seq(rule.get('required'))):
                sub=projection_rule(props.get(name,{}),spec)
                dest=(path+'.' if path else '')+name
                source=projection.get(dest) if name not in ('status','run_status','case_id') else None
                alias=ALIASES.get(name,name)
                v=get(root,source) if source else value.get(name,value.get(alias))
                if not path and not source and name not in value:
                    v=root.get(name,root.get(alias,v))
                if not source and name not in value and 'metadata' in value:
                    v=value['metadata'].get(alias,v)
                    if alias=='id' and not v:
                        v=value['canonical_id']
                    if name=='evidence':
                        v=value.get('evidence_anchors')
                if not source and not path and name in ('result','results','main_result','screening','data','output') and 'object' in seq(sub.get('type')):
                    v=data
                if v is None and not (sub.get('nullable') or 'null' in seq(sub.get('type'))):
                    obj.pop(name,None)
                    continue
                obj[name]=convert(v,sub,name,dest)
            return obj
        return value
    result=convert(data,spec)
    if not isinstance(result,dict):
        result=dict(data)
    result['case_id']=data['case_id']
    if 'status' not in result and 'run_status' not in result and projection_rule(spec,spec).get('additionalProperties') is not False:
        result['status']=data['status']
    return result


def violations(v,spec,path='$',root=None,active=()):
    if root is None:
        root=spec
    if id(spec) in active:
        return [path+' recursive schema']
    rule=resolve(spec,root)
    if '$ref' in rule:
        return [path+' unresolved $ref']
    if v is None and rule.get('nullable'):
        return []
    errors=[]
    for key in ('anyOf','oneOf'):
        if key in rule:
            matches=sum(not violations(v,s,path,root,active+(id(spec),)) for s in rule[key])
            if not matches or (key=='oneOf' and matches!=1):
                errors.append(path+' '+key)
    if 'type' in rule and not any(compatible(v,t) for t in seq(rule['type'])):
        errors.append(path+' type')
    if 'enum' in rule and v not in rule['enum']:
        errors.append(path+' enum')
    if 'const' in rule and v!=rule['const']:
        errors.append(path+' const')
    if isinstance(v,dict):
        props=rule.get('properties',{})
        for k in seq(rule.get('required')):
            if k not in v:
                errors.append(path+'.'+k+' required')
        for k,x in v.items():
            if k in props:
                errors+=violations(x,props[k],path+'.'+k,root)
            elif rule.get('additionalProperties') is False:
                errors.append(path+'.'+k+' undeclared')
    if isinstance(v,str) and (len(v)<rule.get('minLength',0) or len(v)>rule.get('maxLength',len(v))):
        errors.append(path+' length')
    if type(v) in (int,float) and (v<rule.get('minimum',v) or v>rule.get('maximum',v)):
        errors.append(path+' range')
    if isinstance(v,list):
        if len(v)>rule.get('maxItems',len(v)):
            errors.append(path+' maxItems')
        if len(v)<rule.get('minItems',0):
            errors.append(path+' minItems')
        for i,x in enumerate(v):
            errors+=violations(x,rule.get('items',{}),path+'['+str(i)+']',root)
    return errors


def safe(x):
    return ' '.join(str(x).split()).replace('|','\\|').replace('<','&lt;')


def table(headers,rows):
    def line(row):
        return '| '+' | '.join(safe(c) for c in row)+' |\n'
    return line(headers)+line(['---']*len(headers))+''.join(map(line,rows))


def render(a,inv,projection):
    rows=a['ranked_candidates']
    result=project(a,inv['contract'],projection,a['rubric'])
    c=a['summary']
    intro='# 文献筛选 · '+safe(a['case_id'])+'\n\n'+safe(a['question'])+'\n\n'
    intro+='**{}** · 仅限输入快照 · 原始 {} → 规范 {} · 保留 {} · 待定 {} · 排除 {} · k = {}\n\n'.format(
        a['status'],c['raw'],c['canonical'],c['include'],c['maybe'],c['exclude'],a['top_k'])
    intro+=table(['位次','题名','年份','层级','得分','置信度','理由'],
                 [[r['rank'],r['metadata']['title'] or r['canonical_id'],r['metadata']['year'] or '未知',
                   r['tier'],r['composite_score'],r['confidence'],r['reason']] for r in rows])
    notes='\n## 待核查与限制\n\n'+''.join('- '+safe(x)+'\n' for x in a['uncertainty'] or ['未发现阻断项'])
    notes+=''.join('- '+q['canonical_id']+' '+safe(q['question'])+'\n' for q in a['human_review_queue'])
    report=intro+'\n## 逐条证据\n\n'
    report+=table(['位次','原始 ID','文件与位置','核验引文','冲突处理'],
        [[r['rank'],e.get('source_id',r['canonical_id']),e.get('path',r['sources'][0]['path'])+' '+(
          'p{} L{}–p{} L{}'.format(e['page'],e['line'],e['end_page'],e['end_line']) if 'page' in e else str(e.get('entry',''))+' '+str(e.get('field',''))),
          e.get('quote','证据不足'),' / '.join(map(clean,r['conflict_resolution'].values()))]
         for r in rows for e in r['evidence_anchors'] or [{}]])
    report+='\n## 排序与稳健性\n\n'+' → '.join(a['rubric']['tie_break'])+'\n\n'
    report+=table(['维度','倍数','Kendall τ','Top-k Jaccard','最大位移'],
                  [[s[k] for k in ('field','factor','kendall_tau','top_k_jaccard','max_rank_drift')] for s in a['stability_analysis']])
    brief=intro.split('| 位次')[0]+''.join('{}. {} — {}\n'.format(r['rank'],safe(r['metadata']['title']),safe(r['reason'])) for r in rows[:a['top_k']])
    buf=io.StringIO()
    writer=csv.writer(buf,lineterminator='\n')
    keys='rank canonical_id decision tier composite_score relevance confidence reason study_cluster_id review_question'.split()
    meta='id title author year doi arxiv pmid version'.split()
    writer.writerow(keys+meta+['merged_from_ids','source_paths']+list(a['rubric']['weights']))
    for r in rows:
        cells=[r[k] for k in keys]+[r['metadata'][k] for k in meta]+[' '.join(r['merged_from_ids']),' | '.join(s['path'] for s in r['sources'])]+list(r['scores'].values())
        writer.writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x for x in cells])
    def log_record(record):
        from ingest_and_dedup import FIELDS
        entry={k:v for k,v in record.items() if k!='lines'}
        entry['original']={k:v for k,v in record['original'].items()
                           if re.sub(r'[\s-]+','_',k.strip().lower()) not in FIELDS['text'].split()}
        return entry
    log=dict(merge_edges=inv['merge_edges'],opinions=inv['opinions'],skipped=inv['skipped'],
             records=[log_record(r) for r in inv['raw_records']],
             clusters=[{k:r[k] for k in ('canonical_id','study_cluster_id','merged_from_ids','conflicts','conflict_resolution','metadata_vs_text_conflicts')} for r in rows])
    return {'result.json':result,'screening_report.md':report+notes,'ranked_candidates.csv':buf.getvalue(),
            'screening_audit.json':a,'dedup_and_conflicts.json':log,'final_reply_brief.md':brief+notes}


def emit(out,files):
    for name,value in files.items():
        write(out/name,value)


def main():
    p=cli('case','work','output','rubric')
    p.add_argument('--projection')
    a=p.parse_args()
    inv=read(a.work/'corpus_inventory.json')
    if a.case and a.case.is_file() and not a.case.is_symlink() and a.case.stat().st_mode&0o444:
        try:
            inv['contract']=contract(read(a.case))
        except ValueError:
            pass
    proj=a.projection or '{}'
    proj=json.loads(proj) if proj.strip().startswith('{') else read(proj)
    write(a.work/'projection.json',proj)
    audit=read(a.work/'ranked_audit.json')
    files=render(audit,inv,proj)
    emit(a.output,files)
    print('contract',violations(files['result.json'],inv['contract']) or 'OK')


if __name__=='__main__':
    main()
