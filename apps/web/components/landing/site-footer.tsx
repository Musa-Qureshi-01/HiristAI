import { siteConfig } from "@/config/site";

export function SiteFooter() {
  return (
    <footer className="bg-surface-dark text-surface-dark-foreground">
      <div className="page-container py-16 md:py-24">
        <div className="grid gap-12 md:grid-cols-12">
          <div className="md:col-span-5">
            <a href="/" className="wordmark text-surface-dark-foreground">
              Hirist<span className="italic">AI</span>
            </a>
            <p className="mt-4 max-w-sm text-sm leading-relaxed text-surface-dark-foreground/75">
              {siteConfig.tagline}. Built with explicit candidate approval and transparent source provenance.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-8 sm:grid-cols-3 md:col-span-7">
            {siteConfig.footerColumns.map((col) => (
              <div key={col.heading}>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-surface-dark-foreground/60">
                  {col.heading}
                </h3>
                <ul className="mt-4 space-y-2.5 text-sm">
                  {col.links.map((link) => (
                    <li key={link.label}>
                      <a
                        href={link.href}
                        className="text-surface-dark-foreground/85 transition-colors hover:text-accent"
                      >
                        {link.label}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-14 flex flex-col items-start justify-between gap-4 border-t border-surface-dark-foreground/15 pt-8 text-xs text-surface-dark-foreground/60 sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} HiristAI. All rights reserved.</p>
          <p>Controlled MVP · Candidate-first career intelligence</p>
        </div>
      </div>
    </footer>
  );
}
