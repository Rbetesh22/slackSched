Raw real-GPU results: every request of all 48 runs (results/runs/*.jsonl), calibration, capacity runs, run log.
Unpack: tar xzf slacksched_realgpu_results.tar.gz   (md5 eaefc064481d5b243bf9ea9a12078a70)
Re-score: python3 ../../score.py results/runs/*.jsonl
slacksched_realgpu_extra.tar.gz: the 10 extra runs of Dec 2 (control, batch cap, long runs), per request, plus run log and scores. md5 6eda1df18fdcd06e7523fadb62f551ce
slacksched_realgpu_slack.tar.gz: SlackSched real-GPU runs 1-2 + EDF control (Dec 3). md5 1ff32321abcbfdd44b4b4d956b1eb093
slacksched_realgpu_slack_run3.tar.gz: SlackSched real-GPU run 3 (Dec 3). md5 e4611d138859173f128d4a987942b948
