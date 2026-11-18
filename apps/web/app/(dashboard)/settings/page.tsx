import { SettingsIcon } from 'lucide-react'

const settingSections = [
  {
    title: 'Job Preferences',
    desc: 'Configure target roles, locations, salary range, and company size preferences.',
  },
  {
    title: 'Automation Controls',
    desc: 'Enable or pause auto-applications, set daily application limits, and configure approval flows.',
  },
  {
    title: 'Notification Settings',
    desc: 'Choose how and when you receive alerts for new matches, interview requests, and status updates.',
  },
  {
    title: 'Privacy & Data',
    desc: 'Control what data HiristAI stores, and manage deletion or export requests.',
  },
  {
    title: 'Integrations',
    desc: 'Connect LinkedIn, Gmail, and calendar apps for a fully automated job hunting experience.',
  },
  {
    title: 'Billing & Plan',
    desc: 'View your current plan, usage, invoices, and upgrade options.',
  },
]

export default function SettingsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="text-muted-foreground mt-1">
          Manage your account, automation rules, and preferences
        </p>
      </div>

      <div className="grid gap-4">
        {settingSections.map(({ title, desc }) => (
          <div
            key={title}
            className="flex items-center justify-between rounded-xl border border-border bg-card p-5 hover:bg-muted/40 transition-colors cursor-pointer group"
          >
            <div className="flex items-center gap-4">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10">
                <SettingsIcon className="h-5 w-5 text-primary" />
              </div>
              <div>
                <p className="font-medium">{title}</p>
                <p className="text-sm text-muted-foreground">{desc}</p>
              </div>
            </div>
            <span className="text-xs text-muted-foreground group-hover:text-foreground transition-colors font-medium">
              Coming soon →
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
