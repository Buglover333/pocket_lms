/**
 * In-memory session store for the short-lived access JWT and user/session IDs.
 * Refresh tokens live exclusively in an HttpOnly SameSite=Strict cookie managed
 * by the backend, so nothing sensitive is ever persisted in localStorage or document.cookie.
 */

type SessionExpiredListener = () => void;

interface InMemorySession {
  accessToken: string | null;
  userId: string | null;
  sessionId: string | null;
}

const session: InMemorySession = {
  accessToken: null,
  userId: null,
  sessionId: null,
};

const sessionExpiredListeners = new Set<SessionExpiredListener>();

export const tokenStore = {
  getAccessToken(): string | null {
    return session.accessToken;
  },

  getUserId(): string | null {
    return session.userId;
  },

  getSessionId(): string | null {
    return session.sessionId;
  },

  setSession(accessToken: string, userId: string, sessionId: string): void {
    session.accessToken = accessToken;
    session.userId = userId;
    session.sessionId = sessionId;
  },

  clearSession(): void {
    session.accessToken = null;
    session.userId = null;
    session.sessionId = null;
  },

  subscribeSessionExpired(listener: SessionExpiredListener): () => void {
    sessionExpiredListeners.add(listener);
    return () => {
      sessionExpiredListeners.delete(listener);
    };
  },

  notifySessionExpired(): void {
    for (const listener of sessionExpiredListeners) {
      listener();
    }
  },
};
