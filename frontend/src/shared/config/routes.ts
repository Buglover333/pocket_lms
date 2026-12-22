export const ROUTES = {
  DASHBOARD: '/',
  COURSE: '/courses/:courseId',
  ASSIGNMENT: '/assignments/:assignmentId',
  LOGIN: '/login',
  DEMO: '/demo',
  REGISTER: '/register',
  RESET_PASSWORD: '/reset-password',
  FORBIDDEN: '/403',
} as const;

export type AppRoute = (typeof ROUTES)[keyof typeof ROUTES];
