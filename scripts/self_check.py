"""Package checks and isolated reproducibility probe, Python 3.9+."""
import sys
sys.dont_write_bytecode=True
import py_compile
from lib_common import *
from compile_outputs import violations

REPO_URL_RE=r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?'
HOST_PATH_RE=r'/(?:Users|home)/|(?<![A-Za-z0-9_])[A-Za-z]:\\'


def require(condition,message):
    if not condition:
        raise ValueError(message)


def github_file():
    path=ROOT/'GITHUB_URL.txt'
    if not path.is_file():
        return None
    lines=path.read_text(encoding='utf8').splitlines()
    require(lines and re.fullmatch(REPO_URL_RE,lines[0].strip()),'GITHUB_URL.txt first line must be a repo URL')
    require(len(lines)<=2,'GITHUB_URL.txt allows at most one optional relative path line')
    if len(lines)==2:
        rel=lines[1].strip()
        require(rel and not rel.startswith(('/','http')) and (ROOT/rel).is_file(),'GITHUB_URL.txt second line must be an existing relative path')
    return lines[0].strip()


def package(tmp):
    count=size=0
    for p in sorted(ROOT.rglob('*')):
        require(not p.is_symlink() and p.name not in ('__pycache__','.DS_Store') and p.suffix not in ('.pyc','.pyo'),str(p))
        if p.is_dir():
            continue
        require(p.is_file() and p.suffix in ('','.md','.json','.bib','.py','.txt'),str(p))
        buf=p.read_bytes()
        text=buf.decode('utf8')
        count+=1
        size+=len(buf)
        require(len(buf)<=500000 and not re.search('[\x00-\x08\x0b-\x1f]',text.replace('\r','')),str(p))
        require(not re.search(r'-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|(?:sk-|ghp_)[A-Za-z0-9_-]{24,}|(?:password|api[_-]?key|access_token)\s*[:=]\s*["\x27]\S{8,}',text,re.I),str(p))
        require(not re.search(HOST_PATH_RE,text),'host path leak '+p.name)
        if p.suffix=='.py':
            py_compile.compile(str(p),cfile=str(tmp/(str(count)+'.pyc')),doraise=True)
        if p.suffix=='.json':
            read(p)
    require(count<=50 and size<=2000000,'package limits')
    github_file()
    doc=(ROOT/'SKILL.md').read_text(encoding='utf8')
    require(165<=len(doc.splitlines())<=195,'SKILL length')
    meta=yaml_data(doc.split('---',2)[1])
    require(doc.startswith('---\n') and set(meta)=={'name','description'},'frontmatter keys')
    require(meta.get('name')=='literature-screening-ranking' and meta.get('description'),'frontmatter values')
    require(': ' not in str(meta['description']),'description must not contain unescaped colon-space')
    require(not re.search(r'(?m)^\s*cd\s|\bcd\s+/skills|set -euo pipefail',doc),'SKILL cd/pipefail')
    require(not re.search(r'\bcat\s+["$\w./]',doc),'SKILL bare cat')
    require('](resources/' not in doc and '](schemas/' not in doc,'SKILL relative resource links')
    blocks=re.findall(r'```sh\n(.*?)```',doc,re.S)
    require(len(blocks)>=5,'SKILL command blocks')
    for block in blocks:
        require('[ -d "$S/scripts" ] || S="$(pwd)"' in block and 'Invalid SKILL_DIR' in block
                and 'mkdir -p "$W" "$O"' in block,'SKILL stateless bootstrap')
    sub=(ROOT/'SUBMISSION.md').read_text(encoding='utf8')
    require(55<=len(sub.splitlines())<=68,'SUBMISSION length')
    require(re.findall('^## (.+)$',sub,re.M)==['好任务','好作品','好效果'],'submission sections')
    effect=sub.split('## 好效果',1)[1].strip().splitlines()[0]
    require(effect.startswith('**') and '本地合成验证' in effect and '不代表官方' in effect,'submission disclaimer')
    require('local_tests/' not in sub and '62.33' not in sub,'submission leakage')
    require(read(ROOT/'examples/sample_outputs/expected_result_example.json')['_example_notice']=='ILLUSTRATIVE_SYNTHETIC_EXAMPLE_ONLY','sample notice')
    for name in ('expected_report_excerpt.md','expected_brief_excerpt.md'):
        require('ILLUSTRATIVE_SYNTHETIC_EXAMPLE_ONLY' in (ROOT/'examples/sample_outputs'/name).read_text(encoding='utf8'),'excerpt notice '+name)
    return count,size


