# Re-record from the main branch: vhs demo/demo.tape
# Needs COHERE_API_KEY in .env, the gh CLI signed in, and the cheaper-prompts pull request.
Output demo/demo.mp4
Set Shell "bash"
Set FontSize 17
Set Width 1600
Set Height 900
Set Padding 24
Set TypingSpeed 30ms
Set Theme "Catppuccin Mocha"

Hide
Type "source .venv/bin/activate; export PS1='$ ' GH_PAGER=cat GIT_PAGER=cat GH_FORCE_TTY=110; rm -rf .chroma traces; RUN=$(gh run list --branch cheaper-prompts --limit 1 --json databaseId -q '.[0].databaseId'); clear"
Enter
Sleep 4s
Show

Type "# Company Docs RAG: cited answers, permissions inside the search, evals in CI"
Enter
Sleep 2s
Type "ls data/docs/*"
Enter
Sleep 5s
Type "python rag_pipeline.py    # PDF, DOCX, MD, TXT -> chunks -> ChromaDB + BM25"
Enter
Wait+Screen@60s /roles = executive/
Sleep 6s

Type "clear"
Enter
Type "# 1. Same question, two roles. First an intern:"
Enter
Sleep 1s
Type "python qa_engine.py 'What was Q3 revenue?' --role intern"
Enter
Wait+Screen@60s /trace_id/
Sleep 7s
Type "# Now a finance manager:"
Enter
Sleep 1s
Type "python qa_engine.py 'What was Q3 revenue?' --role finance_manager"
Enter
Wait+Screen@60s /finance_q3_report:1[\s\S]*trace_id/
Sleep 9s

Type "clear"
Enter
Type "# The intern's trace: the restricted report was never retrieved, so the model never saw it"
Enter
Sleep 1s
Type "jq '{user_role, access_filter, retrieved: [.retrieved[].chunk_id], raw_replies}' traces/$(ls -tr traces | head -1)"
Enter
Sleep 10s

Type "clear"
Enter
Type "# 2. A cited answer that needs two documents, with its trace"
Enter
Sleep 1s
Type "python qa_engine.py 'How much do we spend with Nimbus Cloud, and how much notice do we need to leave?' --role finance_manager --trace"
Enter
Wait+Screen@60s /model replies/
Sleep 14s
Type "clear"
Enter
Type "# The full trace also keeps the exact prompt"
Enter
Sleep 1s
Type "jq -r '.trace_id, .prompt[1].content' traces/$(ls -t traces | head -1)"
Enter
Sleep 12s

Type "clear"
Enter
Type "# 3. A change that breaks quality: a pull request sends 1 chunk instead of 5 to save money"
Enter
Sleep 2s
Type "git diff main cheaper-prompts -- rag_pipeline.py"
Enter
Sleep 7s
Type "gh pr checks cheaper-prompts"
Enter
Sleep 7s
Type "clear"
Enter
Type "# CI ran the eval suite and failed the build. This is the log from GitHub:"
Enter
Sleep 1s
Type "gh run view $RUN --log-failed | cut -f3 | cut -c30-150 | grep -E '^[|]|FAILED|questions,'"
Enter
Wait+Screen@60s /FAILED:/
Sleep 16s

Type "clear"
Enter
Type "# 4. The metrics on main. Model replies are replayed, so this is free and repeatable"
Enter
Sleep 1s
Type "python evals/run_evals.py"
Enter
Wait+Screen@120s /All thresholds met/
Sleep 14s
Type "# 0 leaks, every answer cited. Code, notebook and results are in the repository."
Enter
Sleep 5s
