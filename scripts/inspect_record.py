import sys
sys.dont_write_bytecode=True
from lib_common import *


def main():
    p=cli('work')
    for k in ('id','raw-id','cluster','search','regex'):
        p.add_argument('--'+k)
    p.add_argument('--conflicts',action='store_true')
    p.add_argument('--page',type=int)
    p.add_argument('--max-chars',type=int,default=6000)
    a=p.parse_args()
    inv=read(a.work/'corpus_inventory.json')
    records={r['raw_id']:r for r in inv['raw_records']}
    left=a.max_chars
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
            s+='\n'.join(lines)
            print(s[:left])
            left-=len(s)+1
            if left<=0:
                break
        if left<=0:
            break


if __name__=='__main__':
    main()
