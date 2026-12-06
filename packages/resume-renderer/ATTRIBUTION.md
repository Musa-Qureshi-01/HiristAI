# Open-Source Attribution

`packages/resume-renderer/vendor/` reuses components from **Reactive Resume**:

- **Upstream Repository:** https://github.com/reactive-resume/reactive-resume
- **Commit SHA:** `649d04bc5e832822f12f6603e1c0ca8187254ea3`
- **License:** MIT (Copyright (c) 2026 Amruth Pillai — see `LICENSE.upstream`)
- **Reused Subsystems:**
  - `packages/schema` (Zod resume, cover-letter, and template schemas)
  - `packages/utils` (string, color, slug, and URL-security helpers)
  - `packages/fonts` (font registry and subsetting metadata)
  - `packages/resume` (patching, word-diff, ATS checks, section sorting)
  - `packages/docx` (pure-TypeScript DOCX builder using `docx`)
  - `packages/pdf` (pure-TypeScript PDF renderer using `@formepdf/core` + `@formepdf/react`)
- **Modifications:** Stripped workspace-specific test/vite-plus scripts and normalized `package.json` references for npm workspaces; added `@hiristai/resume-renderer` wrapper (`src/index.ts`, `src/cli.ts`).
