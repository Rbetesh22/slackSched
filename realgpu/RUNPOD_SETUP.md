# Running the real-GPU check on Runpod (no terminal needed)

The machine runs everything by itself and pushes results to GitHub, so Claude can watch from the chat.
Two secrets are needed; they go into Runpod only, never into the chat or the repo.

## Once: make the two tokens

1. **GitHub token** (for pushing results): GitHub, Settings, Developer settings, Fine-grained tokens, Generate.
   Repository access: only `Rbetesh22/slackSched`. Permissions: Contents, Read and write. Expiry: 7 days is plenty.
   (Ralph owns the repo; if the token is made from Dinesh's account, Dinesh needs write access to it.)
2. **Hugging Face token** (to download Llama-3-8B): accept the license at
   https://huggingface.co/meta-llama/Meta-Llama-3-8B, then Settings, Access Tokens, New token (Read).
   Approval of the license can take a little while; the dry run does not need it.
3. In Runpod: Settings, Secrets: add `GITHUB_TOKEN` and `HF_TOKEN`.

## Step 1: dry run (cheap GPU, about 15-20 min, well under $1)

Deploy a pod:
- GPU: **L4** (or any 24 GB card), On-Demand.
- Template / image: **Runpod PyTorch** (any recent `runpod/pytorch` image).
- Container disk: 50 GB. No volume needed.
- Environment variables:
  - `GITHUB_TOKEN` = `{{ RUNPOD_SECRET_GITHUB_TOKEN }}`
  - `DRYRUN` = `1`
- Container start command:
  ```
  bash -c 'git clone https://x-access-token:${GITHUB_TOKEN}@github.com/Rbetesh22/slackSched.git /workspace/slackSched && bash /workspace/slackSched/realgpu/pod_start.sh'
  ```

It installs vLLM, serves a tiny public model, does 4 short runs, pushes to the branch `realgpu-dryrun`, then stops
the pod. Tell Claude when it's deployed; Claude reads the branch and confirms everything worked (or pushes a fix).

## Step 2: real runs (A100 80GB, about 6-7 hours, about $8-12)

Same as step 1, except:
- GPU: **A100 80GB** (SXM or PCIe), On-Demand.
- Environment variables: `GITHUB_TOKEN` = `{{ RUNPOD_SECRET_GITHUB_TOKEN }}`, `HF_TOKEN` = `{{ RUNPOD_SECRET_HF_TOKEN }}`
  (no `DRYRUN`). Add `EXTRA` = `1` to include the real-arrival-time runs (about 1.5 hours more).

Results go to the branch `realgpu-results` every 10 minutes. `results/STATUS` says what it's doing; a `DONE` or
`FAILED` file appears at the end, and the pod stops itself. If the pod stops for any other reason, start it again:
finished runs are kept and skipped.

**Check the Runpod console at the end that the pod is stopped**, and delete it when you no longer need it
(a stopped pod can still charge a little for disk).
