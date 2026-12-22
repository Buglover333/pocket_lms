import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { AssignmentComments } from './AssignmentComments';
import {
  downloadSubmissionFile,
  getSubmissionData,
  gradeSubmission,
} from '@/features/assignment/api';
import { splitDescriptionMarkdown } from '../utils';
import type {
  AssignmentResponse,
  AssignmentStudentSubmissionItem,
  SubmissionFileResponse,
  SubmissionResponse,
} from '@/features/assignment/types';
import { formatFileSize, formatSubmittedAt } from '@/features/assignment/utils';

export interface TeacherGradingViewProps {
  assignment: AssignmentResponse;
  students: AssignmentStudentSubmissionItem[];
  onStudentUpdated: (updated: AssignmentStudentSubmissionItem) => void;
}

function getStudentDisplayName(item: AssignmentStudentSubmissionItem): string {
  const parts = [item.first_name, item.last_name].filter(Boolean);
  return parts.length > 0 ? parts.join(' ') : item.email;
}

interface StatusBadgeInfo {
  label: string;
  className: string;
}

function getStatusBadge(
  status: AssignmentStudentSubmissionItem['status'],
): StatusBadgeInfo {
  switch (status) {
    case 'graded':
      return {
        label: 'Оценено',
        className: 'bg-success/10 text-success border border-success/20',
      };
    case 'submitted':
      return {
        label: 'Сдано',
        className: 'bg-accent text-accent-foreground border border-border',
      };
    case 'in_review':
      return {
        label: 'На проверке',
        className: 'bg-accent text-accent-foreground border border-border',
      };
    case 'returned':
      return {
        label: 'На доработке',
        className:
          'bg-destructive/10 text-destructive border border-destructive/20',
      };
    case 'not_submitted':
    default:
      return {
        label: 'Не сдано',
        className: 'bg-card text-foreground border border-border',
      };
  }
}

