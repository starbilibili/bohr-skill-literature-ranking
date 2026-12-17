"""Inventory first. Preserve original identifiers separately from occurrence IDs."""
import sys
sys.dont_write_bytecode = True
from lib_common import *

FIELDS = {
    'id':'id paper_id record_id source_id candidate_id doc_id study_id key 编号 序号 文献编号',
    'title':'title paper_title document_title ti name 标题 题名 篇名 论文标题',
    'author':'author authors authorships creator first_author au 作者 第一作者',
    'year':'year publication_year pub_year date published publication_date py 年份 年 出版年 发表年份',
    'type':'type publication_type study_type document_type design article_type 类型 文献类型 研究类型',
    'abstract':'abstract summary description ab 摘要 内容摘要',
    'doi':'doi digital_object_identifier', 'arxiv':'arxiv arxiv_id','pmid':'pmid pubmed_id',
    'url':'url link 链接','path':'path file filename file_path pdf pdf_path full_text_path relative_path 文件路径',
    'journal':'journal venue source_title 期刊','trial':'trial_id registration registration_number cohort dataset trial',
    'text':'text full_text body content 正文','version':'version publication_status version_role'}
STRUCT = '.bib .bibtex .ris .enw .nbib .csv .tsv .json .jsonl .ndjson .yaml .yml'.split()
DOC = '.md .pdf .txt .tex .html .htm .xml .docx .markdown'.split()


RULE_KEYS = set('rubric criteria weights stratum_order constraints instructions taxonomy labels_definition screening_rules'.split())
STOPWORDS = set('a an and are as at be by can do does for from how in is it of on or that the this to was were what which with 的 和 与 在 是 对 及 或 了 是否 如何 以及 研究 关于 基于 通过 进行'.split())


def query_file(path):
    return path.suffix.lower() in ('.txt','.md','.markdown') and re.fullmatch(
        r'(?:search[_-]?)?(?:queries|query|检索式|查询)(?:[_-]?\d+)?',path.stem,re.I)


def author_name(person):
    if not isinstance(person,dict):
        return clean(person)
    if isinstance(person.get('author'),dict):
        person=person['author']
    return (clean(person.get('name')) or clean(person.get('display_name')) or
            ' '.join(filter(None,(clean(person.get('given')),clean(person.get('family'))))))


def fields(d):
    lower = {re.sub(r'[\s-]+','_',str(k).strip().lower()):v for k,v in d.items()}
    for key in FIELDS['author'].split():
        if isinstance(lower.get(key),(list,dict)):
            lower[key]='; '.join(filter(None,map(author_name,seq(lower[key]))))
    return {k:next((clean(lower[a]) for a in aliases.split() if clean(lower.get(a))), '')
            for k,aliases in FIELDS.items()}


def match(pattern,text):
    m = re.search(pattern,text,re.I|re.M)
    return m[1].strip() if m else ''


def design(s):
    if re.search(r'\b(review|survey|meta.analysis)\b|综述|荟萃分析',s,re.I):
        return 'review'
    if re.search(r'\b(trial|empirical|experiments?|experimental|randomi[sz]ed|cohort|original research)\b|试验|实证|实验',s,re.I):
        return 'empirical'
    return ''


def year(s):
    return int(match(r'\b((?:18|19|20)\d\d)(?!\d)',s) or 0) or None


