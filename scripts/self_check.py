"""Package checks and isolated reproducibility probe, Python 3.9+."""
import sys
sys.dont_write_bytecode=True
import py_compile
from lib_common import *


def require(condition,message):
    if not condition:
        raise ValueError(message)


def package(tmp):
    count=size=0
    for p in sorted(ROOT.rglob('*')):
        require(not p.is_symlink() and p.name not in ('__pycache__','.DS_Store','GITHUB_URL.txt') and p.suffix not in ('.pyc','.pyo'),str(p))
        if p.is_dir():
            continue
        require(p.is_file() and p.suffix in ('','.md','.json','.bib','.py','.txt'),str(p))
        buf=p.read_bytes()
        text=buf.decode('utf8')
        count+=1
        size+=len(buf)
        require(len(buf)<=500000 and not re.search('[\x00-\x08\x0b-\x1f]',text.replace('\r','')),str(p))
        require(not re.search(r'-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|(?:sk-|ghp_)[A-Za-z0-9_-]{24,}|(?:password|api[_-]?key|access_token)\s*[:=]\s*["\x27]\S{8,}',text,re.I),str(p))
        if p.suffix=='.py':
            py_compile.compile(str(p),cfile=str(tmp/(str(count)+'.pyc')),doraise=True)
        if p.suffix=='.json':
            read(p)
    require(count<=50 and size<=2000000,'package limits')
    doc=(ROOT/'SKILL.md').read_text(encoding='utf8')
    require(165<=len(doc.splitlines())<=200,'SKILL length')
    meta=yaml_data(doc.split('---',2)[1])
    require(doc.startswith('---\n') and meta.get('name')=='literature-screening-ranking' and meta.get('description'),'frontmatter')
    require(re.findall('^## (.+)$',(ROOT/'SUBMISSION.md').read_text(encoding='utf8'),re.M)==['好任务','好作品','好效果'],'submission sections')
    require(read(ROOT/'examples/sample_outputs/expected_result_example.json')['_example_notice']=='ILLUSTRATIVE_SYNTHETIC_EXAMPLE_ONLY','sample notice')
    return count,size


def run(tmp,stdlib):
    dest=tmp/('pure' if stdlib else 'default')
    cmd=[sys.executable,'-B',str(ROOT/'examples/run_minimal_demo.py'),'--dest',str(dest)]
    subprocess.run(cmd+(['--stdlib-only'] if stdlib else []),check=True,stdout=subprocess.DEVNULL)
    audit=read(dest/'output/screening_audit.json')
    require(read(dest/'work/gate_report.json')['passed'] and audit['status']=='completed','demo failed')
    rows=audit['ranked_candidates']
    require(len(rows)>0 and sum(len(r['merged_from_ids']) for r in rows)==audit['summary']['raw'],'conservation')
    return digest(dump([audit['summary'],[[r[k] for k in ('canonical_id','rank','composite_score','decision','tier','merged_from_ids')] for r in rows]]))


if __name__=='__main__':
    args=cli().parse_args()
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)
        n,b=package(tmp)
        fp=run(tmp,args.stdlib_only)
        require(fp==run(tmp,not args.stdlib_only),'fingerprint mismatch')
        print('PASS files={} bytes={} fingerprint={}'.format(n,b,fp))
