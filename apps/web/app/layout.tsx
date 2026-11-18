import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import { ClerkProvider } from '@clerk/nextjs'
import './globals.css'

const inter = Inter({
  subsets: ['latin'],
  variable: '--font-sans',
  display: 'swap',
})

export const metadata: Metadata = {
  title: {
    default: 'HiristAI – Autonomous Job Hunting',
    template: '%s | HiristAI',
  },
  description:
    'HiristAI automates your entire job search: discovering relevant roles, crafting tailored applications, and tracking your progress — all powered by AI.',
  keywords: ['job hunting', 'AI job search', 'automated applications', 'career', 'resume'],
  authors: [{ name: 'HiristAI Team' }],
  creator: 'HiristAI',
  openGraph: {
    type: 'website',
    locale: 'en_US',
    url: 'https://hiristai.com',
    title: 'HiristAI – Autonomous Job Hunting',
    description: 'Let AI hunt jobs for you. Automatically discover, apply, and track your dream roles.',
    siteName: 'HiristAI',
  },
  twitter: {
    card: 'summary_large_image',
    title: 'HiristAI – Autonomous Job Hunting',
    description: 'Let AI hunt jobs for you. Automatically discover, apply, and track your dream roles.',
  },
  robots: {
    index: true,
    follow: true,
  },
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <ClerkProvider>
      <html lang="en" suppressHydrationWarning>
        <body className={`${inter.variable} font-sans antialiased min-h-screen bg-background`}>
          {/* ThemeProvider would go here once implemented */}
          {children}
        </body>
      </html>
    </ClerkProvider>
  )
}
