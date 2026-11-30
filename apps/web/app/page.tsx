import {
  ArrowDown,
  ArrowUpRight,
  Check,
  Compass,
  FileCheck2,
  ListChecks,
  UserRound,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteHeader } from "@/components/landing/site-header";
import { HeroPreview } from "@/components/landing/product-previews";
import { FeatureSection } from "@/components/landing/feature-section";
import { FaqSection } from "@/components/landing/faq-section";
import { EarlyAccessSection } from "@/components/landing/early-access-section";
import { SiteFooter } from "@/components/landing/site-footer";
import { about, hero, workflow } from "@/content/landing";
const stepIcons = [UserRound, Compass, FileCheck2, ListChecks];
export default function Home() {
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <SiteHeader />
      <main id="main">
        <section id="top" className="hero-section">
          <div className="page-width">
            <div className="mx-auto max-w-2xl text-center">
              <p className="hero-label">
                <span className="status-dot" />
                {hero.label}
              </p>
              <h1 className="hero-title mt-5">
                {hero.title[0]}
                <br />
                <span className="text-primary">{hero.title[1]}</span>
              </h1>
              <p className="mx-auto mt-5 max-w-xl text-base leading-7 text-muted-foreground">
                {hero.description}
              </p>
              <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
                <Button asChild>
                  <a href="#early-access">
                    {hero.primary}
                    <ArrowUpRight aria-hidden="true" />
                  </a>
                </Button>
                <Button variant="outline" asChild>
                  <a href="#how-it-works">
                    {hero.secondary}
                    <ArrowDown aria-hidden="true" />
                  </a>
                </Button>
              </div>
              <p className="mt-3 text-xs text-muted-foreground">{hero.note}</p>
            </div>
            <div className="mt-9">
              <HeroPreview />
            </div>
            <div className="hero-principles">
              <span>
                <Check />
                Relevant opportunities
              </span>
              <span>
                <Check />
                Your experience, accurately represented
              </span>
              <span>
                <Check />
                You make the final submission
              </span>
            </div>
          </div>
        </section>
        <section
          id="how-it-works"
          className="story-section border-y border-border bg-muted/40"
        >
          <div className="page-width">
            <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
              <div>
                <p className="eyebrow">The planned beta workflow</p>
                <h2 className="section-title mt-5 max-w-lg">
                  One profile.
                  <br />A clearer application process.
                </h2>
              </div>
              <p className="max-w-sm text-sm leading-7 text-muted-foreground">
                Bring your experience, preferences, and application progress
                into one connected workflow.
              </p>
            </div>
            <ol className="workflow-grid">
              {workflow.map((step, i) => {
                const Icon = stepIcons[i]!;
                return (
                  <li key={step.title} className="workflow-step">
                    <div className="mb-7 flex items-center justify-between">
                      <span className="step-icon">
                        <Icon
                          className="size-5"
                          strokeWidth={1.5}
                          aria-hidden="true"
                        />
                      </span>
                      <span className="font-mono text-xs text-muted-foreground">
                        0{i + 1}
                      </span>
                    </div>
                    <h3 className="max-w-48 text-base font-semibold leading-6">
                      {step.title}
                    </h3>
                    <p className="mt-3 text-sm leading-7 text-muted-foreground">
                      {step.text}
                    </p>
                  </li>
                );
              })}
            </ol>
          </div>
        </section>
        <FeatureSection index={0} />
        <FeatureSection index={1} />
        <FeatureSection index={2} />
        <section id="about" className="about-section">
          <div className="page-width grid gap-10 lg:grid-cols-2 lg:gap-24">
            <div>
              <p className="eyebrow">{about.label}</p>
              <h2 className="section-title mt-5 max-w-md">{about.title}</h2>
            </div>
            <div className="space-y-5">
              {about.paragraphs.map((p, i) => (
                <p
                  key={p}
                  className={
                    i === 0
                      ? "text-lg leading-8"
                      : "text-sm leading-7 text-muted-foreground"
                  }
                >
                  {p}
                </p>
              ))}
            </div>
          </div>
        </section>
        <FaqSection />
        <EarlyAccessSection />
      </main>
      <SiteFooter />
    </>
  );
}
