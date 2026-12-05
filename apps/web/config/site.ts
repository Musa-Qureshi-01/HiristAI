export type NavItem = {
  label: string;
  href: string;
};

export type ProductMenuItem = {
  title: string;
  description: string;
  href: string;
  status: "Live" | "Planned";
};

export const siteConfig = {
  name: "HiristAI",
  tagline: "Career intelligence & controlled job applications",
  announcement: {
    text: "Early access is open for candidate profiles and verified job discovery.",
    ctaLabel: "Explore jobs",
    href: "/jobs",
  },
  navLinks: [
    { label: "How it works", href: "#how-it-works" },
    { label: "Capabilities", href: "#capabilities" },
    { label: "FAQ", href: "#faq" },
  ] satisfies NavItem[],
  productMenu: [
    {
      title: "Job Discovery",
      description: "Search verified openings from direct ATS feeds and permitted boards.",
      href: "/jobs",
      status: "Live",
    },
    {
      title: "Job Intelligence",
      description: "Structured skills, remote eligibility, and explainable stale-listing signals.",
      href: "#capabilities",
      status: "Live",
    },
    {
      title: "Candidate Profile",
      description: "Maintain preferences, target roles, and S3-backed resume intake.",
      href: "/profile-setup",
      status: "Live",
    },
    {
      title: "Tailoring & Approvals",
      description: "Evidence-grounded resume tailoring and explicit pre-submit approval.",
      href: "#how-it-works",
      status: "Planned",
    },
  ] satisfies ProductMenuItem[],
  footerColumns: [
    {
      heading: "Product",
      links: [
        { label: "Job discovery", href: "/jobs" },
        { label: "Candidate dashboard", href: "/dashboard" },
        { label: "Profile setup", href: "/profile-setup" },
        { label: "Capabilities", href: "#capabilities" },
      ],
    },
    {
      heading: "Workflow",
      links: [
        { label: "How it works", href: "#how-it-works" },
        { label: "Verification signals", href: "#capabilities" },
        { label: "Trust & privacy", href: "#trust" },
        { label: "FAQ", href: "#faq" },
      ],
    },
    {
      heading: "Account",
      links: [
        { label: "Sign in", href: "/auth/login" },
        { label: "Create account", href: "/auth/signup" },
      ],
    },
  ],
};