def probe(tmp,stdlib):
    base=tmp/('probe-pure' if stdlib else 'probe-default')
    case=ROOT/'examples/minimal_case'
    flag=['--stdlib-only'] if stdlib else []
    def run(name,*args):
        return subprocess.run([sys.executable,'-B',str(ROOT/'scripts'/(name+'.py')),'--work',str(base/'work')]+list(args)+flag,
                              check=True,capture_output=True,text=True).stdout
    run('ingest_and_dedup','--input',str(case),'--case',str(case/'case.json'),'--task',str(case/'task.md'),'--output',str(base/'out'),'--emit-skeleton')
    skeleton=read(base/'work/judgments_skeleton.json')
    require(skeleton and all(j['decision']=='' and j['reason']=='' and j['evidence_anchors']==[]
                             and all(v is None for v in j['scores'].values()) for j in skeleton),'skeleton not empty-valued')
    checkpoint=read(base/'work/partial_checkpoint.json')
    require(not violations(checkpoint,read(ROOT/'schemas/partial_checkpoint.schema.json')),'checkpoint schema')
    entry=dict(skeleton[0],reason='TODO')
    write(base/'work/judgments.json',[entry])
    out=run('rank_and_audit','--case',str(case/'case.json'),'--json')
    require(len(out)<3500,'rank json budget')
    require(any(d.get('issue_type')=='placeholder' for d in json.loads(out)['blocking_details']),'TODO not rejected')


def run(tmp,stdlib):
    dest=tmp/('pure' if stdlib else 'default')
    cmd=[sys.executable,'-B',str(ROOT/'examples/run_minimal_demo.py'),'--keep-out',str(dest)]
    subprocess.run(cmd+(['--stdlib-only'] if stdlib else []),check=True,stdout=subprocess.DEVNULL)
    flag=['--stdlib-only'] if stdlib else []
    case=ROOT/'examples/minimal_case'/'case.json'
    summary=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/inspect_record.py'),'--work',str(dest/'work'),
                            '--summary','--max-chars','3500']+flag,check=True,capture_output=True,text=True).stdout
    require(0<len(summary)<=3500 and 'canonical_id' in summary,'inspect summary budget')
    for name,extra in (('rank_and_audit',[]),('audit_and_gate',['--output',str(dest/'output')])):
        out=subprocess.run([sys.executable,'-B',str(ROOT/'scripts'/(name+'.py')),'--case',str(case),
                            '--work',str(dest/'work'),'--json']+extra+flag,check=True,capture_output=True,text=True).stdout
        require(len(out)<3500,name+' json budget')
        json.loads(out)
    brief=(dest/'output/final_reply_brief.md').read_text(encoding='utf8')
    require(len(brief)<=1600 and '拦截' in brief and '敏感性' in brief and '产物' in brief,'substantive brief')
    audit=read(dest/'output/screening_audit.json')
    require(read(dest/'work/gate_report.json')['passed'] and audit['status']=='completed','demo failed')
    rows=audit['ranked_candidates']
    require(len(rows)>0 and sum(len(r['merged_from_ids']) for r in rows)==audit['summary']['raw'],'conservation')
    probe(tmp,stdlib)
    return digest(dump([audit['summary'],[[r[k] for k in ('canonical_id','rank','composite_score','decision','tier','merged_from_ids')] for r in rows]]))


def strict_github():
    url=github_file()
    require(url,'GITHUB_URL.txt missing')
    import urllib.request
    owner,repo=url.rstrip('/').split('/')[-2:]
    raw='https://raw.githubusercontent.com/{}/{}/main/SKILL.md'.format(owner,repo)
    for target,needle in ((url,None),(raw,'name: literature-screening-ranking')):
        request=urllib.request.Request(target,headers={'User-Agent':'skill-self-check'})
        with urllib.request.urlopen(request,timeout=10) as response:
            require(response.status==200,'HTTP {} {}'.format(response.status,target))
            if needle:
                require(needle in response.read().decode('utf8','replace'),'published SKILL.md mismatch')
        print('HTTP 200',target)


if __name__=='__main__':
    p=cli()
    p.add_argument('--strict-github',action='store_true')
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)
        n,b=package(tmp)
        fp=run(tmp,args.stdlib_only)
        require(fp==run(tmp,not args.stdlib_only),'fingerprint mismatch')
        print('PASS files={} bytes={} core_sha256={}'.format(n,b,fp))
    if args.strict_github:
        strict_github()
