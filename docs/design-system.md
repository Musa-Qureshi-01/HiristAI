# HiristAI Design System

Extracted from browser inspection of `heidihealth.com/en-gb`, `heidihealth.com/en-gb/resource-centre`, and `heidihealth.com/en-gb/scribe`, adapted to HiristAI's own brand identity.

## 1. Reference Observations
- **Palette:** Warm ivory cream canvas (`#fcfaf8`), deep warm bark ink (`#28030f`), muted plum-brown secondary text (`#755760`), sand surface (`#f9f4f1`), and selective sunlight yellow (`#fbf582`) accents.
- **Typography:** High-contrast editorial serif (`weight: 400`, tight `-0.04em` to `-0.05em` tracking, selective italic emphasis) paired with clean geometric sans-serif body (`16px`, `1.4–1.5` line height).
  - *Font licensing note:* Heidi uses commercial `Exposure` + `General Sans`. To avoid redistributing proprietary fonts without a license, HiristAI uses Google's SIL-OFL **`Newsreader`** (normal + italic) + **`Plus Jakarta Sans`** via `next/font/google`. If you supply licensed `Exposure` / `General Sans` `.woff2` files later, swap the two `next/font` declarations in `apps/web/app/layout.tsx`.
- **Layout & Rhythm:** Generous vertical section spacing (`72px`–`112px`), `1280px` max content width, `72px` sticky translucent header (`bg-white/80 backdrop-blur`), `12px` button radius, `36px` hero product-stage radius, warm brown-tinted shadows, and full-width dark bark (`#28030f`) footer.

## 2. Token Architecture (`apps/web/styles/tokens.css` & `theme.css`)
- **Foundation tokens:** `--brand-accent`, `--brand-ink`, `--brand-cream`, `--brand-sand`, `--brand-muted`, spacing, radii, shadows, motion.
- **Semantic tokens:** `--background`, `--foreground`, `--primary`, `--accent` / `--accent-hover` / `--accent-soft` (derived via `color-mix` from `--brand-accent`), plus independent `--success`, `--warning`, `--destructive`, `--info`.
- **Component tokens:** `--header-height`, `--banner-height`, `--btn-radius`, `--card-radius`, `--hero-media-radius`.

## 3. Re-theming `--brand-accent`
Edit **one variable** in `apps/web/styles/tokens.css`:
```css
:root {
  --brand-accent: #fbf582; /* Change to any accessible brand accent */
}
```
All accent buttons, announcement banner, soft highlights, selection background, and focus rings derive from `--brand-accent`, while `--success`, `--warning`, and `--destructive` remain unchanged.