def make(d,loc,index,role='export'):
    f = fields(d)
    text = f.pop('text')
    abstract = body(lines_of(f['abstract']))
    lines = lines_of(abstract+('\n' if abstract else '')+text)
    core = body(lines)
    if not f['title'] and text:
        f['title'] = next((l.strip('# ')[:300] for l in core.splitlines() if l.strip()),'')
    relevant = ' '.join([f['url'],core[:3000]])
    f['doi'] = match(r'(10\.\d{4,9}/[^\s<>"\]]+)',f['doi']+' '+relevant).lower().rstrip('.,;)')
    f['arxiv'] = match(r'((?:[a-z.-]+/\d{7}|\d{4}\.\d{4,5}))(?:v\d+)?', f['arxiv'] or match(r'(?:arxiv[: /]+|abs/)([\w./-]+)',relevant))
    f['pmid'] = match(r'(\d+)',f['pmid']) or match(r'PMID[: ]+(\d+)',core[:1500])
    f['trial'] = f['trial'] or match(r'\b(NCT\d{8})\b',core)
    f['year'] = year(f['year'])
    f['abstract'] = abstract
    ver = ' '.join([f['version'],f['type'],f['journal']]).lower()
    f['version'] = ('working_paper' if 'working' in ver else 'preprint' if re.search(r'preprint|arxiv|预印',ver)
                    else 'conference_proceedings' if re.search('conference|proceedings|会议',ver)
                    else 'version_of_record' if re.search(r'published|version.of.record|article|journal|vor|期刊',ver) or f['journal']
                    else 'preprint' if f['arxiv'] else 'unknown')
    raw = 'R'+digest(loc+'#'+str(index)+'#'+dump(d))[:16]
    return dict(raw_id=raw,location=loc,entry=index,source_role=role,original=d,metadata=f,
                body_hash=digest(body(lines_of(text))) if text.strip() and body(lines_of(text)) else None,
                lines=lines,text_quality='ok' if core else 'missing_abstract',attachments=[],metadata_vs_text_conflicts=[])


def attach(r,doc):
    f = r['metadata']
    core = body(doc['lines'])
    header = core[:2500]
    date = match(r'^(?:published(?:[ \t]+online)?|publication year|date published|出版年|发表时间)[ \t]*[:：][ \t]*([^\n]{4,40})',header)
    masthead = match(r'^Published(?:[ \t]+online)?[ \t]+(?:on[ \t]+)?(?:\d{1,2}[ \t]+)?'
                     r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|'
                     r'Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?[ \t]+'
                     r'(?:\d{1,2},?[ \t]+)?((?:19|20)\d\d)\b',header)
    y = year(date) or year(masthead) or doc['metadata']['year']
    typ = design(match(r'^(?:study type|article type|document type|design|研究类型|文献类型)[ \t]*[:：][ \t]*(.+)$',core))
    for k,old,new in [('year',f['year'],y),('type',design(f['type']),typ)]:
        if old and new and old!=new:
            r['metadata_vs_text_conflicts'].append(dict(field=k,export=f[k],text=new,source=doc['location']))
        if new:
            f[k]=new
    for k,v in doc['metadata'].items():
        if v and not f[k]:
            f[k]=v
    r['attachments'].append(dict(path=doc['location'],quality=doc['text_quality'],reader=doc['reader']))
    if core:
        for l in doc['lines']:
            l['source']=doc['location']
        r['lines']+=doc['lines']
        r['text_quality']='ok'
        r['body_hash']=digest(core)
        if not f['abstract']:
            f['abstract']=match(r'^(?:#+\s*)?(?:abstract|摘要)[:：\s]+(.+)',core)
    elif not r['lines']:
        r['text_quality']=doc['text_quality']


def opinion_key(o):
    f=fields(o)
    return next((clean(x) for x in (o.get('target_id'),o.get('canonical_id'),o.get('raw_id'),
                o.get('paper_id'),f['id'],f['doi'],o.get('paper'),f['title'],f['path']) if clean(x)),'')


