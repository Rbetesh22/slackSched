import sys,json,statistics as st
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else '.')
import numpy as np, slacksim as ss
for seed in (1,2,3):
  p=dict(n=8000,qps=6.178*1.2,seed=seed,arrivals='poisson',batch_long_q=0.9)
  t,P,D,c,z=ss.gen_workload(p,np.random.default_rng(seed))
  p2=dict(p); p2.pop('batch_long_q')
  t2,P2,D2,c2,z2=ss.gen_workload(p2,np.random.default_rng(seed))
  b=~c
  print(seed,'batch out mean/median long',D[b].mean(),np.median(D[b]),'normal',D2[b].mean(),np.median(D2[b]), 'min long', D[b].min())
rows=[json.loads(l) for l in open((sys.argv[2] if len(sys.argv)>2 else 'results/final')+'/x_longbatch.jsonl')]
X={}
for r in rows:
  k=json.loads(r['key']); X[(r['strategy'],k['batch_ddl'],r['load'],r['seed'])]=r
for ddl in (60.0,120.0):
  for L in (1.0,1.2):
    for a,b in [('edf_triage','tiers'),('edf_triage','llf'),('tiers','llf'),('edf_reject','edf_triage')]:
      for m in ('chat_ontime_mid','batch_ontime_mid'):
        d=[100*(X[(a,ddl,L,s)][m]-X[(b,ddl,L,s)][m]) for s in (1,2,3)]
        mu=st.mean(d); sd=st.stdev(d)
        print(ddl,L,a,'-',b,m,f"{mu:.1f}",'/'.join(f'{x:.1f}' for x in d),f"CI {mu-4.303*sd/3**.5:.1f},{mu+4.303*sd/3**.5:.1f}")
for s_ in ('edf_triage','tiers','llf','edf_reject'):
  for ddl in (60.0,120.0):
    print(s_,ddl,'restarts',st.mean(X[(s_,ddl,1.2,s)]['restarts'] for s in (1,2,3)),'chat_ontime_tpot',st.mean(X[(s_,ddl,1.2,s)]['chat_ontime_tpot_mid'] for s in (1,2,3)),'p99', st.mean(X[(s_,ddl,1.2,s)]['p99_chat_ttft_served'] for s in (1,2,3)), 'f1k/l1k',st.mean(X[(s_,ddl,1.2,s)]['chat_ontime_first1k'] for s in (1,2,3)),st.mean(X[(s_,ddl,1.2,s)]['chat_ontime_last1k'] for s in (1,2,3)))
