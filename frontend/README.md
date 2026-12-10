# KAVACH frontend

Next.js 16 App Router app. See the [root README](../README.md) for setup.

- `app/` — routes (one folder per module)
- `components/kavach/` — KAVACH design system (shell, sidebar, page header, stat card, status badge, hash display, empty state…)
- `components/ui/` — shadcn/ui primitives (Base UI based — use the `render` prop, not `asChild`)
- `services/api.ts` — typed calls to the FastAPI backend (`NEXT_PUBLIC_API_URL`, default `http://localhost:8000`)
- `hooks/use-api.ts` — loading / error / polling helper
- `lib/navigation.ts` — module list, phases and planned capabilities
