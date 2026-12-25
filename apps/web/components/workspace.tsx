import Link from "next/link";
import { routes, type Destination } from "@/config/workspaces";
export function WorkspaceHeader({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1>{title}</h1>
        {description && (
          <p className="mt-2 text-sm text-muted-foreground">{description}</p>
        )}
      </div>
      {children}
    </div>
  );
}
export function WorkspaceLinks({
  links,
  current,
}: {
  links: [Destination, string][];
  current?: Destination;
}) {
  return (
    <nav
      aria-label="Related workspaces"
      className="mb-5 flex flex-wrap gap-1 border-b border-border pb-3"
    >
      {links.map(([id, label]) => (
        <Link
          key={id}
          prefetch={false}
          href={routes[id]}
          aria-current={id === current ? "page" : undefined}
          className="ws-nav"
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
export function Feedback({
  children,
  retry,
}: {
  children: React.ReactNode;
  retry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="mb-4 rounded-xl border border-border bg-surface-subtle p-4 text-sm"
    >
      {children}
      {retry && (
        <button className="ml-3 font-semibold underline" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function SettingsLinks({
  current,
}: {
  current: "integrations" | "preferences" | "profile";
}) {
  return (
    <WorkspaceLinks
      current={current}
      links={[
        ["profile", "Profile"],
        ["integrations", "Integrations"],
        ["preferences", "Notification settings"],
      ]}
    />
  );
}

export function ResultPages({
  page,
  total,
  pageSize,
  href,
}: {
  page: number;
  total: number;
  pageSize: number;
  href: (n: number) => string;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (page === 1 && pages === 1) return null;
  return (
    <nav
      aria-label="Results pages"
      className="flex items-center justify-between gap-2 text-sm"
    >
      {page > 1 && (
        <Link prefetch={false} className="underline" href={href(page - 1)}>
          ← Previous
        </Link>
      )}
      <span>
        Page {page} of {pages}
      </span>
      {page < pages && (
        <Link prefetch={false} className="underline" href={href(page + 1)}>
          Next →
        </Link>
      )}
    </nav>
  );
}
