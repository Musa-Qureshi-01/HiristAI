# HiristAI landing page

Public landing page for the planned HiristAI beta, built with Next.js App Router, React, Tailwind CSS v4, and local shadcn-style components backed by Radix UI.

## Run locally

From the repository root:

    npm run dev --workspace=web
    npm run lint --workspace=web
    npm run check-types --workspace=web
    npm run build --workspace=web
    npm run start --workspace=web

Development defaults to http://localhost:3000. Development and production builds use Next.js's documented Webpack option after a native Turbopack loading failure in this workspace.

## Deploy to Vercel

Import this repository as a single Vercel project for the web app. Set the Root Directory to `apps/web` and the Framework Preset to Next.js. Keep “Include source files outside of the Root Directory” enabled so the build can read the shared workspace packages. The Vercel configuration in this directory installs the `web` npm workspace and runs its Turborepo build with its workspace dependencies. No API, gateway, worker, or other backend service is deployed or routed by this project.

## Editing the page

- content/landing.ts owns navigation, copy, fictional product examples, FAQs, and social profile configuration.
- app/page.tsx composes the centered hero, workflow, Discover, Prepare, Track, product story, FAQ, and early access sections.
- components/landing/ contains sections and HTML product previews.
- components/ui/ contains Button, Input, Accordion, and Sheet primitives. See its README and MIT license for attribution.
- app/globals.css defines the light theme, deep teal accent, type scale, spacing, and responsive compositions.

Cal Sans headings and Geist body text are served locally. Cal Sans's OFL license is beside the font in app/fonts/. Desktop product sections target one viewport while smaller screens and longer content expand naturally. No scroll snapping or fixed section clipping is used. Accessibility features include a skip link, visible focus indicators, reduced-motion support, a mobile dialog, and keyboard-operable FAQ primitives.

## Preview boundaries and release inputs

The early access form validates email syntax in local React state. It makes no requests, stores no address, and explicitly tells visitors no registration occurred. Connect an approved collection flow before accepting real registrations.

Product previews are illustrative and use fictional data. No authentication or product backend is connected. About contains the product story without founder details.

Set verified LinkedIn, X, Instagram, and GitHub URLs in socials when available; null entries are omitted. Add the confirmed production domain as Next.js metadataBase in app/layout.tsx before deployment so generated social image URLs use the public origin. No domain, social handle, testimonials, adoption figures, or startup-program affiliation is invented.
