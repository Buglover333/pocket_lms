import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';
import { tokenStore } from '@/shared/api/tokenStore';

afterEach(() => {
  cleanup();
  tokenStore.clearSession();
});
