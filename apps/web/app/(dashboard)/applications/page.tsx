import { SendIcon } from 'lucide-react'

export default function ApplicationsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Applications</h1>
        <p className="text-muted-foreground mt-1">
          Track all your submitted job applications in one place
        </p>
      </div>

      {/* Stats strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Total Sent', value: '48', color: 'text-foreground' },
          { label: 'Under Review', value: '12', color: 'text-yellow-600' },
          { label: 'Interviewing', value: '7', color: 'text-green-600' },
          { label: 'Rejected', value: '21', color: 'text-red-500' },
        ].map(({ label, value, color }) => (
          <div key={label} className="rounded-lg border border-border bg-card p-4 text-center">
            <p className={`text-2xl font-bold ${color}`}>{value}</p>
            <p className="text-xs text-muted-foreground mt-0.5">{label}</p>
          </div>
        ))}
      </div>

      {/* Coming soon */}
      <div className="rounded-xl border border-dashed border-border bg-muted/40 p-16 text-center">
        <div className="flex justify-center mb-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary/10">
            <SendIcon className="h-8 w-8 text-primary" />
          </div>
        </div>
        <h2 className="text-xl font-semibold mb-2">Application Tracker Coming Soon</h2>
        <p className="text-muted-foreground max-w-sm mx-auto text-sm leading-relaxed">
          Full application timeline, status history, and recruiter contact information
          will be displayed here once your first applications are submitted.
        </p>
      </div>
    </div>
  )
}
