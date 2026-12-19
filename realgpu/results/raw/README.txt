Raw real-GPU results: every request of all 48 runs (results/runs/*.jsonl), calibration, capacity runs, run log.
Unpack: tar xzf slacksched_realgpu_results.tar.gz   (md5 eaefc064481d5b243bf9ea9a12078a70)
Re-score: python3 ../../score.py results/runs/*.jsonl
slacksched_realgpu_extra.tar.gz: the 10 extra runs of Dec 2 (control, batch cap, long runs), per request, plus run log and scores. md5 6eda1df18fdcd06e7523fadb62f551ce
slacksched_realgpu_slack.tar.gz: SlackSched real-GPU runs 1-2 + EDF control (Dec 3). md5 1ff32321abcbfdd44b4b4d956b1eb093
slacksched_realgpu_slack_run3.tar.gz: SlackSched real-GPU run 3 (Dec 3). md5 e4611d138859173f128d4a987942b948
slacksched_realgpu_r9.tar.gz: fifth A100, Dec 16 (realgpu/r9/run_r9.sh): every request of its 12 runs (step-time diagnosis, matched-load control, EDF-Late, long EDF and EDF-Triage), engine step logs (*.steps.jsonl), vLLM and run logs, env.txt, calibration of that machine. 4.2 MB. md5 4690c45300b3ead0eee26297d5a27bb0
slacksched_realgpu_r10.tar.gz: sixth A100, Dec 17 (realgpu/r10/run_r10.sh): every request of its 22 runs (EDF-Triage and EDF-Late x 5 seeds, EDF-Reject+Cap and matched-load EDF-Reject x 5 seeds, the 150% check with engine step logs *.steps.jsonl), vLLM and run logs, env.txt, calibration of that machine. 3.4 MB. md5 354c546409069ba8c5417cc90ea6382e
slacksched_realgpu_r11.tar.gz: seventh A100, Dec 17 (realgpu/r11/run_r11.sh): every request of its 4 long runs (4,000 requests at 120%, EDF-Triage and Class-Priority, seeds 2-3), vLLM and run logs, env.txt. 1.3 MB. md5 6a77b93a6d3631afd55fb0c0930a1aec
