Raw real-GPU results: every request of all 48 runs (results/runs/*.jsonl), calibration, capacity runs, run log.
Unpack: tar xzf slacksched_realgpu_results.tar.gz   (md5 eaefc064481d5b243bf9ea9a12078a70)
Re-score: python3 ../../score.py results/runs/*.jsonl
slacksched_realgpu_extra.tar.gz: the 10 extra runs of Dec 2 (control, batch cap, long runs), per request, plus run log and scores. md5 6eda1df18fdcd06e7523fadb62f551ce
