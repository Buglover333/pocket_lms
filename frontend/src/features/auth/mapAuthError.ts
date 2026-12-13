import axios from 'axios';
import { getApiErrorMessage } from '@/shared/api/http';

export function mapAuthError(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return 'Нет связи с сервером. Проверьте подключение к интернету.';
    }
    switch (error.response.status) {
      case 422:
        return 'Проверьте правильность введённых данных.';
      case 503:
        return 'Сервис временно недоступен. Попробуйте позже.';
    }
  }
  return getApiErrorMessage(error, fallback);
}
