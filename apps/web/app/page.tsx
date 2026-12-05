import { ArrowUpRight, Compass } from "lucide-react";
import { heroContent } from "@/content/landing";
import { Button } from "@/components/ui/button";
import { Container, Eyebrow } from "@/components/ui/section";
import { SiteHeader } from "@/components/landing/site-header";
import { HeroSwitchblade } from "@/components/landing/hero-switchblade";
import {
  CapabilitiesSection,
  FaqAndCtaSection,
  TrustSection,
  WorkflowSection,
} from "@/components/landing/editorial-sections";
import { SiteFooter } from "@/components/landing/site-footer";

export default function Home() {
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <SiteHeader />
      <main id="main">
        <section className="pt-12 pb-16 md:pt-20 md:pb-24">
          <Container>
            <div className="mx-auto max-w-3xl text-center">
              <Eyebrow>{heroContent.eyebrow}</Eyebrow>
              <h1 className="heading-display mt-6">
                <span className="italic">{heroContent.headlineStart}</span>{" "}
                {heroContent.headlineEnd}
              </h1>
              <p className="mx-auto mt-5 max-w-2xl text-lg leading-relaxed text-muted-foreground">
                {heroContent.subtitle}
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <Button variant="primary" size="lg" asChild>
                  <a href={heroContent.primaryCta.href}>
                    {heroContent.primaryCta.label}
                    <ArrowUpRight aria-hidden="true" />
                  </a>
                </Button>
                <Button variant="accent" size="lg" asChild>
                  <a href={heroContent.secondaryCta.href}>
                    <Compass aria-hidden="true" />
                    {heroContent.secondaryCta.label}
                  </a>
                </Button>
              </div>
            </div>

            <div className="mt-12 md:mt-16">
              <HeroSwitchblade />
            </div>
          </Container>
        </section>

        <WorkflowSection />
        <CapabilitiesSection />
        <TrustSection />
        <FaqAndCtaSection />
      </main>
      <SiteFooter />
    </>
  );
}
