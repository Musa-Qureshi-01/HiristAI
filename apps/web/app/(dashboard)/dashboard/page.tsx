import { currentUser } from '@clerk/nextjs/server'
import {
  BriefcaseIcon,
  SendIcon,
  CalendarIcon,
  TrendingUpIcon,
  SparklesIcon,
  ArrowUpIcon,
} from 'lucide-react'

const stats = [
  {
    label: 'Jobs Discovered',
    value: '1,284',
    change: '+127 this week',
    trend: 'up',
    icon: BriefcaseIcon,
    color: 'text-blue-600',
    bg: 'bg-blue-50',
  },
  {
    label: 'Applications Sent',
    value: '48',
    change: '+12 this week',
    trend: 'up',
    icon: SendIcon,
    color: 'text-purple-600',
    bg: 'bg-purple-50',
  },
  {
    label: 'Interviews Scheduled',
    value: '7',
    change: '+3 this week',
    trend: 'up',
    icon: CalendarIcon,
    color: 'text-green-600',
    bg: 'bg-green-50',
  },
  {
    label: 'Success Rate',
    value: '14.6%',
    change: '+2.1% vs last month',
    trend: 'up',
    icon: TrendingUpIcon,
    color: 'text-orange-600',
    bg: 'bg-orange-50',
  },
]

export default async function DashboardPage() {
  const user = await currentUser()
  const firstName = user?.firstName ?? 'there'

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          Welcome back, {firstName} 👋
        </h1>
        <p className="text-muted-foreground mt-1">
          Here&apos;s what your autonomous job hunt is up to today.
        </p>
      </div>

      {/* Automation status banner */}
      <div className="flex items-center gap-3 rounded-lg border border-green-200 bg-green-50 px-5 py-3">
        <div className="flex h-2.5 w-2.5 rounded-full bg-green-500 animate-pulse" />
        <SparklesIcon className="h-4 w-4 text-green-600" />
        <p className="text-sm font-medium text-green-800">
          Automation is active — your agents are scanning for new opportunities right now.
        </p>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">
        {stats.map(({ label, value, change, icon: Icon, color, bg }) => (
          <div
            key={label}
            className="rounded-xl border border-border bg-card p-6 hover:shadow-md transition-shadow"
          >
            <div className="flex items-center justify-between mb-4">
              <span className="text-sm font-medium text-muted-foreground">{label}</span>
              <div className={`flex h-9 w-9 items-center justify-center rounded-lg ${bg}`}>
                <Icon className={`h-5 w-5 ${color}`} />
              </div>
            </div>
            <div className="space-y-1">
              <p className="text-3xl font-bold tracking-tight">{value}</p>
              <p className="flex items-center gap-1 text-xs text-muted-foreground">
                <ArrowUpIcon className="h-3 w-3 text-green-500" />
                {change}
              </p>
            </div>
          </div>
        ))}
      </div>

      {/* Recent activity placeholder */}
      <div className="grid md:grid-cols-2 gap-6">
        {/* Recent applications */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-lg font-semibold mb-4">Recent Applications</h2>
          <div className="space-y-3">
            {[
              { role: 'Senior Frontend Engineer', company: 'Stripe', status: 'Submitted', statusColor: 'text-blue-600 bg-blue-50' },
              { role: 'Staff Software Engineer', company: 'Linear', status: 'Under Review', statusColor: 'text-yellow-700 bg-yellow-50' },
              { role: 'Product Engineer', company: 'Vercel', status: 'Interview', statusColor: 'text-green-700 bg-green-50' },
              { role: 'Senior SWE – Platform', company: 'Figma', status: 'Submitted', statusColor: 'text-blue-600 bg-blue-50' },
            ].map(({ role, company, status, statusColor }) => (
              <div key={`${company}-${role}`} className="flex items-center justify-between py-2 border-b border-border last:border-0">
                <div>
                  <p className="text-sm font-medium">{role}</p>
                  <p className="text-xs text-muted-foreground">{company}</p>
                </div>
                <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${statusColor}`}>
                  {status}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Top matches */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-lg font-semibold mb-4">Top Job Matches Today</h2>
          <div className="space-y-3">
            {[
              { role: 'Engineering Lead', company: 'Notion', match: '97%' },
              { role: 'Frontend Architect', company: 'Loom', match: '94%' },
              { role: 'Senior React Engineer', company: 'Retool', match: '91%' },
              { role: 'Full-Stack Engineer', company: 'Railway', match: '89%' },
            ].map(({ role, company, match }) => (
              <div key={`${company}-${role}`} className="flex items-center justify-between py-2 border-b border-border last:border-0">
                <div>
                  <p className="text-sm font-medium">{role}</p>
                  <p className="text-xs text-muted-foreground">{company}</p>
                </div>
                <div className="flex items-center gap-1.5">
                  <div className="h-1.5 w-16 rounded-full bg-muted overflow-hidden">
                    <div
                      className="h-full bg-primary rounded-full"
                      style={{ width: match }}
                    />
                  </div>
                  <span className="text-xs font-semibold text-primary">{match}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
