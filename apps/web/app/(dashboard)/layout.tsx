import Link from 'next/link'
import { UserButton } from '@clerk/nextjs'
import {
  LayoutDashboardIcon,
  BriefcaseIcon,
  FileTextIcon,
  BarChart3Icon,
  SettingsIcon,
  UserIcon,
  SendIcon,
  BotIcon,
} from 'lucide-react'

const navItems = [
  { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboardIcon },
  { href: '/jobs', label: 'Jobs', icon: BriefcaseIcon },
  { href: '/applications', label: 'Applications', icon: SendIcon },
  { href: '/resumes', label: 'Resumes', icon: FileTextIcon },
  { href: '/analytics', label: 'Analytics', icon: BarChart3Icon },
  { href: '/settings', label: 'Settings', icon: SettingsIcon },
  { href: '/profile', label: 'Profile', icon: UserIcon },
]

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <div className="flex h-screen overflow-hidden bg-background">
      {/* Sidebar */}
      <aside className="hidden md:flex w-64 flex-col border-r border-border bg-card shrink-0">
        {/* Logo */}
        <div className="flex items-center gap-2 px-6 py-5 border-b border-border">
          <BotIcon className="h-7 w-7 text-primary" />
          <span className="text-lg font-bold tracking-tight">HiristAI</span>
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto py-4 px-3">
          <ul className="space-y-1">
            {navItems.map(({ href, label, icon: Icon }) => (
              <li key={href}>
                <Link
                  href={href}
                  className="flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground transition-colors group"
                >
                  <Icon className="h-4 w-4 shrink-0 group-hover:text-primary transition-colors" />
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        {/* User area */}
        <div className="border-t border-border px-4 py-4">
          <div className="flex items-center gap-3">
            <UserButton afterSignOutUrl="/" />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-foreground truncate">My Account</p>
              <p className="text-xs text-muted-foreground truncate">Manage account</p>
            </div>
          </div>
        </div>
      </aside>

      {/* Mobile header */}
      <div className="md:hidden fixed top-0 inset-x-0 z-10 flex items-center justify-between border-b border-border bg-card px-4 py-3">
        <div className="flex items-center gap-2">
          <BotIcon className="h-6 w-6 text-primary" />
          <span className="font-bold">HiristAI</span>
        </div>
        <UserButton afterSignOutUrl="/" />
      </div>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto md:pt-0 pt-14">
        <div className="container max-w-6xl py-8">
          {children}
        </div>
      </main>
    </div>
  )
}
