import Link from 'next/link'
import {
  BotIcon,
  BriefcaseIcon,
  SparklesIcon,
  ArrowRightIcon,
  CheckCircleIcon,
} from 'lucide-react'

export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      {/* Nav */}
      <header className="border-b border-border/40 bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
        <div className="container flex h-16 items-center justify-between">
          <div className="flex items-center gap-2">
            <BotIcon className="h-7 w-7 text-primary" />
            <span className="text-xl font-bold tracking-tight">HiristAI</span>
          </div>
          <nav className="hidden md:flex items-center gap-6 text-sm font-medium">
            <Link href="#features" className="text-muted-foreground hover:text-foreground transition-colors">
              Features
            </Link>
            <Link href="#how-it-works" className="text-muted-foreground hover:text-foreground transition-colors">
              How it works
            </Link>
            <Link href="#pricing" className="text-muted-foreground hover:text-foreground transition-colors">
              Pricing
            </Link>
          </nav>
          <div className="flex items-center gap-3">
            <Link
              href="/sign-in"
              className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
            >
              Sign in
            </Link>
            <Link
              href="/sign-up"
              className="inline-flex items-center gap-1.5 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors"
            >
              Get Started Free
              <ArrowRightIcon className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="container py-24 md:py-32 text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-border bg-muted px-4 py-1.5 text-sm text-muted-foreground mb-6">
            <SparklesIcon className="h-4 w-4 text-primary" />
            Powered by advanced AI models
          </div>
          <h1 className="text-4xl md:text-6xl font-bold tracking-tight text-foreground mb-6 text-balance">
            Find Your Next Job,{' '}
            <span className="gradient-brand-text">Automatically</span>
          </h1>
          <p className="max-w-2xl mx-auto text-lg md:text-xl text-muted-foreground mb-10 text-balance">
            HiristAI discovers relevant job openings, crafts personalized applications, and
            tracks every opportunity — so you can focus on what matters: preparing for
            interviews and landing your dream role.
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              href="/sign-up"
              className="inline-flex items-center gap-2 rounded-lg bg-primary px-8 py-3.5 text-base font-semibold text-primary-foreground hover:bg-primary/90 transition-colors shadow-lg shadow-primary/25"
            >
              Get Started Free
              <ArrowRightIcon className="h-5 w-5" />
            </Link>
            <Link
              href="#how-it-works"
              className="inline-flex items-center gap-2 rounded-lg border border-border bg-background px-8 py-3.5 text-base font-semibold text-foreground hover:bg-muted transition-colors"
            >
              View Demo
            </Link>
          </div>
          <p className="mt-4 text-sm text-muted-foreground">
            No credit card required · Free during beta
          </p>
        </section>

        {/* Social Proof Strip */}
        <section className="border-y border-border bg-muted/40 py-6">
          <div className="container text-center text-sm text-muted-foreground">
            Trusted by{' '}
            <strong className="text-foreground">2,400+</strong> job seekers who landed roles at top companies
          </div>
        </section>

        {/* Features */}
        <section id="features" className="container py-24">
          <div className="text-center mb-16">
            <h2 className="text-3xl md:text-4xl font-bold tracking-tight mb-4">
              Everything you need to get hired
            </h2>
            <p className="max-w-xl mx-auto text-muted-foreground">
              Our autonomous agents work around the clock to maximize your chances of landing the perfect job.
            </p>
          </div>

          <div className="grid md:grid-cols-3 gap-8">
            {/* Feature 1 */}
            <div className="rounded-xl border border-border bg-card p-8 hover:shadow-md transition-shadow">
              <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-primary/10 mb-6">
                <SparklesIcon className="h-6 w-6 text-primary" />
              </div>
              <h3 className="text-xl font-semibold mb-3">AI Job Discovery</h3>
              <p className="text-muted-foreground leading-relaxed">
                Our AI scans thousands of job boards, company career pages, and LinkedIn daily to surface
                roles that match your skills, experience, and career goals — before anyone else sees them.
              </p>
              <ul className="mt-4 space-y-2">
                {['50+ job boards monitored', 'Smart relevance scoring', 'Real-time alerts'].map((item) => (
                  <li key={item} className="flex items-center gap-2 text-sm text-muted-foreground">
                    <CheckCircleIcon className="h-4 w-4 text-success shrink-0" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>

            {/* Feature 2 */}
            <div className="rounded-xl border border-border bg-card p-8 hover:shadow-md transition-shadow relative overflow-hidden">
              <div className="absolute top-4 right-4 rounded-full bg-primary px-2.5 py-0.5 text-xs font-semibold text-primary-foreground">
                Most popular
              </div>
              <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-primary/10 mb-6">
                <BotIcon className="h-6 w-6 text-primary" />
              </div>
              <h3 className="text-xl font-semibold mb-3">Auto Applications</h3>
              <p className="text-muted-foreground leading-relaxed">
                HiristAI fills out and submits job applications autonomously. It tailors your resume and
                cover letter for each role using the job description and your profile.
              </p>
              <ul className="mt-4 space-y-2">
                {['Tailored cover letters', 'Resume customization', 'ATS-optimized submissions'].map((item) => (
                  <li key={item} className="flex items-center gap-2 text-sm text-muted-foreground">
                    <CheckCircleIcon className="h-4 w-4 text-success shrink-0" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>

            {/* Feature 3 */}
            <div className="rounded-xl border border-border bg-card p-8 hover:shadow-md transition-shadow">
              <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-primary/10 mb-6">
                <BriefcaseIcon className="h-6 w-6 text-primary" />
              </div>
              <h3 className="text-xl font-semibold mb-3">Smart Matching</h3>
              <p className="text-muted-foreground leading-relaxed">
                Our matching algorithm considers your skills, salary expectations, location preferences,
                company culture, and growth trajectory to only pursue the most relevant opportunities.
              </p>
              <ul className="mt-4 space-y-2">
                {['Skills gap analysis', 'Salary benchmarking', 'Culture fit scoring'].map((item) => (
                  <li key={item} className="flex items-center gap-2 text-sm text-muted-foreground">
                    <CheckCircleIcon className="h-4 w-4 text-success shrink-0" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="bg-muted/40 border-y border-border py-24">
          <div className="container">
            <div className="text-center mb-16">
              <h2 className="text-3xl md:text-4xl font-bold tracking-tight mb-4">
                How HiristAI works
              </h2>
              <p className="max-w-xl mx-auto text-muted-foreground">
                Set it up once, let it work forever.
              </p>
            </div>
            <div className="grid md:grid-cols-4 gap-8 text-center">
              {[
                { step: '01', title: 'Build your profile', desc: 'Upload your resume and set your job preferences, salary expectations, and target companies.' },
                { step: '02', title: 'AI discovers jobs', desc: 'Our agents scan thousands of sources 24/7 and score each opportunity against your profile.' },
                { step: '03', title: 'Auto-apply', desc: 'HiristAI submits tailored applications on your behalf, complete with personalized cover letters.' },
                { step: '04', title: 'Track & interview', desc: 'Monitor all your applications in a unified dashboard and prepare for interviews with AI coaching.' },
              ].map(({ step, title, desc }) => (
                <div key={step} className="flex flex-col items-center">
                  <div className="flex h-14 w-14 items-center justify-center rounded-full bg-primary text-primary-foreground text-lg font-bold mb-4">
                    {step}
                  </div>
                  <h3 className="text-lg font-semibold mb-2">{title}</h3>
                  <p className="text-sm text-muted-foreground leading-relaxed">{desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* CTA */}
        <section className="container py-24 text-center">
          <h2 className="text-3xl md:text-4xl font-bold tracking-tight mb-4">
            Ready to automate your job search?
          </h2>
          <p className="text-muted-foreground mb-8 max-w-lg mx-auto">
            Join thousands of candidates who are landing interviews faster with HiristAI.
          </p>
          <Link
            href="/sign-up"
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-8 py-3.5 text-base font-semibold text-primary-foreground hover:bg-primary/90 transition-colors shadow-lg shadow-primary/25"
          >
            Start for Free
            <ArrowRightIcon className="h-5 w-5" />
          </Link>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-border bg-muted/40 py-8">
        <div className="container flex flex-col md:flex-row items-center justify-between gap-4 text-sm text-muted-foreground">
          <div className="flex items-center gap-2">
            <BotIcon className="h-5 w-5 text-primary" />
            <span className="font-semibold text-foreground">HiristAI</span>
            <span>– Autonomous Job Hunting Platform</span>
          </div>
          <div className="flex items-center gap-6">
            <Link href="/privacy" className="hover:text-foreground transition-colors">Privacy</Link>
            <Link href="/terms" className="hover:text-foreground transition-colors">Terms</Link>
            <Link href="/contact" className="hover:text-foreground transition-colors">Contact</Link>
          </div>
          <span>© {new Date().getFullYear()} HiristAI. All rights reserved.</span>
        </div>
      </footer>
    </div>
  )
}
