import path from 'node:path';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv, type ProxyOptions } from 'vite';

/**
 * Bypass proxy for browser HTML navigation requests (e.g. F5 on /register),
 * so React Router handles SPA routes instead of hitting FastAPI POST endpoints.
 */
function bypassHtmlNavigation(req: {
  method?: string;
  headers: { accept?: string };
}): string | undefined {
  if (req.method === 'GET' && req.headers.accept?.includes('text/html')) {
    return '/index.html';
  }
  return undefined;
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const apiTarget = env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000';

  const sameOriginProxy: ProxyOptions = {
    target: apiTarget,
    changeOrigin: true,
    bypass: bypassHtmlNavigation,
  };

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        '@': path.resolve(import.meta.dirname, './src'),
      },
    },
    server: {
      port: 5173,
      strictPort: true,
      proxy: {
        // Optional /api prefix support if VITE_API_BASE_URL=/api is configured
        '/api': {
          target: apiTarget,
          changeOrigin: true,
          rewrite: (requestPath) => requestPath.replace(/^\/api/, ''),
        },
        // Direct FastAPI endpoints proxied same-origin for HttpOnly SameSite=Strict cookies
        '^/(?:auth(?:/|\\?|$)|register(?:/|\\?|$)|admin/|get_|create_|update_|delete_|accept_|revoke_|remove_|submit_|resubmit_|grade_|return_|upload_|complete_)':
          sameOriginProxy,
        '/docs': {
          target: apiTarget,
          changeOrigin: true,
        },
        '/openapi.json': {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
