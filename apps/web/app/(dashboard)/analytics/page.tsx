import { BarChart3Icon } from 'lucide-react'

export default function AnalyticsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Analytics</h1>
        <p className="text-muted-foreground mt-1">
          Insights into your job search performance and trends
        </p>
      </div>

      {/* Placeholder KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {[
          { label: 'Response Rate', value: '18.3%', desc: 'Applications that got a reply' },
          { label: 'Avg. Time to Reply', value: '4.2 days', desc: 'From submission to first response' },
          { label: 'Interview Conversion', value: '14.6%', desc: 'Applications leading to interviews' },
        ].map(({ label, value, desc }) => (
          <div key={label} className="rounded-xl border border-border bg-card p-5">
            <p className="text-sm text-muted-foreground">{label}</p>
            <p className="text-3xl font-bold mt-1">{value}</p>
            <p className="text-xs text-muted-foreground mt-1">{desc}</p>
          </div>
        ))}
      </div>

      {/* Coming soon */}
      <div className="rounded-xl border border-dashed border-border bg-muted/40 p-16 text-center">
        <div className="flex justify-center mb-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary/10">
            <BarChart3Icon className="h-8 w-8 text-primary" />
          </div>
        </div>
        <h2 className="text-xl font-semibold mb-2">Detailed Analytics Coming Soon</h2>
        <p className="text-muted-foreground max-w-sm mx-auto text-sm leading-relaxed">
          Charts, funnel breakdowns, company-level response rates, salary benchmarks,
          and AI-generated insights will be available here.
        </p>
      </div>
    </div>
  )
}
