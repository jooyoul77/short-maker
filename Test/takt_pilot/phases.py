import json,sys,glob,datetime as dt
def t(s): return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
for f in sys.argv[1:]:
    ev=[json.loads(l) for l in open(f,encoding='utf8')]
    print('##',f.split('runs')[-1][:40],len(ev),'events')
    st={}
    for e in ev:
        ts=e.get('timestamp') or e.get('startTime') or e.get('endTime')
        k=e['type']
        if k=='workflow_start': t0=t(ts)
        if k=='phase_start': st[e['phaseExecutionId']]=(t(ts),e['step'],e['phaseName'])
        if k=='phase_complete':
            a,s,n=st[e['phaseExecutionId']]; print(f"  {s:10}{n:8}{(t(ts)-a).total_seconds():6.1f}s")
        if k=='workflow_complete' or k=='workflow_abort': print('  total',(t(ts)-t0).total_seconds())
    print('  types',sorted({e['type'] for e in ev}))
