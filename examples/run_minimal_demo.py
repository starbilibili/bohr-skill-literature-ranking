"""Replay handcrafted semantic inputs for the synthetic fixture only."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import subprocess
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from lib_common import *

CASE=ROOT/'examples/minimal_case'
NOTES={
'P01':('core_evidence',[1,1,1,1,1,1],'街道实测，树下和日照对照，测量高度可核实。'),
'P02':('excluded_noise',[.2,0,0,0,1,1],'温室模拟叶温，对象和设计均不符。'),
'P03':('background_context',[.9,1,.2,.3,1,1],'原文为综述，按背景保留。'),
'P04':('core_evidence',[1,1,1,.9,1,1],'正午街道配对实测，有树与无树对照。'),
'P05':('method_reference',[.5,.2,.8,.5,1,1],'校准方法有用，缺少室外对照。'),
'P06':('needs_human_review',[.3,.2,0,0,.5,.5],'缺摘要和年份，无法确认设计。'),
'P07':('excluded_noise',[.4,.3,0,.6,1,1],'只有夜间数据。'),
'P08':('excluded_noise',[.8,1,.8,.9,0,1],'出版年早于时间窗。'),
'P09':('core_evidence',[.95,1,1,.9,1,1],'白昼行道树下与无遮挡地点对照实测。')}


def judgments(inv):
    out=[]
    for r in inv['candidates']:
        key=r['metadata']['id'].rstrip('b')
        tier,s,why=NOTES[key]
        cid=r['canonical_id']
        dec='exclude' if tier=='excluded_noise' else 'maybe' if key=='P06' else 'include'
        quotes=[r['metadata']['abstract']] if r['metadata']['abstract'] else []
        res={}
        if key=='P03':
            quotes=['Published: 2022','Study type: review']
            res['metadata_vs_text_conflict']='原文标明 2022 年综述，保留导出的 2017 年实验记录供追踪。'
        if key=='P02':
            res['annotator_disagreement']='A 据标题保留，B 据模拟排除。摘要支持 B。'
        if key=='P01':
            quotes+=['Thermometers were mounted at pedestrian height.']
        out.append(dict(canonical_id=cid,decision=dec,tier=tier,confidence='low' if not quotes else 'high',
                        scores=dict(zip(inv['profile']['weights'],s)),reason=why,
                        traps=['title_only'] if key=='P02' else [],evidence_strength_rank=4 if quotes else 0,
                        criteria=['对象','测量设计','证据类型','年份'],hard_criteria_passed_count=sum(v==1 for v in s[:5]),
                        conflict_resolution=res,evidence_anchors=[dict(source_id=cid,quote=q) for q in quotes]))
    return out


def demo(base,stdlib=False):
    work=base/'work'
    output=base/'output'
    def run(name,*args):
        cmd=[sys.executable,'-B',str(ROOT/'scripts'/(name+'.py')),'--work',str(work),'--case',str(CASE/'case.json')]
        if name!='rank_and_audit':
            cmd+=['--output',str(output)]
        if stdlib:
            cmd+=['--stdlib-only']
        subprocess.run(cmd+list(args),check=True)
    run('ingest_and_dedup','--input',str(CASE))
    write(work/'judgments.json',judgments(read(work/'corpus_inventory.json')))
    run('rank_and_audit')
    run('compile_outputs')
    run('audit_and_gate')
    return read(output/'screening_audit.json')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--stdlib-only',action='store_true')
    p.add_argument('--dest',type=Path)
    a=p.parse_args()
    base=a.dest or Path(tempfile.mkdtemp(prefix='screen-demo-'))
    if ROOT in base.resolve().parents or ROOT==base.resolve():
        p.error('Choose a fresh directory outside the Skill.')
    demo(base,a.stdlib_only)
    print(base)
