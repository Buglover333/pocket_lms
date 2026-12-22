import axios from 'axios';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  demoStartRequest,
  getUserInfoRequest,
  loginRequest,
  logoutRequest,
} from '@/features/auth/api';
import { refreshSession } from '@/shared/api/http';
import { tokenStore } from '@/shared/api/tokenStore';
import type { DemoRole, LoginPayload, UserProfile } from '@/shared/api/types';
import { ROUTES } from '@/shared/config/routes';

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated';

export interface AuthContextValue {
  status: AuthStatus;
  user: UserProfile | null;
  isAuthenticated: boolean;
  login: (payload: LoginPayload) => Promise<UserProfile>;
  loginDemo: (role: DemoRole) => Promise<UserProfile>;
  logout: () => Promise<void>;
  checkSession: () => Promise<UserProfile | null>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: ReactNode;
  skipInitialCheck?: boolean;
}

async function resolveSessionProfile(): Promise<UserProfile> {
  let userId = tokenStore.getUserId();
  if (!tokenStore.getAccessToken() || !userId) {
    const refreshed = await refreshSession({ suppressSessionExpired: true });
    userId = refreshed.user_id;
  }
  return getUserInfoRequest(userId);
}

export function AuthProvider({
  children,
  skipInitialCheck = false,
}: AuthProviderProps) {
  const navigate = useNavigate();
  const location = useLocation();

  const [status, setStatus] = useState<AuthStatus>(
    skipInitialCheck ? 'unauthenticated' : 'loading',
  );
  const [user, setUser] = useState<UserProfile | null>(null);
  const pathnameRef = useRef(location.pathname);
  const activeLogoutPromiseRef = useRef<Promise<void> | null>(null);

  useEffect(() => {
    pathnameRef.current = location.pathname;
  }, [location.pathname]);

  const checkSession = useCallback(async (): Promise<UserProfile | null> => {
    setStatus((prev) => (prev === 'authenticated' ? prev : 'loading'));

    try {
      const profile = await resolveSessionProfile();
      setUser(profile);
      setStatus('authenticated');
      return profile;
    } catch {
      tokenStore.clearSession();
      setUser(null);
      setStatus('unauthenticated');
      return null;
    }
  }, []);

  const login = useCallback(async (payload: LoginPayload): Promise<UserProfile> => {
    const auth = await loginRequest(payload);
    tokenStore.setSession(auth.access_token, auth.user_id, auth.session_id);

    try {
      const profile = await getUserInfoRequest(auth.user_id);
      setUser(profile);
      setStatus('authenticated');
      return profile;
    } catch (error) {
      tokenStore.clearSession();
      setUser(null);
      setStatus('unauthenticated');
      throw error;
    }
  }, []);

  const loginDemo = useCallback(async (role: DemoRole): Promise<UserProfile> => {
    const auth = await demoStartRequest({ role });
    tokenStore.setSession(auth.access_token, auth.user_id, auth.session_id);

    try {
      const profile = await getUserInfoRequest(auth.user_id);
      setUser(profile);
      setStatus('authenticated');
      return profile;
    } catch (error) {
      tokenStore.clearSession();
      setUser(null);
      setStatus('unauthenticated');
      throw error;
    }
  }, []);

  const logout = useCallback((): Promise<void> => {
    if (activeLogoutPromiseRef.current) {
      return activeLogoutPromiseRef.current;
    }

    const promise = (async () => {
      let shouldClearSession = false;
      try {
        await logoutRequest();
        shouldClearSession = true;
      } catch (error) {
        if (axios.isAxiosError(error) && error.response?.status === 401) {
          shouldClearSession = true;
        } else {
          throw error;
        }
      } finally {
        if (shouldClearSession) {
          tokenStore.clearSession();
          setUser(null);
          setStatus('unauthenticated');
        }
      }
    })().finally(() => {
      activeLogoutPromiseRef.current = null;
    });

    activeLogoutPromiseRef.current = promise;
    return promise;
  }, []);

  useEffect(() => {
    const unsubscribe = tokenStore.subscribeSessionExpired(() => {
      setUser(null);
      setStatus('unauthenticated');
      if (
        pathnameRef.current !== ROUTES.LOGIN &&
        pathnameRef.current !== ROUTES.REGISTER &&
        pathnameRef.current !== ROUTES.DEMO
      ) {
        navigate(ROUTES.LOGIN, { replace: true });
      }
    });
    return unsubscribe;
  }, [navigate]);

  useEffect(() => {
    if (skipInitialCheck) {
      return;
    }
    let cancelled = false;

    void (async () => {
      try {
        const profile = await resolveSessionProfile();
        if (!cancelled) {
          setUser(profile);
          setStatus('authenticated');
        }
      } catch {
        if (!cancelled) {
          tokenStore.clearSession();
          setUser(null);
          setStatus('unauthenticated');
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [skipInitialCheck]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      isAuthenticated: status === 'authenticated',
      login,
      loginDemo,
      logout,
      checkSession,
    }),
    [status, user, login, loginDemo, logout, checkSession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
