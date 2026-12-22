import axios, {
  AxiosError,
  AxiosHeaders,
  type InternalAxiosRequestConfig,
} from 'axios';
import { ENV } from '@/shared/config/env';
import { tokenStore } from '@/shared/api/tokenStore';
import type { ApiErrorResponse, AuthResponse } from '@/shared/api/types';

declare module 'axios' {
  export interface AxiosRequestConfig {
    _retry?: boolean;
    _skipAuthRefresh?: boolean;
  }
}

export const CSRF_HEADER_NAME = 'X-Requested-With';
export const CSRF_HEADER_VALUE = 'PocketLMS';
const REFRESH_LOCK_NAME = 'pocket-lms-refresh';

/**
 * Auth endpoints whose 401 responses must never trigger a refresh retry loop.
 * Exact pathname matching ensures protected endpoints like /auth/sessions and
 * /auth/logout still refresh normally when their access token expires.
 */
const NON_REFRESHABLE_PATHS = new Set([
  '/auth',
  '/auth/refresh',
  '/register',
  '/auth/reset_password',
  '/demo/start',
]);

export function extractEndpointPath(url?: string, baseURL?: string): string {
  if (!url) return '';
  let path = url;
  if (/^https?:\/\//i.test(path)) {
    try {
      path = new URL(path).pathname;
    } catch {
      path = path.split(/[?#]/)[0] ?? '';
    }
  } else {
    path = path.split(/[?#]/)[0] ?? '';
  }

  const normalizedBase = (baseURL ?? '').replace(/\/+$/, '');
  if (
    normalizedBase &&
    normalizedBase.startsWith('/') &&
    (path === normalizedBase || path.startsWith(`${normalizedBase}/`))
  ) {
    path = path.slice(normalizedBase.length) || '/';
  }

  if (!path.startsWith('/')) {
    path = `/${path}`;
  }
  return path.length > 1 ? path.replace(/\/+$/, '') : path;
}

export function isNonRefreshableEndpoint(url?: string, baseURL?: string): boolean {
  return NON_REFRESHABLE_PATHS.has(extractEndpointPath(url, baseURL));
}

function setHeader(
  config: InternalAxiosRequestConfig,
  name: string,
  value: string,
): void {
  if (config.headers instanceof AxiosHeaders) {
    config.headers.set(name, value);
  } else {
    const headers = AxiosHeaders.from(config.headers);
    headers.set(name, value);
    config.headers = headers;
  }
}

export const apiClient = axios.create({
  baseURL: ENV.API_BASE_URL,
  withCredentials: true,
  headers: {
    [CSRF_HEADER_NAME]: CSRF_HEADER_VALUE,
  },
});

apiClient.interceptors.request.use((config) => {
  config.withCredentials = true;
  setHeader(config, CSRF_HEADER_NAME, CSRF_HEADER_VALUE);

  const path = extractEndpointPath(config.url, config.baseURL);
  if (!NON_REFRESHABLE_PATHS.has(path)) {
    const token = tokenStore.getAccessToken();
    if (token && !config.headers?.has('Authorization')) {
      setHeader(config, 'Authorization', `Bearer ${token}`);
    }
  }

  return config;
});

/**
 * Cross-tab serialization for POST /auth/refresh.
 *
 * The backend rotates the single-use HttpOnly refresh cookie inside `rotate_refresh()`
 * and immediately revokes the whole device session if an old refresh token is reused.
 * Wrapping the refresh call in `navigator.locks.request('pocket-lms-refresh', ...)`
 * serializes refreshes across open browser tabs so a second tab waits until the
 * cookie jar is updated with the new cookie before issuing its request.
 * Environments without Web Locks (e.g., jsdom tests) fall back to direct execution,
 * while in-tab concurrency is still deduplicated via `activeRefreshPromise`.
 */
async function withCrossTabRefreshLock<T>(task: () => Promise<T>): Promise<T> {
  if (
    typeof navigator !== 'undefined' &&
    typeof navigator.locks?.request === 'function'
  ) {
    return navigator.locks.request(REFRESH_LOCK_NAME, task);
  }
  return task();
}

let activeRefreshPromise: Promise<AuthResponse> | null = null;

export interface RefreshOptions {
  /**
   * Used during initial cold-start session probe (`checkSession`): a 401 simply
   * means the visitor is logged out and should not trigger an active-session expiry redirect.
   */
  suppressSessionExpired?: boolean;
}

export function refreshSession(
  options: RefreshOptions = {},
): Promise<AuthResponse> {
  if (activeRefreshPromise) {
    return activeRefreshPromise;
  }

  activeRefreshPromise = withCrossTabRefreshLock(async () => {
    try {
      const response = await apiClient.post<AuthResponse>(
        '/auth/refresh',
        undefined,
        {
          withCredentials: true,
          _skipAuthRefresh: true,
          headers: {
            [CSRF_HEADER_NAME]: CSRF_HEADER_VALUE,
          },
        },
      );
      const data = response.data;
      tokenStore.setSession(data.access_token, data.user_id, data.session_id);
      return data;
    } catch (error) {
      tokenStore.clearSession();
      if (!options.suppressSessionExpired) {
        tokenStore.notifySessionExpired();
      }
      throw error;
    }
  }).finally(() => {
    activeRefreshPromise = null;
  });

  return activeRefreshPromise;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiErrorResponse>) => {
    const originalRequest = error.config;
    if (!originalRequest) {
      return Promise.reject(error);
    }

    const status = error.response?.status;
    const shouldAttemptRefresh =
      status === 401 &&
      !originalRequest._retry &&
      !originalRequest._skipAuthRefresh &&
      !isNonRefreshableEndpoint(originalRequest.url, originalRequest.baseURL);

    if (!shouldAttemptRefresh) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    const refreshed = await refreshSession();
    setHeader(originalRequest, 'Authorization', `Bearer ${refreshed.access_token}`);
    return apiClient(originalRequest);
  },
);

export function getApiErrorMessage(
  error: unknown,
  fallback = 'Произошла ошибка при обращении к серверу',
): string {
  if (axios.isAxiosError<ApiErrorResponse>(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === 'string' && detail.trim().length > 0) {
      return detail;
    }
  }
  return fallback;
}
