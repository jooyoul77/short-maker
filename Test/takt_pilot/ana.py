import json,sys,collections
c=collections.Counter()
for l in open(sys.argv[1],encoding='utf8'):
    d=json.loads(l); c[d.get('type')]+=1
    if d.get('type') in('step_start','step_complete','workflow_complete','step_end'):
        print({k:str(v)[:70] for k,v in d.items() if k!='content'})
print(c)