export function TeacherGradingView({
  assignment,
  students,
  onStudentUpdated,
}: TeacherGradingViewProps) {
  const [query] = useSearchParams();
  const requested = query.get('submission');
  const initial =
    (requested && students.find((s) => s.submission_id === requested)) ||
    students[0];
  const [selectedUserId, setSelectedUserId] = useState<string | null>(
    () => initial?.user_id ?? null,
  );
  const [isStudentMenuOpen, setIsStudentMenuOpen] = useState(false);
  const [isDescriptionExpanded, setIsDescriptionExpanded] = useState(false);

  const [submissionDetail, setSubmissionDetail] =
    useState<SubmissionResponse | null>(null);
  const [submissionFiles, setSubmissionFiles] = useState<
    SubmissionFileResponse[]
  >([]);
  const [detailError, setDetailError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [isLoadingDetail, setIsLoadingDetail] = useState(
    !!initial?.submission_id,
  );

  const [scoreInput, setScoreInput] = useState(() =>
    initial?.score != null ? String(initial.score) : '',
  );

  const [scoreError, setScoreError] = useState<string | null>(null);
  const [saveState, setSaveState] = useState<
    'idle' | 'saving' | 'saved' | 'error'
  >('idle');
  const [saveErrorMessage, setSaveErrorMessage] = useState<string | null>(null);

  const [isDownloadingId, setIsDownloadingId] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const menuRef = useRef<HTMLDivElement>(null);

  const effectiveSelectedUserId = useMemo(() => {
    if (students.length === 0) return null;
    if (selectedUserId && students.some((s) => s.user_id === selectedUserId)) {
      return selectedUserId;
    }
    return students[0].user_id;
  }, [students, selectedUserId]);

  useEffect(() => {
    if (!isStudentMenuOpen) return;
    function handleOutsideClick(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsStudentMenuOpen(false);
      }
    }
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [isStudentMenuOpen]);

  const selectedStudent = useMemo(
    () => students.find((s) => s.user_id === effectiveSelectedUserId) ?? null,
    [students, effectiveSelectedUserId],
  );

  const selectedSubmissionId = selectedStudent?.submission_id ?? null;

  useEffect(() => {
    if (!selectedSubmissionId) {
      return;
    }

    const controller = new AbortController();

    (async () => {
      setDetailError(false);
      setIsLoadingDetail(true);
      try {
        const detail = await getSubmissionData(
          selectedSubmissionId,
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setSubmissionDetail(detail.submission);
        setSubmissionFiles(detail.files ?? []);
        if (detail.submission.score != null) {
          setScoreInput(String(detail.submission.score));
        }
      } catch {
        if (controller.signal.aborted) return;
        setDetailError(true);
        setSubmissionDetail(null);
        setSubmissionFiles([]);
      } finally {
        if (!controller.signal.aborted) {
          setIsLoadingDetail(false);
        }
      }
    })();

    return () => controller.abort();
  }, [selectedSubmissionId, effectiveSelectedUserId, retry]);

  const activeSubmissionIdRef = useRef<string | null>(selectedSubmissionId);
  useEffect(() => {
    activeSubmissionIdRef.current = selectedSubmissionId;
  }, [selectedSubmissionId]);

  const handleSelectStudent = (item: AssignmentStudentSubmissionItem) => {
    if (item.user_id === selectedUserId) {
      setIsStudentMenuOpen(false);
      return;
    }
    setSelectedUserId(item.user_id);
    setIsStudentMenuOpen(false);
    setDetailError(false);
    setScoreError(null);
    setSaveState('idle');
    setSaveErrorMessage(null);
    setDownloadError(null);
    setSubmissionDetail(null);
    setSubmissionFiles([]);
    setIsLoadingDetail(!!item.submission_id);
    setScoreInput(item.score != null ? String(item.score) : '');
  };

  const handleDownload = async (fileId: string, fileName: string) => {
    setDownloadError(null);
    setIsDownloadingId(fileId);
    try {
      await downloadSubmissionFile(fileId, fileName);
    } catch {
      setDownloadError('Не удалось скачать файл. Попробуйте ещё раз.');
    } finally {
      setIsDownloadingId(null);
    }
  };

  const maxAllowedScore = Math.min(assignment.max_score, 999);

  const handleSaveGrade = async () => {
    if (!selectedStudent || !selectedStudent.submission_id) {
      return;
    }

    const targetStudent = selectedStudent;
    const targetSubmissionId = selectedStudent.submission_id;

    const raw = scoreInput.trim().replace(',', '.');
    const parsed = Number(raw);
    if (
      raw === '' ||
      !Number.isFinite(parsed) ||
      !Number.isInteger(parsed) ||
      parsed < 0 ||
      parsed > maxAllowedScore
    ) {
      setScoreError(`Введите целое число от 0 до ${maxAllowedScore}`);
      setSaveState('idle');
      return;
    }

    setScoreError(null);
    setSaveState('saving');
    setSaveErrorMessage(null);

    try {
      const updated = await gradeSubmission(targetSubmissionId, {
        score: parsed,
      });

      onStudentUpdated({
        ...targetStudent,
        status: updated.status,
        score: updated.score,
        feedback: updated.feedback,
        graded_at: updated.graded_at,
      });

      if (activeSubmissionIdRef.current === targetSubmissionId) {
        setSubmissionDetail(updated);
        setSaveState('saved');
      }
    } catch {
      if (activeSubmissionIdRef.current === targetSubmissionId) {
        setSaveState('error');
        setSaveErrorMessage(
          'Не удалось сохранить оценку. Введённые данные сохранены — попробуйте ещё раз.',
        );
      }
    }
  };

  const { taskText, criteriaText } = splitDescriptionMarkdown(
    assignment.description_markdown,
  );
  const instructions = (
    <section
      aria-label="Условие и критерии"
      className="min-w-0 space-y-4 rounded-[18px] border bg-card p-6 lg:min-h-[min(600px,67vh)]"
    >
      <h2 className="text-[23px] font-bold">
        {criteriaText ? 'Критерии оценивания' : 'Задание'}
      </h2>
      <p className="whitespace-pre-wrap text-lg leading-10 -my-1">
        {criteriaText || taskText || 'Описание задания не указано.'}
      </p>
      {criteriaText && taskText && (
        <div className="space-y-4 border-t pt-4">
          <button
            type="button"
            className="w-full rounded-md bg-accent px-3 py-2.5 text-left text-[17px] font-semibold text-primary"
            aria-expanded={isDescriptionExpanded}
            onClick={() => setIsDescriptionExpanded((open) => !open)}
          >
            {isDescriptionExpanded
              ? 'Скрыть полное условие −'
              : 'Показать полное условие +'}
          </button>
          {isDescriptionExpanded && (
            <p className="whitespace-pre-wrap text-[17px]">{taskText}</p>
          )}
        </div>
      )}
    </section>
  );
  if (!selectedStudent) {
    return (
      <div className="grid gap-6 lg:grid-cols-2">
        {instructions}
        <section className="rounded-[18px] border bg-card p-6">
          <h2 className="text-xl font-bold">Пока нет работ</h2>
          <p>Здесь появятся студенты, которым назначено это задание.</p>
        </section>
      </div>
    );
  }

  const isNotSubmitted =
    selectedStudent.status === 'not_submitted' ||
    !selectedStudent.submission_id;

  const badge = getStatusBadge(selectedStudent.status);

  const filesToShow: Array<{
    id: string;
    name: string;
    sizeBytes: number | null;
  }> =
    submissionFiles.length > 0
      ? submissionFiles.map((f) => ({
          id: f.id,
          name: f.file_name ?? 'file',
          sizeBytes: f.size_bytes,
        }))
      : selectedStudent?.file
        ? [
            {
              id: selectedStudent.file.file_id,
              name: selectedStudent.file.file_name ?? 'file',
              sizeBytes: selectedStudent.file.size_bytes,
            },
          ]
        : [];

  const blocked =
    isNotSubmitted || saveState === 'saving' || isLoadingDetail || detailError;
  return (
    <div className="grid gap-6 lg:grid-cols-2 lg:items-start">
      {instructions}
      <div className="min-w-0 space-y-3">
        <section
          aria-label="Проверка работы"
          className="space-y-2 rounded-[18px] border bg-card px-6 py-3"
        >
          <div
            className="relative"
            ref={menuRef}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setIsStudentMenuOpen(false);
            }}
          >
            <span className="mb-1 block text-[15px] leading-5 text-muted-foreground">
              Студент
            </span>
            <button
              type="button"
              onClick={() => setIsStudentMenuOpen((open) => !open)}
              aria-expanded={isStudentMenuOpen}
              aria-haspopup="listbox"
              className="flex min-h-11 w-full items-center gap-2 rounded-md border border-input bg-white px-3 py-2 text-left text-lg font-semibold text-muted-foreground"
            >
              <span className="min-w-0 flex-1">
                {getStudentDisplayName(selectedStudent)} · {badge.label}
                {selectedStudent.submitted_at &&
                  ' · ' +
                    formatSubmittedAt(selectedStudent.submitted_at).replace(
                      'Сдано · ',
                      '',
                    )}
                {selectedStudent.is_late && (
                  <span className="text-destructive"> · С опозданием</span>
                )}
              </span>
              {isStudentMenuOpen ? (
                <ChevronUp size={16} />
              ) : (
                <ChevronDown size={16} />
              )}
            </button>
            {isStudentMenuOpen && (
              <ul
                role="listbox"
                aria-label="Список студентов"
                className="absolute left-0 z-20 mt-2 max-h-80 w-full overflow-y-auto rounded-[16px] border border-border bg-card p-2 shadow-lg"
              >
                {students.map((item) => {
                  const itemName = getStudentDisplayName(item);
                  const itemBadge = getStatusBadge(item.status);
                  const isActive = item.user_id === selectedUserId;

                  return (
                    <li
                      key={item.user_id}
                      role="option"
                      aria-selected={isActive}
                    >
                      <button
                        type="button"
                        onClick={() => handleSelectStudent(item)}
                        className={`flex w-full items-center justify-between gap-3 rounded-[12px] px-3 py-2.5 text-left transition-colors ${
                          isActive ? 'bg-accent' : 'hover:bg-accent/50'
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-background text-[11px] font-bold text-foreground">
                            {itemName.charAt(0)}
                          </span>
                          <span className="truncate text-sm font-semibold text-foreground">
                            {itemName}
                          </span>
                        </div>
                        <div className="flex shrink-0 items-center gap-1.5">
                          {item.score != null && (
                            <span className="text-xs font-bold text-foreground">
                              {item.score}/{assignment.max_score}
                            </span>
                          )}
                          <span
                            className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${itemBadge.className}`}
                          >
                            {itemBadge.label}
                          </span>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {isNotSubmitted ? (
            <p className="text-muted-foreground">Работа ещё не сдана</p>
          ) : (
            <>
              {filesToShow.map((file) => (
                <div className="space-y-1" key={file.id}>
                  <p>
                    {file.name}{' '}
                    <span className="text-sm text-muted-foreground">
                      {formatFileSize(file.sizeBytes)}
                    </span>
                  </p>
                  <Button
                    variant="outline"
                    type="button"
                    className="h-10 border-input bg-card text-primary shadow-none"
                    disabled={isDownloadingId === file.id}
                    onClick={() => handleDownload(file.id, file.name)}
                  >
                    {isDownloadingId === file.id
                      ? 'Скачивание…'
                      : 'Скачать файл'}
                  </Button>
                </div>
              ))}
              {downloadError && (
                <p role="alert" className="text-destructive">
                  {downloadError}
                </p>
              )}
              {detailError && (
                <p role="alert">
                  Не удалось загрузить работу.{' '}
                  <button
                    className="underline"
                    onClick={() => setRetry((n) => n + 1)}
                  >
                    Повторить
                  </button>
                </p>
              )}
              {isLoadingDetail && <p role="status">Загрузка работы…</p>}
            </>
          )}
          <label className="grid gap-1 text-sm">
            Балл (0–{maxAllowedScore})
            <Input
              type="number"
              inputMode="numeric"
              min={0}
              step={1}
              max={maxAllowedScore}
              className="h-10 bg-white"
              value={scoreInput}
              disabled={blocked}
              aria-invalid={!!scoreError}
              onChange={(event) => {
                setScoreInput(event.target.value);
                setScoreError(null);
                setSaveState('idle');
              }}
            />
          </label>
          {scoreError && (
            <p role="alert" className="text-sm text-destructive">
              {scoreError}
            </p>
          )}
          <Button
            className="h-10"
            type="button"
            disabled={blocked}
            onClick={handleSaveGrade}
          >
            {saveState === 'saving' ? 'Сохранение…' : 'Сохранить оценку'}
          </Button>
          {saveState === 'saved' && (
            <p role="status" className="text-sm text-success">
              Оценка сохранена.
            </p>
          )}
          {saveState === 'error' && (
            <p role="alert" className="text-sm text-destructive">
              {saveErrorMessage}{' '}
              <button
                type="button"
                className="underline"
                onClick={handleSaveGrade}
              >
                Повторить
              </button>
            </p>
          )}
        </section>
        <AssignmentComments
          teacher
          assignmentId={assignment.id}
          studentId={selectedStudent.user_id}
          studentName={getStudentDisplayName(selectedStudent)}
          answer={submissionDetail?.answer_text}
          feedback={submissionDetail?.feedback ?? selectedStudent.feedback}
        />
      </div>
    </div>
  );
}