def collect(obj,loc,raw,opinions,queries,mode='',trail='$',task_name='task.md'):
    def visit(value,kind,suffix):
        collect(value,loc,raw,opinions,queries,kind,trail+suffix,task_name)
    if isinstance(obj,list):
        for i,x in enumerate(obj,1):
            visit(x,mode,'['+str(i)+']')
        return
    if not isinstance(obj,dict):
        if mode=='queries':
            queries.append(obj)
        elif mode in LISTS and isinstance(obj,str):
            path=Path(obj.strip())
            if path.suffix.lower() in DOC and path.name not in (task_name,'task.md') and not query_file(path):
                raw.append(make({'path':obj.strip()},loc,trail))
        return
    f = fields(obj)
    children={k for k,v in obj.items() if isinstance(v,(list,dict))}
    container=bool(children & (LISTS-{'references'}))
    if children & OPINIONS and not opinion_key(obj):
        container=True
    reviewer = any(re.match(r'(?:reviewer|annotator|rater|screener|opinion)',str(k),re.I) for k in obj)
    fixture = mode in OPINIONS or (reviewer and not f['title'] and not f['abstract'])
    if mode not in ('case','queries') and not container and fixture:
        if opinion_key(obj):
            opinions.append(dict(source_role='input_fixture',fixture_id=loc+':'+trail,original=obj))
            return
        if not OPINIONS.intersection(obj):
            for key,val in obj.items():
                if key in RULE_KEYS or key in CONTRACTS:
                    continue
                for j,v in enumerate(seq(val)):
                    visit(dict(v if isinstance(v,dict) else {'opinion':v},target_id=key),'opinions','.'+str(key)+str(j))
            return
    if mode=='queries' or 'query' in obj or 'search_query' in obj:
        if mode=='case':
            queries.append(obj.get('query') or obj.get('search_query'))
        else:
            queries.append({k:v for k,v in obj.items() if k not in LISTS and k not in CONTRACTS})
    if mode not in ('case','queries') and not container and (f['doi'] or f['pmid'] or f['arxiv'] or
            f['abstract'] or f['title'] or f['path'] or (f['id'] and mode in LISTS)):
        if not (f['path'] and Path(f['path']).suffix.lower() in STRUCT and not f['doi']):
            raw.append(make(obj,loc,trail))
        for k in sorted(OPINIONS.intersection(obj)):
            for j,v in enumerate(seq(obj[k])):
                visit(dict(v if isinstance(v,dict) else {'label':v},target_id=opinion_key(obj)),k,'.'+k+str(j))
        return
    for k,v in obj.items():
        if k in CONTRACTS or k in RULE_KEYS:
            continue
        if mode in LISTS and isinstance(v,dict) and k not in LISTS|OPINIONS and fields(v)['title'] and not fields(v)['id']:
            v=dict(v,id=k)
        if isinstance(v,(dict,list)) or k in LISTS:
            kind=k if k in LISTS|OPINIONS else ''
            if mode in OPINIONS and k in LISTS:
                kind=mode
            visit(v,kind,'.'+str(k))


def names(s):
    return [re.sub(r'[^\w]','',v.split(',')[0].strip().split()[-1])
            for v in re.split(r'\s+and\s+|[;；、]',normalize_text(s)) if v.split(',')[0].strip()]


def title(s):
    return re.sub(r'[\W_]','',normalize_text(s))


def cluster(raw,profile,question):
    parents = {r['raw_id']:r['raw_id'] for r in raw}
    def root(k):
        while k!=parents[k]:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k
    def union(a,b):
        a,b = root(a),root(b)
        parents[max(a,b)] = min(a,b)
    edges,links,seen = [],[],[]
    for r in raw:
        f,k = r['metadata'],r['raw_id']
        t,a,w,y = title(f['title']),names(f['author']),tokens(f['title']),f['year']
        keys = {(p,f[p]) for p in ('doi','pmid','arxiv') if f[p]}
        if r.get('body_hash'):
            keys.add(('sha256',r['body_hash']))
        for other,j,u,b,v,z,ids in seen:
            shared = set(a)&set(b)
            reason = ''
            if keys&ids:
                reason = 'L1 '+sorted(keys&ids)[0][0]
            elif t and t==u and a and b and a[0]==b[0] and y and z and abs(y-z)<=1:
                reason='L2 title/author/year'
            elif shared and w and len(w&v)/len(w|v)>=.85 and (not y or not z or abs(y-z)<=1 or f['version']=='preprint' or other['version']=='preprint'):
                reason='L3 title similarity'
            elif shared and len(shared)*2>=len(set(a)|set(b)) and f['trial'] and f['trial']==other['trial']:
                links.append((k,j))
            if reason and root(k)!=root(j):
                union(k,j)
                edges.append(dict(left=k,right=j,reason=reason))
        seen.append((f,k,t,a,w,y,keys))
    groups = {}
    for r in raw:
        groups.setdefault(root(r['raw_id']),[]).append(r)
    for l,h in links:
        union(l,h)
    items = []
    for group in groups.values():
        def preference(r):
            f=r['metadata']
            return (-profile['versions'].index(f['version']),-len(r['lines']),-sum(map(bool,f.values())),r['raw_id'])
        group.sort(key=preference)
        best = group[0]
        f = dict(best['metadata'])
        for r in group:
            for k,v in r['metadata'].items():
                if not f[k] and k in ('title','author','abstract','trial'):
                    f[k]=v
        src = next((r for r in group if r['lines']),best)
        missing = [k for k in ('title','author','year','abstract','doi') if not f[k]]
        evidence = f['abstract'] or '\n'.join(line for line in body(src['lines']).splitlines()
                                            if title(line)!=title(f['title']))
        hits = (tokens(question) & tokens(f['title'])) - tokens(evidence) - STOPWORDS
        items.append(dict(canonical_id=best['raw_id'],metadata=f,study_cluster_id='S'+root(best['raw_id'])[1:],
                          merged_from_ids=[r['raw_id'] for r in group],missing_fields=missing,text_quality=src['text_quality'],
                          keyword_trap_signals=sorted(hits),opinions=[],
                          metadata_vs_text_conflicts=[c for r in group for c in r['metadata_vs_text_conflicts']]))
    return sorted(items,key=lambda x:x['canonical_id']), edges


