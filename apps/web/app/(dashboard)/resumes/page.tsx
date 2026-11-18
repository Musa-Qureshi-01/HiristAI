import { FileTextIcon, PlusIcon } from 'lucide-react'

export default function ResumesPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Resumes</h1>
          <p className="text-muted-foreground mt-1">
            Manage and optimize your resumes for different roles
          </p>
        </div>
        <button className="inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors">
          <PlusIcon className="h-4 w-4" />
          Upload Resume
        </button>
      </div>

      {/* Coming soon */}
      <div className="rounded-xl border border-dashed border-border bg-muted/40 p-16 text-center">
        <div className="flex justify-center mb-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary/10">
            <FileTextIcon className="h-8 w-8 text-primary" />
          </div>
        </div>
        <h2 className="text-xl font-semibold mb-2">Resume Manager Coming Soon</h2>
        <p className="text-muted-foreground max-w-sm mx-auto text-sm leading-relaxed">
          Upload multiple resume versions, let AI score them, and automatically select
          the best-fitting one for each application based on the job description.
        </p>
        <button className="mt-6 inline-flex items-center gap-2 rounded-md bg-primary px-5 py-2.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors">
          <PlusIcon className="h-4 w-4" />
          Upload Your First Resume
        </button>
      </div>
    </div>
  )
}
