"""Run from the repo root with Python and Node. No live database required."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace as Obj
sys.path.insert(0, str(Path.cwd()))
import scoring

profiles = [
    (20000,4,'SAT',1600,True,'Russia'),(20000,4,'SAT',1600,False,'Russia'),
    (20000,4,'SAT',1600,True,''),(10000,3,'SAT',1000,True,'India'),
    (80000,3.8,'SAT',1450,False,'USA'),(20000,4,'SAT',1600,True,'China'),
    (0,3.5,None,0,True,'France'),(14999,3.5,'EGE',280,True,'Russia'),
    (15000,3.6,'ACT',32,None,'USA'),(29999,3.7,'IB',38,True,'India'),
    (30000,3.9,'IELTS',7,False,'USA'),(200000,4,None,0,False,'China')
]
data=json.loads(Path('data/universities.json').read_text(encoding='utf8'))
browser=json.loads(subprocess.check_output(['node','tests/scoring_browser.cjs'],input=json.dumps(profiles).encode()))
assert len(browser)==len(data)*len(profiles)
errors=[]
for idx,row in enumerate(data):
    u=Obj(**row,aid_type=row['aid'])
    for i,(budget,gpa,key,score,needs,country) in enumerate(profiles):
        tests=Obj(**({key:Obj(taken=True,score=score)} if key else {}))
        p=Obj(budget=budget,gpa=gpa,tests=tests,needs_aid=needs,home_country=country or u.country,
              major='Computer Science',majors=[],native_lang='en',research=3,
              climate=[],setting=[],size=[],degree_level='bachelor')
        c=scoring.cost_info(u,p)
        m=scoring.match_score(u,p)
        v=scoring.admission_reality(u,p)
        assert 15<=m<=99 and c['total']==u.cost
        assert c['gap']==max(0,u.cost-budget) and c['aid_max'] is None
        if not needs: assert c['verdict']!='aid'
        if u.id==28: assert v=='Reach'
        if u.id in (20,28) and i==0: assert c['route']=='review'
        if u.id==193: assert m<=25
        server=[u.id,m,c['total'],c['gap'],c['aid_max'],c['verdict'],v,c['aid']]
        client=browser[idx*len(profiles)+i]
        if client!=server: errors.append((i,server,client))
print(len(browser),'comparisons;',len(errors),'differences',errors[:3])
assert not errors

# Budget changes must not demote a school when other inputs stay fixed.
for row in data:
    u=Obj(**row,aid_type=row['aid'])
    p=Obj(gpa=3.7,tests=Obj(),needs_aid=True,home_country='Russia',
          major='Computer Science',majors=[],native_lang='en',research=3,
          climate=[],setting=[],size=[],degree_level='bachelor')
    last=-1
    for budget in sorted(set([0,1,14999,15000,29999,30000,max(0,u.cost-1),u.cost,u.cost+1,200000])):
        p.budget=budget
        score=scoring.match_score(u,p)
        assert score>=last,(u.name,budget,last,score)
        last=score
        m=scoring.match_parts(u,p)
        assert sum(scoring.match_weights_for(m).values())==100
        assert (m['cost_info']['verdict']=='yes')==(budget>=u.cost)
print('Budget monotonicity and weights OK for',len(data),'schools')
