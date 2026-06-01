# Frontend — AI Assistant Agent UI

## OVERVIEW

Vue 3 + TypeScript + Element Plus SPA. Features: SSE-streaming chat, knowledge base management, admin dashboard. Guest mode for personal use.

## STRUCTURE

```
frontend/src/
├── views/             # Page components
│   ├── chat/          # ChatView — messages, streaming, file attachments
│   ├── knowledge/     # KnowledgeView — KB list, document upload
│   ├── admin/         # AdminView — stats, services status, config
│   ├── auth/          # Login, Register
│   └── webpage/       # WebPageView — URL content management
├── components/        # Reusable components
│   ├── ChatInput.vue          # Message input with file attachment
│   ├── ChatMessage.vue        # Single message (user/assistant/tool)
│   ├── Sidebar.vue            # Conversation list sidebar
│   ├── AgentThinkingPanel.vue # Agent plan/thinking visualization
│   ├── ToolCallCard.vue       # Tool call result card
│   └── CodeBlock.vue          # Syntax-highlighted code block
├── stores/            # Pinia stores
│   ├── auth.ts        # Auth state, guest mode, token management
│   └── chat.ts        # Messages, streaming, SSE event handling
├── router/            # Vue Router — lazy-loaded views, auth guard
├── layouts/           # MainLayout.vue (sidebar + router-view)
├── styles/            # CSS — variables.css, global.css, chat-markdown.css
├── types/             # TypeScript types — agent.ts
├── App.vue            # Root — router-view, auth init
└── main.ts            # App bootstrap — Pinia, Router, Element Plus, locale
```

## WHERE TO LOOK

| Task | Location | Notes |
|------|----------|-------|
| Add route | `router/index.ts` → add route → create view in `views/` | Lazy-loaded: `() => import(...)` |
| Add page | `views/{feature}/` | One `.vue` per view, Composition API |
| Add component | `components/` | `<script setup lang="ts">` |
| Add store | `stores/` | `defineStore('name', () => { ... })` setup syntax |
| Auth logic | `stores/auth.ts` | Guest mode: `initAuth()` sets `guest-token` |
| Chat streaming | `stores/chat.ts` | SSE event parsing: plan/tool_call/tool_result/content/done/error |
| API calls | Inline `axios` (no dedicated api/ layer) | Base URL: `/api/v1`, auth header set in `auth.ts` |
| Styling | `styles/` | CSS variables in `variables.css`, Element Plus theme overrides |

## CONVENTIONS

- **Composition API only** — `<script setup lang="ts">`, no Options API
- **TypeScript strict** — `strict: true`, `noUnusedLocals: true`, `noUnusedParameters: true`
- **Path alias** `@/` → `src/` (configured in `tsconfig.json` + `vite.config.ts`)
- **Element Plus** with Chinese locale (`zhCn`), all icons registered globally in `main.ts`
- **Lazy routes** — all views use dynamic imports for code splitting
- **Auth guard** in `router.beforeEach`: public routes redirect authed users to `/`, admin routes check `is_superuser`
- **Guest mode**: On first load, `initAuth()` auto-logs in as guest with `guest-token` (if no existing real token)
- **SSE streaming**: ChatStore parses `text/event-stream`, dispatches typed events to UI
- **No dedicated API layer** — axios calls are inline in stores/views (not in a separate `api/` directory)
- **Build**: `vue-tsc && vite build` — type checking before bundling
- **Dev proxy**: `/api` → `http://localhost:8001` (Vite dev server)

## ANTI-PATTERNS

- **NEVER** use Options API — Composition API with `<script setup>` only
- **NEVER** import views directly in router — always use dynamic `() => import(...)`
- **DO NOT** bypass auth store for token management — use `useAuthStore()`
- **DO NOT** hardcode API URLs — use relative paths (`/api/v1/...`)

## COMMANDS

```bash
# Dev server (port 3000)
npm run dev

# Build
npm run build

# Lint
npm run lint

# Format
npm run format
```

## NOTES

- Frontend dev server runs on **port 3000**, proxying `/api` to backend at `localhost:8001`.
- `sass` dependency exists but CSS files use `.css` extension — SCSS available if needed.
- `marked` + `highlight.js` for chat markdown rendering — styles in `styles/chat-markdown.css`.
- No formal test setup — no `vitest`/`jest` config present.
- `Element Plus` dark mode support is available but not currently configured.
