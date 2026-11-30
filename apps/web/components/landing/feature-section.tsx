import { ArrowUpRight, Check } from "lucide-react";
import { features } from "@/content/landing";
import {
  DiscoverPreview,
  PreparePreview,
  TrackPreview,
} from "./product-previews";
const previews = [DiscoverPreview, PreparePreview, TrackPreview];
export function FeatureSection({ index }: { index: 0 | 1 | 2 }) {
  const feature = features[index],
    Preview = previews[index]!;
  return (
    <section
      id={feature.id}
      className={index === 1 ? "story-section bg-muted/50" : "story-section"}
    >
      <div className="page-width grid items-center gap-12 lg:grid-cols-2 lg:gap-24">
        <div className={index === 1 ? "lg:order-2" : ""}>
          <p className="eyebrow">
            <span className="mr-3 font-mono text-muted-foreground">
              0{index + 1}
            </span>
            {feature.label}
          </p>
          <h2 className="section-title mt-5 max-w-md">{feature.title}</h2>
          <p className="mt-5 max-w-lg text-base leading-7 text-muted-foreground">
            {feature.description}
          </p>
          <ul className="mt-8 space-y-5">
            {feature.points.map(([title, text]) => (
              <li key={title} className="flex gap-3">
                <span className="mt-1 flex size-5 shrink-0 items-center justify-center rounded-full bg-accent text-primary">
                  <Check className="size-3" aria-hidden="true" />
                </span>
                <div>
                  <h3 className="text-sm font-semibold">{title}</h3>
                  <p className="mt-1 text-sm leading-6 text-muted-foreground">
                    {text}
                  </p>
                </div>
              </li>
            ))}
          </ul>
          <a
            href="#early-access"
            className="mt-8 inline-flex min-h-11 items-center gap-2 text-sm font-medium text-primary"
          >
            Join early access
            <ArrowUpRight className="size-4" aria-hidden="true" />
          </a>
        </div>
        <div
          className={index === 1 ? "preview-wrap lg:order-1" : "preview-wrap"}
        >
          <div className="preview-backdrop" aria-hidden="true" />
          <Preview />
        </div>
      </div>
    </section>
  );
}