def packets(inv,work):
    head = '# 有限快照 | '+inv['case_id']+'\n'+inv['question']+'\n'+inv['task']+'\n查询 '+dump(inv['queries'])[:2400]+'\n'
    lookup={r['raw_id']:r for r in inv['raw_records']}
    chunks=[]
    for item in inv['candidates']:
        f=item['metadata']
        info = {k:v for k,v in item.items() if k not in ('metadata','merged_from_ids') and v}
        s = '\n## '+item['canonical_id']+' '+f['title']+'\n'+dump(info)+'\n'
        for rid in item['merged_from_ids']:
            r=lookup[rid]
            s += '\n### '+rid+' '+r['location']+' '+str(r['entry'])+'\n'
            s += ' | '.join(k+'='+str(v) for k,v in r['metadata'].items() if v and k!='abstract')+'\n'
            s += '\n'.join(l.get('source',r['location'])+' p{page}:L{line} {text}'.format(**l) for l in r['lines'] if not l['in_references'])[:1800]+'\n'
        chunks.append(s)
    if len(chunks)>40:
        for i in range(0,len(chunks),30):
            name='screening_packet_'+str(i//30+1)+'.md'
            write(work/name,head+''.join(chunks[i:i+30]))
            head+='\n- '+name+'\n'
    else:
        head+=''.join(chunks)
    write(work/'screening_packet.md',head)


def skeleton_entry(item,profile):
    resolutions={}
    if item['opinions']:
        resolutions['annotator_disagreement']=''
    if item['metadata_vs_text_conflicts']:
        resolutions['metadata_vs_text_conflict']=''
    return dict(canonical_id=item['canonical_id'],decision='',tier='',relevance='',confidence='',reason='',
                criteria=[],scores={k:None for k in profile['weights']},
                hard_criteria_passed_count=None,evidence_strength_rank=None,
                evidence_anchors=[],traps=[],hard_exclusion=None,review_question=None,
                conflict_resolution=resolutions)


def build_skeleton(inv):
    return [skeleton_entry(item,inv['profile']) for item in inv['candidates']]


def build_guide(inv):
    lookup={r['raw_id']:r for r in inv['raw_records']}
    candidates=[]
    for item in inv['candidates']:
        f=item['metadata']
        required=[]
        if item['opinions']:
            required.append('annotator_disagreement')
        if item['metadata_vs_text_conflicts']:
            required.append('metadata_vs_text_conflict')
        candidates.append(dict(canonical_id=item['canonical_id'],input_id=f['id'],title=f['title'],year=f['year'],
                               version=f['version'],text_quality=item['text_quality'],missing_fields=item['missing_fields'],
                               valid_source_ids=[dict(source_id=rid,path=lookup[rid]['location'],entry=lookup[rid]['entry'])
                                                 for rid in item['merged_from_ids']],
                               keyword_trap_signals=item['keyword_trap_signals'],required_conflict_keys=required,
                               required_text_anchor_paths=sorted({c['source'] for c in item['metadata_vs_text_conflicts']})))
    return dict(case_id=inv['case_id'],question=inv['question'],top_k=inv['top_k'],
                enum_cheat_sheet=dict(decision=['include','maybe','exclude'],
                                      tier=['core_evidence','method_reference','needs_human_review','background_context','excluded_noise'],
                                      relevance=['direct','indirect','irrelevant','uncertain'],confidence=['low','medium','high']),
                candidates=candidates)


def main():
    p=cli('input','case','task','work','output','rubric')
    p.add_argument('--exclude',nargs='+',default=[])
    p.add_argument('--emit-skeleton',action='store_true')
    p.add_argument('--skeleton-out',type=Path)
    a=p.parse_args()
    base=a.input.absolute()
    casepath=(a.case or base/'case.json').absolute()
    taskpath=(a.task or base/'task.md').absolute()
    raw,docs,opinions,queries,skips,blocks,advice=[],[],[],[],[],[],[]
    def issue(loc,why,hard=True):
        skips.append(dict(path=loc,reason=why))
        (blocks if hard else advice).append(str(loc)+' '+why)
    def allowed(path):
        m=path.stat().st_mode
        return bool(m&0o444 and os.access(path,os.R_OK) and (not path.is_dir() or (m&0o111 and os.access(path,os.X_OK))))
    def walk(path):
        loc=path.relative_to(base).as_posix()
        try:
            if loc!='.' and (loc in {Path(v).as_posix() for v in a.exclude} or path in [a.work.absolute(),a.output.absolute()]):
                issue(loc,'excluded',False)
            elif path.name in ('.DS_Store','__MACOSX','Thumbs.db','__pycache__') or path.suffix=='.pyc':
                return
            elif path.is_symlink():
                issue(loc,'symlink',False)
            elif not allowed(path):
                issue(loc,'permission_denied')
            elif path.is_dir():
                for child in sorted(path.iterdir()):
                    yield from walk(child)
            elif path.is_file():
                yield path,loc
            else:
                issue(loc,'special_file',False)
        except OSError:
            issue(loc,'permission_denied')
    case,task={},''
    paths=list(walk(base))
    for special in (casepath,taskpath):
        if base not in special.parents and special.is_file() and not special.is_symlink() and allowed(special):
            paths.append((special,str(special)))
    for path,loc in paths:
        ext=path.suffix.lower()
        try:
            data=path.read_bytes()
            if path==taskpath:
                task=decode_text(data)
            elif path==casepath or ext in STRUCT:
                obj=structured(ext,data)
                mode='records' if isinstance(obj,list) else ''
                if path==casepath:
                    case=obj if isinstance(obj,dict) else {}
                    mode='case' if case else 'records'
                elif re.search('opinion|annotation|reviewer|annotator|disagreement|conflict|fixture|adjudicat',path.stem,re.I):
                    mode='opinions'
                if ext in ('.jsonl','.ndjson') and None in obj:
                    for n,row in enumerate(obj,1):
                        if row is None and decode_text(data).splitlines()[n-1].strip():
                            issue(loc+'#'+str(n),'invalid_json_line')
                collect(obj,loc,raw,opinions,queries,mode,task_name=taskpath.name)
            elif ext in DOC:
                if query_file(path):
                    queries.append(dict(path=loc,query=decode_text(data)))
                    continue
                s,q,reader,meta=document(path,data,a.stdlib_only)
                if not isinstance(meta,dict):
                    meta={}
                doc=make(dict(meta,text=s),loc,1,'paper')
                doc.update(text_quality=q,reader=reader)
                docs.append(doc)
                if q!='ok':
                    issue(loc,q)
            else:
                issue(loc,'unsupported_format',False)
        except Exception as exc:
            issue(loc,'parse_error '+type(exc).__name__)
    # A path inventory describes attachments, not a second occurrence of a search hit.
    actual={d['location'] for d in docs}
    raw[:]=[r for r in raw if not (r['metadata']['path'].removeprefix('/input/').removeprefix('./') in actual
           and not any(r['metadata'][k] for k in ('id','title','doi','abstract','author','year')))]
    exports=list(raw)
    for doc in docs:
        f=doc['metadata']
        loc=doc['location']
        def fits(r):
            g=r['metadata']
            ref=g['path'].removeprefix('/input/').removeprefix('./')
            if ref:
                return ref==loc or (Path(r['location']).parent/ref).as_posix()==loc
            if g['doi'] and f['doi'] and g['doi']!=f['doi']:
                return False
            return ((g['id'] and g['id']==Path(loc).stem)
                    or (g['doi'] and g['doi']==f['doi']) or (g['title'] and title(g['title'])==title(f['title'])))
        matches=[r for r in exports if fits(r)]
        if not matches:
            record=make(doc['original'],loc,1,'paper')
            record['lines']=[]
            matches=[record]
            raw.append(record)
        for r in matches:
            attach(r,doc)
    for r in raw:
        if r['metadata']['path'] and not r['attachments']:
            issue(r['metadata']['path'],'missing_source')
    profile=read(a.rubric)
    question=clean(find_field(case,['research_question','research_questions','question','topic','query']) or task[:500])
    items,edges=cluster(raw,profile,question)
    index={r['raw_id']:r for r in raw}

    def matches_opinion(key,r):
        f=r['metadata']
        locations=[r['location'],f['path']]+[a['path'] for a in r['attachments']]
        identifiers=[r['raw_id'],f['id'],f['doi']]+locations+[Path(p).stem for p in locations]
        return (any(key==v.casefold() for v in identifiers) or
                bool(title(key) and title(key)==title(f['title'])))

    for op in opinions:
        key=re.sub(r'^https?://(?:dx\.)?doi\.org/','',opinion_key(op['original']).casefold())
        found=[item for item in items if key and any(matches_opinion(key,index[rid]) for rid in item['merged_from_ids'])]
        if len(found)==1:
            found[0]['opinions'].append(op)
        else:
            blocks.append('unmatched or ambiguous opinion '+op['fixture_id'])
    if not question and raw:
        blocks.append('missing research question')
    if not items:
        advice.append('empty snapshot')
    inv=dict(case_id=clean(case.get('case_id',case.get('id',base.name))) or base.name,question=question,task=task,
             queries=queries,contract=contract(case),raw_records=raw,candidates=items,merge_edges=edges,
             opinions=opinions,skipped=skips,blocking_issues=blocks,advisory_issues=advice,profile=profile,
             top_k=find_field(case,['top_k','k']),stratum_order=find_field(case,['stratum_order']))
    write(a.work/'corpus_inventory.json',inv)
    from compile_outputs import project
    provisional=[dict(item,rank=i,composite_score=0.0,decision='maybe',tier='needs_human_review',confidence='low',
                      relevance='uncertain',reason='Inventory checkpoint only; semantic screening pending.',evidence_anchors=[])
                 for i,item in enumerate(items,1)]
    preliminary=dict(case_id=inv['case_id'],status='partial',summary=dict(raw=len(raw),canonical=len(items),pending=len(items)),
                     top_k=0,change_records=['inventory only'],question=question,queries=queries,
                     ranked_candidates=provisional,evidence=edges,uncertainty=blocks+advice+['screening pending'],sources=[r['location'] for r in raw])
    write(a.output/'result.json',project(preliminary,inv['contract'],{},profile))
    packets(inv,a.work)
    skeleton=build_skeleton(inv)
    write(a.skeleton_out or a.work/'judgments_skeleton.json',skeleton)
    if len(skeleton)>30:
        for i in range(0,len(skeleton),30):
            write(a.work/('judgments_skeleton_batch_'+str(i//30+1)+'.json'),skeleton[i:i+30])
    write(a.work/'judgments_guide.json',build_guide(inv))
    write_partial_checkpoint(a.work,inv['case_id'],'inventory',
                             dict(raw=len(raw),canonical=len(items),pending=len(items)),
                             'Inventory and deduplication complete; semantic judgments pending for all canonical records.',
                             blocks,advice,
                             'Fill real decisions and quotes into judgments_skeleton.json, save as judgments.json, then run rank_and_audit.py.')
    print(len(raw),'raw ->',len(items),'canonical',blocks,advice)


if __name__=='__main__':
    main()
