# CLAUDE.md — Ketchup

## Stack (plánovaný)
- Next.js 14, TypeScript, Tailwind, Prisma, PostgreSQL

> Projekt zatím není inicializovaný. Až se vytvoří `package.json`, doplň sem skutečné příkazy.

## Příkazy
- Dev server: `npm run dev`
- Build: `npm run build`
- Lint: `npm run lint`
- Testy: `npm run test`

## Workflow
- Nikdy necommituj s failing testy
- Po změně Prisma schématu spusť `npx prisma generate`
- Env proměnné patří do `.env.local`

## Konvence
- Komponenty: PascalCase v `src/components/`
- API routes: kebab-case
- TypeScript strict mode