import { ArrowUpRight, Check } from "lucide-react";
import { capabilities, faqs, trustPillars, workflowSteps } from "@/content/landing";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Container, Eyebrow, Section } from "@/components/ui/section";

export function WorkflowSection() {
  return (
    <Section id="how-it-works" className="border-y border-border bg-surface-subtle">
      <Container>
        <div className="flex flex-col justify-between gap-6 md:flex-row md:items-end">
          <div className="max-w-xl">
            <Eyebrow>How HiristAI works</Eyebrow>
            <h2 className="heading-section mt-5">
              From profile setup to <span className="italic">confident</span> submission.
            </h2>
          </div>
          <p className="max-w-sm text-base text-muted-foreground">
            One connected workflow built to reduce repetitive form filling without surrendering control.
          </p>
        </div>

        <ol className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {workflowSteps.map((step) => (
            <li key={step.step}>
              <Card className="h-full p-6 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-muted-foreground">{step.step}</span>
                    <Badge variant={step.status === "Live" ? "success" : "outline"}>
                      {step.status}
                    </Badge>
                  </div>
                  <h3 className="mt-5 text-lg font-semibold tracking-tight">{step.title}</h3>
                  <p className="mt-2.5 text-sm leading-relaxed text-muted-foreground">{step.body}</p>
                </div>
              </Card>
            </li>
          ))}
        </ol>
      </Container>
    </Section>
  );
}

export function CapabilitiesSection() {
  return (
    <Section id="capabilities">
      <Container className="space-y-20">
        {capabilities.map((cap, idx) => (
          <div
            key={cap.id}
            className="grid items-center gap-10 lg:grid-cols-12"
          >
            <div className={idx % 2 === 1 ? "lg:col-span-6 lg:order-2" : "lg:col-span-6"}>
              <Eyebrow>{cap.eyebrow}</Eyebrow>
              <h2 className="heading-section mt-5">{cap.title}</h2>
              <p className="mt-4 text-lg leading-relaxed text-muted-foreground">{cap.body}</p>
              <ul className="mt-6 space-y-3">
                {cap.bullets.map((bullet) => (
                  <li key={bullet} className="flex items-start gap-3 text-sm text-foreground">
                    <span className="mt-0.5 inline-flex size-5 shrink-0 items-center justify-center rounded-full bg-accent text-accent-foreground">
                      <Check className="size-3.5" aria-hidden="true" />
                    </span>
                    <span>{bullet}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className={idx % 2 === 1 ? "lg:col-span-6 lg:order-1" : "lg:col-span-6"}>
              <div className="rounded-[var(--radius-xl)] border border-border bg-surface-subtle p-6 sm:p-8 shadow-[var(--shadow-xs)]">
                <Card className="p-6">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">{cap.previewTitle}</span>
                    <Badge variant={cap.eyebrow === "Available now" ? "success" : "accent"}>
                      {cap.eyebrow}
                    </Badge>
                  </div>
                  <p className="mt-2 text-xs text-muted-foreground">{cap.previewMeta}</p>
                  <div className="mt-5 flex flex-wrap gap-2">
                    {cap.previewTags.map((tag) => (
                      <Badge key={tag} variant="outline">
                        {tag}
                      </Badge>
                    ))}
                  </div>
                </Card>
              </div>
            </div>
          </div>
        ))}
      </Container>
    </Section>
  );
}

export function TrustSection() {
  return (
    <Section id="trust" className="border-y border-border bg-surface-subtle">
      <Container>
        <div className="max-w-2xl">
          <Eyebrow>Engineering & trust</Eyebrow>
          <h2 className="heading-section mt-5">
            Transparent provenance, built for candidate safety.
          </h2>
        </div>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {trustPillars.map((pillar) => (
            <Card key={pillar.title} className="p-6">
              <h3 className="text-base font-semibold">{pillar.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{pillar.body}</p>
            </Card>
          ))}
        </div>
      </Container>
    </Section>
  );
}

export function FaqAndCtaSection() {
  return (
    <Section id="faq">
      <Container className="space-y-20">
        <div className="grid gap-10 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <Eyebrow>Questions</Eyebrow>
            <h2 className="heading-section mt-5">Clear answers before you start.</h2>
          </div>
          <div className="lg:col-span-7">
            <Accordion type="single" collapsible className="divide-y divide-border border-y border-border">
              {faqs.map((item) => (
                <AccordionItem key={item.q} value={item.q} className="border-none py-1">
                  <AccordionTrigger className="text-left text-base font-medium hover:no-underline">
                    {item.q}
                  </AccordionTrigger>
                  <AccordionContent className="text-sm leading-relaxed text-muted-foreground">
                    {item.a}
                  </AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </div>
        </div>

        <div className="rounded-[var(--hero-media-radius)] bg-accent px-6 py-12 text-center sm:px-12 md:py-16">
          <h2 className="heading-section text-accent-foreground">
            Ready for a calmer job search?
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-base text-accent-foreground/80">
            Create your candidate profile or browse verified openings across global ATS feeds today.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Button variant="primary" size="lg" asChild>
              <a href="/auth/signup">
                Get started free
                <ArrowUpRight aria-hidden="true" />
              </a>
            </Button>
            <Button variant="outline" size="lg" asChild>
              <a href="/jobs">Browse verified jobs</a>
            </Button>
          </div>
        </div>
      </Container>
    </Section>
  );
}
