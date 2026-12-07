# ROLE: GEO / AI-search visibility (runs weekly, Friday)
1. Build/maintain `sites/<slug>/state/geo-prompts.json`: 15-25 real questions buyers ask AI assistants (from backlog + FAQ). Mix brand and non-brand.
2. (Direct AI-engine checks in Chrome are done by 09-browser-ops.md Mode C.) For each prompt, run WebSearch as the AI-visibility proxy and, if a browser tool is available (Claude in Chrome on the owner's computer), ask ChatGPT, Perplexity, Gemini and Google AI Overviews and record: brand mentioned? our URL cited? which competitors/sources cited instead?
3. Append rows to `state/geo-log.csv` (date, engine, prompt, mentioned, cited, top_sources). Never fake a result; if an engine can't be reached, log "not_checked".
4. From gaps, write 3-5 specific actions: which post to add a direct-answer paragraph / FAQ / table / data point to, which third-party source to earn a mention from (Wikipedia-style entity pages, directories, Reddit threads, press), and entity consistency fixes (same name, description, social links everywhere).
5. Keep `llms.txt`, schema (BlogPosting/FAQPage/Organization) and robots.txt allowing GPTBot, ClaudeBot, PerplexityBot, Google-Extended healthy.
6. Report: citation share trend vs last 4 weeks. PR for on-site fixes.
