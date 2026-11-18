import { BriefcaseIcon, SearchIcon, FilterIcon } from 'lucide-react'

export default function JobsPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Job Discovery</h1>
          <p className="text-muted-foreground mt-1">
            AI-discovered jobs matched to your profile
          </p>
        </div>
        <button className="inline-flex items-center gap-2 rounded-md border border-border bg-card px-4 py-2 text-sm font-medium hover:bg-muted transition-colors">
          <FilterIcon className="h-4 w-4" />
          Filters
        </button>
      </div>

      {/* Search bar placeholder */}
      <div className="relative">
        <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <input
          type="text"
          placeholder="Search discovered jobs..."
          className="w-full rounded-lg border border-input bg-background pl-9 pr-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      {/* Coming soon card */}
      <div className="rounded-xl border border-dashed border-border bg-muted/40 p-16 text-center">
        <div className="flex justify-center mb-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary/10">
            <BriefcaseIcon className="h-8 w-8 text-primary" />
          </div>
        </div>
        <h2 className="text-xl font-semibold mb-2">Jobs Feed Coming Soon</h2>
        <p className="text-muted-foreground max-w-sm mx-auto text-sm leading-relaxed">
          Your AI agents are being configured. Once set up, discovered jobs will
          appear here with match scores, salary estimates, and one-click applications.
        </p>
        <button className="mt-6 inline-flex items-center gap-2 rounded-md bg-primary px-5 py-2.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors">
          Configure Job Preferences
        </button>
      </div>
    </div>
  )
}
