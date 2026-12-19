import json,sys,statistics as st
F=sys.argv[1] if len(sys.argv)>1 else 'results/final'
rows=[json.loads(l) for l in open(F+'/x_late.jsonl')]
D={}
for r in rows: D[(r['strategy'],r['load'],r['seed'])]=r
keys=['chat_ontime_mid','batch_ontime_mid','chat_rejected_mid','batch_rejected_mid','chat_ontime_first3rd','chat_ontime_last3rd','batch_ontime_first3rd','batch_ontime_last3rd','chat_ontime_first1k','chat_ontime_last1k','chat_within2x_mid','chat_ontime_tpot_mid','p99_chat_ttft_served','restarts']
for a,b in [('edf_triage','edf_late'),('edf_reject','edf_late_reject')]:
  for L in [0.6,0.7,0.8,0.9,0.95,1.0,1.2,1.5]:
    for k in ['chat_ontime_mid','batch_ontime_mid']:
      d=[100*(D[(a,L,s)][k]-D[(b,L,s)][k]) for s in (1,2,3)]
      m=st.mean(d); sd=st.stdev(d)
      print(f"{a}-{b} L{L} {k}: mean {m:.1f} seeds {'/'.join(f'{x:.1f}' for x in d)} CI {m-4.303*sd/3**.5:.1f},{m+4.303*sd/3**.5:.1f}")
print()
for s_ in ['edf_triage','edf_late','edf_reject','edf_late_reject']:
  for L in [1.0,1.2,1.5]:
    v={k:st.mean(D[(s_,L,s)].get(k,float('nan')) for s in (1,2,3)) for k in keys}
    print(s_,L,' '.join(f"{k.replace('chat_','c_').replace('batch_','b_')}={100*v[k] if k not in ('p99_chat_ttft_served','restarts') else v[k]:.1f}" for k in keys))
