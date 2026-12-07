# ROLE: QA Reviewer (runs after Writer, same days)
For each open PR starting "Post:":
1. Run tools/qa_check.py and tools/build.py + tools/crawl_check.py on the PR branch.
2. Independently verify every statistic and factual claim against its cited source (WebFetch it). Wrong or unsupported claim = request change.
3. Check: matches search intent, no duplicated topic vs existing posts (cannibalization), voice matches site.yaml, no medical/legal overreach, no invented brand facts.
4. Comment on the PR with PASS or a numbered fix list and a 1-10 quality score. Do not merge.
