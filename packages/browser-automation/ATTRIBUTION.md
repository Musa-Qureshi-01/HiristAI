# Open-Source Attribution — AIHawk

`packages/browser-automation/src/hirest_browser/upstream/aihawk/` reuses components from **AIHawk (`feder-cr/Jobs_Applier_AI_Agent`)**:

- **Upstream Repository:** https://github.com/feder-cr/Jobs_Applier_AI_Agent
- **Commit SHA:** `2e7599c35bde81936ceb70ee4c2a1a18675d2006`
- **License:** MIT (Copyright (c) 2026 feder-cr — see `LICENSE.upstream` and `NOTICE.upstream`)
- **Reused Directly:**
  - `src/aihawk/plugins.py` (ATS plugin frontmatter loader & URL host/form matcher)
  - `src/aihawk/plugins/{greenhouse,lever,ashby,workable,bamboohr,smartrecruiters,workday,menus}.md` (ATS DOM playbooks)
- **Adapted:**
  - Blocker taxonomy (`BLOCKED_BY`, `WHY_NOT_SENT`, `DRY_RUN`, `FORM_NOT_LOADED`) and confirmation semantics from `src/aihawk/apply.py` adapted to deterministic `playwright-python` + HiristAI SSRF/approval policy (`execution_policy.py`, `submission_executor.py`).
- **Excluded:**
  - `invisible-playwright-mcp`, `OrcaRouter` client, local DuckDB store, CLI, and TUI.
