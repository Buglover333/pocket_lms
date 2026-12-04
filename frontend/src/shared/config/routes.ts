export const ROUTES = {
  DASHBOARD: '/',
  LOGIN: '/login',
  REGISTER: '/register',
  RESET_PASSWORD: '/reset-password',
  FORBIDDEN: '/403',
} as const;

export type AppRoute = (typeof ROUTES)[keyof typeof ROUTES];
