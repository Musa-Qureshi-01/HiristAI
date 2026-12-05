export const heroContent = {
  eyebrow: "Career intelligence · Controlled MVP",
  headlineStart: "Clarity",
  headlineEnd: "in every application.",
  subtitle:
    "Discover verified openings across India and global remote teams, inspect explainable role intelligence, and prepare every application under your explicit control.",
  primaryCta: { label: "Get started free", href: "/auth/signup" },
  secondaryCta: { label: "Browse verified jobs", href: "/jobs" },
};

export const switchbladeTabs = [
  {
    id: "discovery",
    label: "Job Discovery",
    badge: "Live",
    query: "Senior Python Engineer · India or Remote",
    items: [
      {
        role: "Senior Backend Engineer",
        company: "Direct ATS · Greenhouse",
        meta: "Bengaluru · Hybrid · Verified",
        skills: ["Python", "FastAPI", "PostgreSQL"],
        risk: null,
      },
      {
        role: "Staff Platform Engineer",
        company: "Direct ATS · Lever",
        meta: "Europe · Remote · Verified",
        skills: ["TypeScript", "PostgreSQL", "Docker"],
        risk: null,
      },
    ],
  },
  {
    id: "intelligence",
    label: "Job Intelligence",
    badge: "Live",
    query: "Explainable signals · Never fabricated",
    items: [
      {
        role: "Principal Systems Engineer",
        company: "Multi-source deduplicated (2 sources)",
        meta: "Posted 52 days ago · Stale-age signal",
        skills: ["Go", "Kubernetes", "AWS"],
        risk: "35% stale signal: posted > 45 days ago",
      },
    ],
  },
  {
    id: "profile",
    label: "Candidate Profile",
    badge: "Live",
    query: "Your confirmed facts & résumé intake",
    items: [
      {
        role: "Master Profile & Preferences",
        company: "Clerk-authenticated · Private S3",
        meta: "Target roles, work mode, PDF/DOCX verified",
        skills: ["3–5 yrs", "Hybrid / Remote", "Bengaluru"],
        risk: null,
      },
    ],
  },
] as const;

export const workflowSteps = [
  {
    step: "01",
    status: "Live",
    title: "Build your candidate baseline",
    body: "Sign in, set target roles, work arrangements, and upload a validated PDF or DOCX résumé to private storage.",
  },
  {
    step: "02",
    status: "Live",
    title: "Discover verified openings",
    body: "Search deduplicated listings pulled from direct ATS feeds and permitted boards with source provenance.",
  },
  {
    step: "03",
    status: "Live",
    title: "Inspect role intelligence",
    body: "Review extracted skills, experience cues, and explainable stale-listing risk signals before spending time applying.",
  },
  {
    step: "04",
    status: "Planned",
    title: "Approve & track submissions",
    body: "Tailor materials from your confirmed career facts, approve the exact payload, and track outcomes in one place.",
  },
] as const;

export const capabilities = [
  {
    id: "discover",
    eyebrow: "Available now",
    title: "Centralized discovery, without duplicate noise.",
    body: "HiristAI collects postings from direct Greenhouse, Lever, and Ashby boards alongside permitted discovery feeds, canonicalizes URLs, and merges cross-source duplicates into one clean record.",
    bullets: [
      "Covers India, North America, Europe, Nordics, Middle East, and APAC.",
      "Strips tracking parameters and unsafe HTML before anything reaches your screen.",
      "Preserves direct links back to the employer's original posting.",
    ],
    previewTitle: "Cross-source deduplication",
    previewMeta: "2 sources merged · 1 canonical record",
    previewTags: ["Greenhouse", "Lever", "SSRF-checked"],
  },
  {
    id: "verify",
    eyebrow: "Available now",
    title: "Explainable risk signals, never guesswork.",
    body: "Missing salary or qualification details stay marked as unknown—never invented. Listings carry transparent verification timestamps and advisory indicators for aged or repeatedly reposted roles.",
    bullets: [
      "Flags postings aged > 45 days or repeatedly reposted across boards.",
      "Never closes a job on a temporary network hiccup—requires explicit 404/410 evidence.",
      "Separates deterministic skill extraction from optional AI enrichment.",
    ],
    previewTitle: "Verification & risk ledger",
    previewMeta: "HTTP 200 verified · 0 fabricated fields",
    previewTags: ["Explainable signals", "Provenance preserved"],
  },
  {
    id: "prepare",
    eyebrow: "Planned beta",
    title: "Evidence-grounded preparation under your control.",
    body: "Upcoming workflow stages pair Docling résumé parsing with our LiteLLM gateway so tailored drafts only cite facts you have reviewed and explicitly approved.",
    bullets: [
      "Explicit pre-submission approval bound to exact documents and answers.",
      "Isolated browser execution for supported ATS forms—no CAPTCHA bypass.",
      "Full application status timeline and follow-up reminders.",
    ],
    previewTitle: "Approval-gated workflow",
    previewMeta: "AWAITING_APPROVAL → APPROVED",
    previewTags: ["Human-in-the-loop", "Zero fabrication"],
  },
] as const;

export const trustPillars = [
  {
    title: "Explicit candidate control",
    body: "No silent auto-apply. Every application step is designed around candidate review and explicit approval.",
  },
  {
    title: "Private document storage",
    body: "Uploaded PDF and DOCX résumés are validated server-side and stored in private encrypted object storage.",
  },
  {
    title: "Direct ATS provenance",
    body: "Listings retain their original source URLs, timestamps, and verification history so you can always inspect the source.",
  },
] as const;

export const faqs = [
  {
    q: "What works in HiristAI today?",
    a: "Candidate sign-in (Clerk), profile preferences, validated PDF/DOCX résumé uploads, and the searchable Job Discovery catalog with deduplication and explainable verification signals are live.",
  },
  {
    q: "What is still in active development?",
    a: "Automated AI résumé tailoring exports, approval-gated ATS form submission, and full application tracking timelines are part of the staged beta roadmap.",
  },
  {
    q: "Does HiristAI invent skills, salaries, or qualifications?",
    a: "No. Missing salary or experience fields remain unknown, and AI enrichment is strictly constrained to facts present in the source posting or your confirmed profile.",
  },
  {
    q: "Which regions does job discovery support?",
    a: "The catalog normalizes openings across India, North America, Europe, the Nordics, the Middle East, and Asia-Pacific, depending on configured permitted sources.",
  },
] as const;
