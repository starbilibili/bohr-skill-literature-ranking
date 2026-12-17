"""Budgeted record inspection. Every stdout stays within --max-chars."""
import sys
sys.dont_write_bytecode=True
from lib_common import *


def emit_paged(head,lines,offset,limit,max_chars,flag):
    remaining=lines[offset:]
    selected=remaining[:limit] if limit else remaining
    hint='[truncated; next: {} --offset {} --max-chars {}]'.format(flag,offset+len(selected),max_chars)
    budget=max_chars-len(hint)-1
    out=head[:max(0,budget)]
    printed=0
    for line in selected:
        if len(out)+len(line)>budget:
            break
        out+=line
        printed+=1
    if printed<len(selected) or len(remaining)>len(selected):
        hint='[truncated; next: {} --offset {} --max-chars {}]'.format(flag,offset+printed,max_chars)
        out+='\n'+hint
    sys.stdout.write(out[:max_chars])


def summary(inv,a):
    c=inv['candidates']
    head=('case {} | raw {} -> canonical {}\nquestion: {}\nblocking {} advisory {}\n'.format(
        inv['case_id'],len(inv['raw_records']),len(c),clean(inv['question'])[:160],
        len(inv['blocking_issues']),len(inv['advisory_issues'])))
    for issue in inv['blocking_issues'][:3]:
        head+='BLOCK '+clean(issue)[:120]+'\n'
    head+='canonical_id | input_id | year | version | quality | conflicts | traps | title\n'
    lines=[]
    for item in c:
        f=item['metadata']
        lines.append('{} | {} | {} | {} | {} | {} | {} | {}\n'.format(
            item['canonical_id'],f['id'] or '-',f['year'] or '-',f['version'],item['text_quality'],
            len(item['opinions'])+len(item['metadata_vs_text_conflicts']),
            len(item['keyword_trap_signals']),f['title'][:60]))
    emit_paged(head,lines,a.offset,a.limit or 30,a.max_chars,'--summary')


def packet(a):
    name=a.packet if isinstance(a.packet,str) and a.packet else 'screening_packet.md'
    path=a.work/Path(name).name
    if not path.is_file():
        sys.stdout.write('missing '+path.name+'\n')
        return
    text=path.read_text(encoding='utf8')
    offset=max(0,a.offset)
    flag='--packet' if name=='screening_packet.md' else '--packet '+path.name
    take=a.max_chars
    if offset+take<len(text):
        hint='[truncated; next: {} --offset {} --max-chars {}]'.format(flag,offset+take-100,a.max_chars)
        take=a.max_chars-len(hint)-1
        hint='[truncated; next: {} --offset {} --max-chars {}]'.format(flag,offset+take,a.max_chars)
        sys.stdout.write((text[offset:offset+take]+'\n'+hint)[:a.max_chars])
    else:
        sys.stdout.write(text[offset:offset+take])


def main():
    p=cli('work')
    for k in ('id','raw-id','cluster','search','regex'):
        p.add_argument('--'+k)
    p.add_argument('--conflicts',action='store_true')
    p.add_argument('--summary',action='store_true')
    p.add_argument('--packet',nargs='?',const='screening_packet.md',default=None)
    p.add_argument('--page',type=int)
    p.add_argument('--offset',type=int,default=0)
    p.add_argument('--limit',type=int,default=None)
    p.add_argument('--max-chars',type=int,default=3500)
    a=p.parse_args()
    inv=read(a.work/'corpus_inventory.json')
    if a.summary:
        summary(inv,a)
        return
    if a.packet is not None:
        packet(a)
        return
    records={r['raw_id']:r for r in inv['raw_records']}
    flag=' '.join(v for v in ('--conflicts' if a.conflicts else '',
                              '--id '+a.id if a.id else '',
                              '--raw-id '+a.raw_id if a.raw_id else '',
                              '--cluster '+a.cluster if a.cluster else '',
                              '--search "'+a.search+'"' if a.search else '',
                              '--regex "'+a.regex+'"' if a.regex else '') if v) or '--summary'
    blocks=[]
    for item in inv['candidates']:
        if a.id and a.id not in (item['canonical_id'],item['metadata']['id']):
            continue
        if a.cluster and a.cluster!=item['study_cluster_id']:
            continue
        if a.conflicts and not (item['opinions'] or item['metadata_vs_text_conflicts']):
            continue
        for rid in item['merged_from_ids']:
            if a.raw_id and rid!=a.raw_id:
                continue
            r=records[rid]
            lines=['{} p{}:L{} {}'.format(l.get('source',r['location']),l['page'],l['line'],l['text'])
                   for l in r['lines'] if not l['in_references'] and (not a.page or l['page']==a.page)
                   and (not a.search or normalize_text(a.search) in normalize_text(l['text']))
                   and (not a.regex or re.search(a.regex,l['text'],re.I))]
            if not lines and (a.search or a.regex or a.page):
                continue
            s='{} {} {} {}\n'.format(item['canonical_id'],rid,r['location'],r['metadata']['title'])
            if a.conflicts:
                s+=dump(item['opinions']+item['metadata_vs_text_conflicts'])+'\n'
            s+='\n'.join(lines)+'\n'
            blocks.append(s)
    emit_paged('',blocks,max(0,a.offset),a.limit,a.max_chars,flag)


if __name__=='__main__':
    main()
