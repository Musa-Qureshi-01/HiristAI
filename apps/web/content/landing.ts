export const navigation = [
  { label: "How it works", href: "#how-it-works" },
  { label: "Product", href: "#product" },
  { label: "About", href: "#about" },
];

export const hero = {
  label: "In development · Early access",
  title: ["Find the right roles.", "Apply with confidence."],
  description:
    "We’re building one workspace to discover relevant jobs, prepare tailored applications, and keep your job search organized.",
  primary: "Join early access",
  secondary: "See how it works",
  note: "Early-access registration is coming soon.",
};

export const workflow = [
  {
    title: "Tell us what you’re looking for",
    text: "Add your resume, confirm your details, and choose your preferred roles and locations.",
  },
  {
    title: "Explore relevant opportunities",
    text: "See openings with match reasons, skill gaps, and links to the original listings.",
  },
  {
    title: "Review your application",
    text: "Check tailored materials and prepare supported application forms. You make the final submission.",
  },
  {
    title: "Keep track of what happens next",
    text: "Organize applications, record outcomes, and plan your follow-ups.",
  },
];

export const features = [
  {
    id: "product",
    label: "Discover",
    title: "Understand why a role fits.",
    description:
      "We’re building recommendations around your experience and preferences, with clear match reasons and links back to the original opening.",
    points: [
      ["See the source", "Open the original listing and check its details."],
      [
        "Understand the match",
        "Review relevant skills alongside potential gaps.",
      ],
      ["Keep useful opportunities", "Save roles you want to return to."],
    ],
  },
  {
    id: "prepare",
    label: "Prepare",
    title: "Put your experience into context.",
    description:
      "Our planned application tools will help you tailor your resume and cover note to a role, using the career facts you’ve reviewed and confirmed.",
    points: [
      [
        "Review proposed changes",
        "See what has changed before approving a draft.",
      ],
      [
        "Keep your experience accurate",
        "Supply missing information and correct extracted details.",
      ],
      [
        "Stay in control",
        "Approve your materials and review supported forms before submitting.",
      ],
    ],
  },
  {
    id: "track",
    label: "Track",
    title: "Know where every application stands.",
    description:
      "We’re building a tracker that connects each application with its role, reviewed documents, and next steps.",
    points: [
      [
        "See your progress",
        "Distinguish preparation from a completed submission.",
      ],
      [
        "Remember what you sent",
        "Return to the materials associated with an application.",
      ],
      [
        "Plan your next step",
        "Add notes, update outcomes, and set follow-ups.",
      ],
    ],
  },
] as const;

export const exampleRole = {
  title: "Frontend Developer",
  company: "Example company",
  location: "Bengaluru",
  mode: "Hybrid",
  reasons: ["Relevant React experience", "Matches your preferred location"],
  gap: "TypeScript experience requested",
};

export const about = {
  label: "Why we’re building HiristAI",
  title: "More attention for your next opportunity.",
  paragraphs: [
    "A job search brings together scattered listings, repeated forms, different resume versions, and follow-ups that are easy to lose track of.",
    "We’re building HiristAI to make that process easier to understand and manage, starting with job seekers in India.",
    "We’re at an early stage. Early-access feedback will help us understand where the product is useful and what needs improvement.",
  ],
};

export const faqs = [
  [
    "What is HiristAI?",
    "HiristAI is an early-stage product being built to help job seekers discover relevant openings, prepare application materials, and organize their applications.",
  ],
  [
    "Can I use it today?",
    "We’re currently developing the product. Early-access registration is coming soon.",
  ],
  [
    "Who is it being built for?",
    "Our initial focus is job seekers in India who want a more organized, informed application process.",
  ],
  [
    "Will HiristAI submit applications for me?",
    "In the planned beta, you review your materials and make the final submission. Application assistance will support explicitly tested forms.",
  ],
  [
    "Will early access be free?",
    "We’ll share access terms and any pricing before you decide to use the beta.",
  ],
  ["When will access open?", "We haven’t announced a launch date yet."],
] as const;

export const earlyAccess = {
  title: "Help shape a better job search.",
  description:
    "We’re preparing early access to HiristAI. Registration isn’t open in this preview yet.",
  notice: "Design preview — email addresses are not collected or saved.",
  invalid: "Enter a valid email address.",
  result: "Preview complete. No email was registered.",
};

// Activate only verified company destinations; do not infer handles.
export const socials: { name: string; href: string | null }[] = [
  { name: "LinkedIn", href: null },
  { name: "X", href: null },
  { name: "Instagram", href: null },
  { name: "GitHub", href: null },
];
