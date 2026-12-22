import { apiClient } from '@/shared/api/http';

export interface Course {
  title: string;
  description?: string | null;
  role?: 'owner' | 'teacher' | 'student' | null;
  author_first_name?: string;
  author_last_name?: string;
  invite_code?: string | null;
}

export interface Material {
  id: string;
  title: string;
  content_markdown?: string | null;
  files?: Array<{
    file_type: string;
    mime_type?: string | null;
    file_name?: string | null;
  }>;
}

interface MaterialData {
  material: Material;
  files: { id: string; url: string; file_name?: string | null }[];
}

export interface Assignment {
  id: string;
  title: string;
  max_score?: number;
  score?: number | null;
  submission_status?: string | null;
  submitted_count?: number | null;
  student_count?: number | null;
  ungraded_count?: number | null;
  due_date?: string | null;
}

function courseQuery<T>(path: string) {
  return async (courseId: string, signal: AbortSignal) => {
    const { data } = await apiClient.get<T>(path, {
      params: { course_id: courseId },
      signal,
    });
    return data;
  };
}

export const getCourse = courseQuery<Course>('/get_course_data');
export const getMaterials = courseQuery<{ items: Material[] }>(
  '/get_materials',
);
export const getAssignments = courseQuery<Assignment[]>('/get_assignments');

export async function getMaterial(materialId: string, signal: AbortSignal) {
  const { data } = await apiClient.get<MaterialData>('/get_material_data', {
    params: { material_id: materialId },
    signal,
  });
  return data;
}

export function createMaterial(payload: {
  discipline_id: string;
  title: string;
  content_markdown: string | null;
}) {
  return apiClient.post('/create_material', payload);
}

export function createAssignment(payload: {
  discipline_id: string;
  title: string;
  description_markdown: string;
  due_date: string | null;
}) {
  return apiClient.post('/create_assignment', payload);
}
