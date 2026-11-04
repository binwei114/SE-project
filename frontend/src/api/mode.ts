// Enabled only by an explicitly selected Vite mode, never by a failed HTTP call.
export function isSampleMode(): boolean { return import.meta.env.MODE === 'sample' }
