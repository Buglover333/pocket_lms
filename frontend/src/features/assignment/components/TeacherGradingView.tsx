import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  FileText,
  Loader2,
  User,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import {
  downloadSubmissionFile,
  getSubmissionData,
  gradeSubmission,
} from '@/features/assignment/api';
import { AssignmentDescriptionCard } from '@/features/assignment/components/AssignmentDescriptionCard';
import type {
  AssignmentResponse,
  AssignmentStudentSubmissionItem,
  SubmissionFileResponse,
  SubmissionResponse,
} from '@/features/assignment/types';
import {
  formatFileSize,
  formatSubmittedAt,
  getInitials,
} from '@/features/assignment/utils';

export interface TeacherGradingViewProps {
  assignment: AssignmentResponse;
  students: AssignmentStudentSubmissionItem[];
  onStudentUpdated: (updated: AssignmentStudentSubmissionItem) => void;
}

function getStudentDisplayName(item: AssignmentStudentSubmissionItem): string {
  const parts = [item.last_name, item.first_name].filter(Boolean);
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
  const [selectedUserId, setSelectedUserId] = useState<string | null>(
    () => students[0]?.user_id ?? null,
  );
  const [isStudentMenuOpen, setIsStudentMenuOpen] = useState(false);
  const [isDescriptionExpanded, setIsDescriptionExpanded] = useState(false);

  const [submissionDetail, setSubmissionDetail] =
    useState<SubmissionResponse | null>(null);
  const [submissionFiles, setSubmissionFiles] = useState<
    SubmissionFileResponse[]
  >([]);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);

  const [scoreInput, setScoreInput] = useState(() =>
    students[0]?.score != null ? String(students[0].score) : '',
  );
  const [feedbackInput, setFeedbackInput] = useState(
    () => students[0]?.feedback ?? '',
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
      if (
        menuRef.current &&
        !menuRef.current.contains(event.target as Node)
      ) {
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
        setFeedbackInput(detail.submission.feedback ?? '');
      } catch {
        if (controller.signal.aborted) return;
        setSubmissionDetail(null);
        setSubmissionFiles([]);
      } finally {
        if (!controller.signal.aborted) {
          setIsLoadingDetail(false);
        }
      }
    })();

    return () => controller.abort();
  }, [selectedSubmissionId]);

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
    setScoreError(null);
    setSaveState('idle');
    setSaveErrorMessage(null);
    setDownloadError(null);
    setSubmissionDetail(null);
    setSubmissionFiles([]);
    setIsLoadingDetail(false);
    setScoreInput(item.score != null ? String(item.score) : '');
    setFeedbackInput(item.feedback ?? '');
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
      // Always send current feedback so backend never wipes existing comment.
      const feedbackValue = feedbackInput.trim() === '' ? null : feedbackInput;
      const updated = await gradeSubmission(targetSubmissionId, {
        score: parsed,
        feedback: feedbackValue,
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

  if (students.length === 0) {
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            variant="outline"
            onClick={() => setIsDescriptionExpanded((v) => !v)}
            aria-expanded={isDescriptionExpanded}
          >
            {isDescriptionExpanded
              ? 'Скрыть полное условие −'
              : 'Показать полное условие +'}
          </Button>
        </div>

        {isDescriptionExpanded && (
          <AssignmentDescriptionCard
            descriptionMarkdown={assignment.description_markdown}
          />
        )}

        <section
          aria-label="Нет работ"
          className="rounded-[18px] border border-border bg-card p-6 text-center space-y-2"
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-accent text-accent-foreground">
            <FileText className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="text-xl font-bold text-foreground">Пока нет работ</h2>
          <p className="text-sm font-medium text-muted-foreground">
            На курсе пока нет активных студентов или сданных работ по этому заданию.
          </p>
        </section>
      </div>
    );
  }

  const isNotSubmitted =
    !selectedStudent ||
    selectedStudent.status === 'not_submitted' ||
    !selectedStudent.submission_id;

  const badge = selectedStudent
    ? getStatusBadge(selectedStudent.status)
    : getStatusBadge('not_submitted');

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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="relative" ref={menuRef}>
          <button
            type="button"
            onClick={() => setIsStudentMenuOpen((open) => !open)}
            aria-expanded={isStudentMenuOpen}
            aria-haspopup="listbox"
            className="flex min-w-[280px] max-w-full items-center justify-between gap-3 rounded-[14px] border border-border bg-card px-4 py-3 text-left transition-colors hover:bg-accent/50"
          >
            <div className="flex items-center gap-3 min-w-0">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-bold text-accent-foreground">
                {selectedStudent
                  ? getInitials(getStudentDisplayName(selectedStudent))
                  : 'С'}
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-bold text-foreground">
                  {selectedStudent
                    ? getStudentDisplayName(selectedStudent)
                    : 'Выберите студента'}
                </p>
                <div className="mt-0.5 flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${badge.className}`}
                  >
                    {badge.label}
                  </span>
                  {selectedStudent?.is_late && (
                    <span className="inline-flex items-center rounded-full border border-destructive/20 bg-destructive/10 px-2 py-0.5 text-[11px] font-semibold text-destructive">
                      С опозданием
                    </span>
                  )}
                </div>
              </div>
            </div>
            {isStudentMenuOpen ? (
              <ChevronUp className="h-4 w-4 shrink-0 text-muted-foreground" />
            ) : (
              <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground" />
            )}
          </button>

          {isStudentMenuOpen && (
            <ul
              role="listbox"
              aria-label="Список студентов"
              className="absolute left-0 z-20 mt-2 max-h-80 w-[340px] max-w-[90vw] overflow-y-auto rounded-[16px] border border-border bg-card p-2 shadow-lg"
            >
              {students.map((item) => {
                const itemName = getStudentDisplayName(item);
                const itemBadge = getStatusBadge(item.status);
                const isActive = item.user_id === selectedUserId;

                return (
                  <li key={item.user_id} role="option" aria-selected={isActive}>
                    <button
                      type="button"
                      onClick={() => handleSelectStudent(item)}
                      className={`flex w-full items-center justify-between gap-3 rounded-[12px] px-3 py-2.5 text-left transition-colors ${
                        isActive ? 'bg-accent' : 'hover:bg-accent/50'
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-background text-[11px] font-bold text-foreground">
                          {getInitials(itemName)}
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

        <Button
          type="button"
          variant="outline"
          onClick={() => setIsDescriptionExpanded((v) => !v)}
          aria-expanded={isDescriptionExpanded}
        >
          {isDescriptionExpanded
            ? 'Скрыть полное условие −'
            : 'Показать полное условие +'}
        </Button>
      </div>

      {isDescriptionExpanded && (
        <AssignmentDescriptionCard
          descriptionMarkdown={assignment.description_markdown}
        />
      )}

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1.45fr)_minmax(340px,1fr)]">
        {/* Left column: student work */}
        <section
          aria-label="Работа студента"
          className="rounded-[18px] border border-border bg-card p-6 space-y-6"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-bold text-foreground">
                Работа студента
              </h2>
              {selectedStudent?.submitted_at && (
                <p className="mt-1 text-sm font-medium text-muted-foreground">
                  {formatSubmittedAt(selectedStudent.submitted_at)}
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${badge.className}`}
              >
                {badge.label}
              </span>
              {selectedStudent?.is_late && (
                <span className="inline-flex items-center rounded-full border border-destructive/20 bg-destructive/10 px-3 py-1 text-xs font-semibold text-destructive">
                  С опозданием
                </span>
              )}
            </div>
          </div>

          {isNotSubmitted ? (
            <div className="rounded-[14px] border border-dashed border-border p-8 text-center space-y-2">
              <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-accent text-accent-foreground">
                <User className="h-5 w-5" aria-hidden="true" />
              </div>
              <p className="text-base font-bold text-foreground">
                Работа ещё не сдана
              </p>
              <p className="text-sm font-medium text-muted-foreground">
                Студент ещё не отправил ответ по этому заданию. Оценивание станет доступно после сдачи.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {isLoadingDetail && (
                <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Загрузка деталей сдачи...
                </div>
              )}

              {/* Attached files */}
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-foreground">
                  Прикреплённые файлы
                </h3>
                {filesToShow.length > 0 ? (
                  <div className="space-y-2">
                    {filesToShow.map((file) => (
                      <div
                        key={file.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-border bg-background p-4"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <FileText
                            className="h-5 w-5 shrink-0 text-secondary-foreground"
                            aria-hidden="true"
                          />
                          <div className="min-w-0">
                            <p className="truncate text-sm font-bold text-foreground">
                              {file.name}
                            </p>
                            {file.sizeBytes != null && (
                              <p className="text-xs font-medium text-muted-foreground">
                                {formatFileSize(file.sizeBytes)}
                              </p>
                            )}
                          </div>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={isDownloadingId === file.id}
                          onClick={() => handleDownload(file.id, file.name)}
                        >
                          {isDownloadingId === file.id ? (
                            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                          ) : (
                            <Download className="mr-2 h-4 w-4" />
                          )}
                          Скачать
                        </Button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm font-medium text-muted-foreground">
                    Файлы не прикреплены.
                  </p>
                )}
                {downloadError && (
                  <p className="text-sm font-medium text-destructive">
                    {downloadError}
                  </p>
                )}
              </div>

              {/* Student answer_text read-only block */}
              <div className="space-y-2">
                <h3 className="text-sm font-bold text-foreground">
                  Ответ студента
                </h3>
                <div className="rounded-[14px] border border-border bg-background p-4">
                  {submissionDetail?.answer_text ? (
                    <p className="whitespace-pre-line text-sm font-medium text-foreground">
                      {submissionDetail.answer_text}
                    </p>
                  ) : (
                    <p className="text-sm font-medium text-muted-foreground">
                      Студент не оставил текстового ответа.
                    </p>
                  )}
                </div>
              </div>

              {/* Saved teacher feedback read-only block */}
              {selectedStudent?.feedback && (
                <div className="space-y-2">
                  <h3 className="text-sm font-bold text-foreground">
                    Сохранённый комментарий преподавателя
                  </h3>
                  <div className="rounded-[14px] border border-border bg-accent/40 p-4">
                    <p className="whitespace-pre-line text-sm font-medium text-foreground">
                      {selectedStudent.feedback}
                    </p>
                  </div>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Right column: grading form */}
        <section
          aria-label="Оценка работы"
          className="rounded-[18px] border border-border bg-card p-6 space-y-5"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xl font-bold text-foreground">Оценка</h2>
            <span className="text-sm font-semibold text-muted-foreground">
              из {assignment.max_score}
            </span>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="teacher-score-input"
              className="block text-sm font-semibold text-foreground"
            >
              Балл (0–{maxAllowedScore})
            </label>
            <Input
              id="teacher-score-input"
              type="number"
              inputMode="decimal"
              min={0}
              max={maxAllowedScore}
              step="1"
              value={scoreInput}
              disabled={isNotSubmitted || saveState === 'saving'}
              onChange={(e) => {
                setScoreInput(e.target.value);
                if (scoreError) setScoreError(null);
                if (saveState === 'saved' || saveState === 'error') {
                  setSaveState('idle');
                }
              }}
              placeholder={`0–${maxAllowedScore}`}
              aria-invalid={Boolean(scoreError)}
            />
            {scoreError && (
              <p
                role="alert"
                className="flex items-center gap-1.5 text-sm font-medium text-destructive"
              >
                <AlertCircle className="h-4 w-4 shrink-0" />
                {scoreError}
              </p>
            )}
          </div>

          <div className="space-y-2">
            <label
              htmlFor="teacher-feedback-input"
              className="block text-sm font-semibold text-foreground"
            >
              Комментарий к оценке
            </label>
            <Textarea
              id="teacher-feedback-input"
              rows={4}
              value={feedbackInput}
              disabled={isNotSubmitted || saveState === 'saving'}
              onChange={(e) => {
                setFeedbackInput(e.target.value);
                if (saveState === 'saved' || saveState === 'error') {
                  setSaveState('idle');
                }
              }}
              placeholder="Напишите рецензию или комментарий для студента"
            />
          </div>

          {saveState === 'saved' && (
            <div
              role="status"
              className="flex items-center gap-2 rounded-[12px] border border-success/20 bg-success/10 px-3.5 py-2.5 text-sm font-semibold text-success"
            >
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              Оценка и комментарий сохранены.
            </div>
          )}

          {saveState === 'error' && (
            <div
              role="alert"
              className="space-y-2 rounded-[12px] border border-destructive/20 bg-destructive/10 px-3.5 py-2.5 text-sm font-medium text-destructive"
            >
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{saveErrorMessage}</span>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleSaveGrade}
              >
                Повторить
              </Button>
            </div>
          )}

          <Button
            type="button"
            className="w-full"
            disabled={isNotSubmitted || saveState === 'saving'}
            onClick={handleSaveGrade}
          >
            {saveState === 'saving' ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Сохранение...
              </>
            ) : (
              'Сохранить оценку'
            )}
          </Button>
        </section>
      </div>
    </div>
  );
}
