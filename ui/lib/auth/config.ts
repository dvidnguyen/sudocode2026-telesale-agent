// Auth gate switch. Off during M1 UI work: pages open without login, the user menu shows a guest state.
// Set AUTH_REQUIRED=true (ui/.env.local) to enforce login in proxy.ts and getCurrentUser().
export const AUTH_REQUIRED = process.env.AUTH_REQUIRED === "true"
