const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').trim();

export const ENV = {
  API_BASE_URL: (rawBaseUrl || '/api').replace(/\/+$/, ''),
} as const;
