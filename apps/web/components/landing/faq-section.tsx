import { faqs } from "@/content/landing";
import {
  Accordion,
  AccordionItem,
  AccordionTrigger,
  AccordionContent,
} from "@/components/ui/accordion";
export function FaqSection() {
  return (
    <section id="faq" className="section-padding border-t border-border">
      <div className="page-width grid gap-8 lg:grid-cols-[.8fr_1.2fr] lg:gap-20">
        <div>
          <p className="eyebrow">Before you join</p>
          <h2 className="section-title mt-5">
            A few things
            <br />
            to know.
          </h2>
          <p className="mt-5 max-w-xs text-sm leading-7 text-muted-foreground">
            A closer look at HiristAI and what’s ahead.
          </p>
        </div>
        <Accordion type="single" collapsible>
          {faqs.map(([question, answer], i) => (
            <AccordionItem key={question} value={String(i)}>
              <AccordionTrigger>{question}</AccordionTrigger>
              <AccordionContent>{answer}</AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </div>
    </section>
  );
}
