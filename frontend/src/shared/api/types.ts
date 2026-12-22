export interface ApiErrorResponse {
  detail: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: 'bearer';
  user_id: string;
  session_id: string;
  expires_in: number;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  first_name: string;
  last_name: string;
  password: string;
  password_confirm: string;
}

export interface RegisterResponse {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  created_at: string;
}

export interface UserProfile {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  middle_name: string | null;
  avatar_id: string | null;
  is_active: boolean;
  is_admin: boolean;
  created_at: string;
  updated_at: string | null;
}

export type DemoRole = 'teacher' | 'student';

export interface DemoStartPayload {
  role: DemoRole;
}

export interface SuccessResponse {
  ok: true;
}
