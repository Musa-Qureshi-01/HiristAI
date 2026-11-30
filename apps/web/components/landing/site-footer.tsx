import { navigation, socials } from "@/content/landing";
export function SiteFooter() {
  const activeSocials = socials.filter(
    (social): social is { name: string; href: string } => Boolean(social.href),
  );
  return (
    <footer className="border-t border-border py-10">
      <div className="page-width">
        <div className="flex flex-col justify-between gap-8 sm:flex-row">
          <div>
            <a href="#top" className="wordmark">
              Hirist<span className="text-primary">AI</span>
            </a>
            <p className="mt-3 text-sm text-muted-foreground">
              A clearer path through your job search.
            </p>
          </div>
          <nav
            aria-label="Footer navigation"
            className="flex flex-wrap items-start gap-x-7 gap-y-3"
          >
            {navigation.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="text-sm text-muted-foreground hover:text-primary"
              >
                {link.label}
              </a>
            ))}
          </nav>
        </div>
        <div className="mt-10 flex flex-wrap justify-between gap-4 border-t border-border pt-6 text-xs text-muted-foreground">
          <p>© {new Date().getFullYear()} HiristAI</p>
          <p>Built with intention. Starting in India.</p>
          {activeSocials.length > 0 && (
            <nav aria-label="Company social profiles" className="flex gap-5">
              {activeSocials.map((s) => (
                <a
                  key={s.name}
                  href={s.href}
                  rel="noopener noreferrer"
                  target="_blank"
                >
                  {s.name}
                  <span className="sr-only"> (opens in a new tab)</span>
                </a>
              ))}
            </nav>
          )}
        </div>
      </div>
    </footer>
  );
}
