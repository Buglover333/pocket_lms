import { apiClient } from '@/shared/api/http';
import type {
  AuthResponse,
  DemoStartPayload,
  LoginPayload,
  RegisterPayload,
  RegisterResponse,
  SuccessResponse,
  UserProfile,
} from '@/shared/api/types';

export async function loginRequest(
  payload: LoginPayload,
  deviceName?: string,
): Promise<AuthResponse> {
  const response = await apiClient.post<AuthResponse>('/auth', payload, {
    params: deviceName ? { device_name: deviceName } : undefined,
  });
  return response.data;
}

export async function demoStartRequest(
  payload: DemoStartPayload,
): Promise<AuthResponse> {
  const response = await apiClient.post<AuthResponse>('/demo/start', payload);
  return response.data;
}

export async function registerRequest(
  payload: RegisterPayload,
): Promise<RegisterResponse> {
  const response = await apiClient.post<RegisterResponse>('/register', payload);
  return response.data;
}

export async function logoutRequest(): Promise<SuccessResponse> {
  const response = await apiClient.post<SuccessResponse>('/auth/logout');
  return response.data;
}

export async function getUserInfoRequest(userId: string): Promise<UserProfile> {
  const response = await apiClient.get<UserProfile>('/get_user_info', {
    params: { user_id: userId },
  });
  return response.data;
}
