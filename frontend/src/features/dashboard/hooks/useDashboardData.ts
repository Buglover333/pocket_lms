import axios from 'axios';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  getCourses,
  getDeadlines,
  getRecentSubmissions,
} from '@/features/dashboard/api/dashboardApi';
import type {
  AsyncResourceState,
  CourseItem,
  DeadlineItem,
  RecentSubmissionItem,
} from '@/features/dashboard/api/types';

export interface UseDashboardDataResult {
  courses: AsyncResourceState<CourseItem[]>;
  deadlines: AsyncResourceState<DeadlineItem[]>;
  recentSubmissions: AsyncResourceState<RecentSubmissionItem[]>;
  studentCourses: CourseItem[];
  teacherCourses: CourseItem[];
  refetchCourses: () => Promise<void>;
  refetchDeadlines: () => Promise<void>;
  refetchRecentSubmissions: () => Promise<void>;
}

function isAbortError(error: unknown, signal: AbortSignal): boolean {
  if (signal.aborted) {
    return true;
  }
  return axios.isCancel(error);
}

export function useDashboardData(
  userId: string | undefined,
): UseDashboardDataResult {
  const [courses, setCourses] = useState<AsyncResourceState<CourseItem[]>>({
    status: 'loading',
    data: [],
    isFetching: Boolean(userId),
  });
  const [deadlines, setDeadlines] = useState<
    AsyncResourceState<DeadlineItem[]>
  >({
    status: 'loading',
    data: [],
    isFetching: Boolean(userId),
  });
  const [recentSubmissions, setRecentSubmissions] = useState<
    AsyncResourceState<RecentSubmissionItem[]>
  >({
    status: 'loading',
    data: [],
    isFetching: Boolean(userId),
  });

  const coursesAbortRef = useRef<AbortController | null>(null);
  const deadlinesAbortRef = useRef<AbortController | null>(null);
  const submissionsAbortRef = useRef<AbortController | null>(null);

  const coursesReqIdRef = useRef(0);
  const deadlinesReqIdRef = useRef(0);
  const submissionsReqIdRef = useRef(0);

  const refetchCourses = useCallback(async () => {
    if (!userId) {
      return;
    }

    coursesAbortRef.current?.abort();
    const controller = new AbortController();
    coursesAbortRef.current = controller;
    const reqId = ++coursesReqIdRef.current;

    setCourses((prev) => ({
      ...prev,
      status: prev.status === 'success' ? 'success' : 'loading',
      isFetching: true,
    }));

    try {
      const items = await getCourses(userId, controller.signal);
      if (reqId !== coursesReqIdRef.current) {
        return;
      }
      setCourses({
        status: 'success',
        data: items,
        isFetching: false,
      });
    } catch (error) {
      if (
        reqId !== coursesReqIdRef.current ||
        isAbortError(error, controller.signal)
      ) {
        return;
      }
      setCourses({
        status: 'error',
        data: [],
        isFetching: false,
      });
    }
  }, [userId]);

  const refetchDeadlines = useCallback(async () => {
    if (!userId) {
      return;
    }

    deadlinesAbortRef.current?.abort();
    const controller = new AbortController();
    deadlinesAbortRef.current = controller;
    const reqId = ++deadlinesReqIdRef.current;

    setDeadlines((prev) => ({
      ...prev,
      status: prev.status === 'success' ? 'success' : 'loading',
      isFetching: true,
    }));

    try {
      const items = await getDeadlines(controller.signal);
      if (reqId !== deadlinesReqIdRef.current) {
        return;
      }
      setDeadlines({
        status: 'success',
        data: items,
        isFetching: false,
      });
    } catch (error) {
      if (
        reqId !== deadlinesReqIdRef.current ||
        isAbortError(error, controller.signal)
      ) {
        return;
      }
      setDeadlines({
        status: 'error',
        data: [],
        isFetching: false,
      });
    }
  }, [userId]);

  const refetchRecentSubmissions = useCallback(async () => {
    if (!userId) {
      return;
    }

    submissionsAbortRef.current?.abort();
    const controller = new AbortController();
    submissionsAbortRef.current = controller;
    const reqId = ++submissionsReqIdRef.current;

    setRecentSubmissions((prev) => ({
      ...prev,
      status: prev.status === 'success' ? 'success' : 'loading',
      isFetching: true,
    }));

    try {
      const items = await getRecentSubmissions(controller.signal);
      if (reqId !== submissionsReqIdRef.current) {
        return;
      }
      setRecentSubmissions({
        status: 'success',
        data: items,
        isFetching: false,
      });
    } catch (error) {
      if (
        reqId !== submissionsReqIdRef.current ||
        isAbortError(error, controller.signal)
      ) {
        return;
      }
      setRecentSubmissions({
        status: 'error',
        data: [],
        isFetching: false,
      });
    }
  }, [userId]);

  useEffect(() => {
    if (!userId) {
      return;
    }

    // Fire all 3 requests independently and in parallel (no Promise.all).
    coursesAbortRef.current?.abort();
    const coursesController = new AbortController();
    coursesAbortRef.current = coursesController;
    const coursesReqId = ++coursesReqIdRef.current;

    deadlinesAbortRef.current?.abort();
    const deadlinesController = new AbortController();
    deadlinesAbortRef.current = deadlinesController;
    const deadlinesReqId = ++deadlinesReqIdRef.current;

    submissionsAbortRef.current?.abort();
    const submissionsController = new AbortController();
    submissionsAbortRef.current = submissionsController;
    const submissionsReqId = ++submissionsReqIdRef.current;

    void (async () => {
      try {
        const items = await getCourses(userId, coursesController.signal);
        if (coursesReqId !== coursesReqIdRef.current) {
          return;
        }
        setCourses({
          status: 'success',
          data: items,
          isFetching: false,
        });
      } catch (error) {
        if (
          coursesReqId !== coursesReqIdRef.current ||
          isAbortError(error, coursesController.signal)
        ) {
          return;
        }
        setCourses({
          status: 'error',
          data: [],
          isFetching: false,
        });
      }
    })();

    void (async () => {
      try {
        const items = await getDeadlines(deadlinesController.signal);
        if (deadlinesReqId !== deadlinesReqIdRef.current) {
          return;
        }
        setDeadlines({
          status: 'success',
          data: items,
          isFetching: false,
        });
      } catch (error) {
        if (
          deadlinesReqId !== deadlinesReqIdRef.current ||
          isAbortError(error, deadlinesController.signal)
        ) {
          return;
        }
        setDeadlines({
          status: 'error',
          data: [],
          isFetching: false,
        });
      }
    })();

    void (async () => {
      try {
        const items = await getRecentSubmissions(submissionsController.signal);
        if (submissionsReqId !== submissionsReqIdRef.current) {
          return;
        }
        setRecentSubmissions({
          status: 'success',
          data: items,
          isFetching: false,
        });
      } catch (error) {
        if (
          submissionsReqId !== submissionsReqIdRef.current ||
          isAbortError(error, submissionsController.signal)
        ) {
          return;
        }
        setRecentSubmissions({
          status: 'error',
          data: [],
          isFetching: false,
        });
      }
    })();

    return () => {
      coursesController.abort();
      deadlinesController.abort();
      submissionsController.abort();
    };
  }, [userId]);

  const studentCourses = useMemo(
    () => courses.data.filter((course) => course.role === 'student'),
    [courses.data],
  );

  const teacherCourses = useMemo(
    () =>
      courses.data.filter(
        (course) => course.role === 'owner' || course.role === 'teacher',
      ),
    [courses.data],
  );

  return {
    courses,
    deadlines,
    recentSubmissions,
    studentCourses,
    teacherCourses,
    refetchCourses,
    refetchDeadlines,
    refetchRecentSubmissions,
  };
}
