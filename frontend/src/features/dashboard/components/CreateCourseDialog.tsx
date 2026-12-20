import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
} from 'react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { mapCreateCourseError } from '@/features/dashboard/api/dashboardApi';
import type { CourseCreatedResponse } from '@/features/dashboard/api/types';

export interface CreateCourseFormValues {
  title: string;
  description: string | null;
}

export interface CreateCourseDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmitCourse: (
    values: CreateCourseFormValues,
  ) => Promise<CourseCreatedResponse>;
  onOpenCourse: (courseId: string) => void;
}

async function copyTextToClipboard(
  text: string,
  container?: HTMLElement | null,
): Promise<boolean> {
  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fallback to legacy execCommand below when clipboard API is blocked.
    }
  }

  if (typeof document === 'undefined') {
    return false;
  }

  const host = container ?? document.body;
  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.position = 'fixed';
  textarea.style.opacity = '0';
  textarea.style.pointerEvents = 'none';
  host.appendChild(textarea);
  textarea.focus();
  textarea.select();

  try {
    return document.execCommand('copy');
  } catch {
    return false;
  } finally {
    host.removeChild(textarea);
  }
}

export function CreateCourseDialog({
  open,
  onOpenChange,
  onSubmitCourse,
  onOpenCourse,
}: CreateCourseDialogProps) {
  const titleId = useId();
  const titleErrorId = useId();
  const descriptionId = useId();

  const titleInputRef = useRef<HTMLInputElement | null>(null);
  const successContainerRef = useRef<HTMLDivElement | null>(null);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [titleError, setTitleError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [createdCourse, setCreatedCourse] =
    useState<CourseCreatedResponse | null>(null);
  const [isCopied, setIsCopied] = useState(false);
  const [copyError, setCopyError] = useState<string | null>(null);

  const clearCopyTimer = () => {
    if (copyTimerRef.current !== null) {
      clearTimeout(copyTimerRef.current);
      copyTimerRef.current = null;
    }
  };

  const resetState = () => {
    clearCopyTimer();
    setTitle('');
    setDescription('');
    setTitleError(null);
    setSubmitError(null);
    setIsSubmitting(false);
    setCreatedCourse(null);
    setIsCopied(false);
    setCopyError(null);
  };

  useEffect(() => {
    return () => {
      clearCopyTimer();
    };
  }, []);

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen && isSubmitting) {
      return;
    }
    if (!nextOpen) {
      resetState();
    }
    onOpenChange(nextOpen);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }

    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setTitleError('Введите название курса.');
      titleInputRef.current?.focus();
      return;
    }

    setTitleError(null);
    setSubmitError(null);
    setIsSubmitting(true);

    try {
      const trimmedDescription = description.trim();
      const created = await onSubmitCourse({
        title: trimmedTitle,
        description: trimmedDescription || null,
      });
      setCreatedCourse(created);
    } catch (error) {
      setSubmitError(mapCreateCourseError(error));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCopyCode = async () => {
    if (!createdCourse) {
      return;
    }
    setCopyError(null);
    const copied = await copyTextToClipboard(
      createdCourse.invite_code,
      successContainerRef.current,
    );
    if (!copied) {
      setCopyError('Не удалось скопировать код. Выделите и скопируйте его вручную.');
      return;
    }
    setIsCopied(true);
    clearCopyTimer();
    copyTimerRef.current = setTimeout(() => {
      setIsCopied(false);
      copyTimerRef.current = null;
    }, 2000);
  };

  const handleOpenCreatedCourse = () => {
    if (!createdCourse) {
      return;
    }
    const courseId = createdCourse.id;
    resetState();
    onOpenChange(false);
    onOpenCourse(courseId);
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg sm:p-8">
        {createdCourse ? (
          <div ref={successContainerRef} className="space-y-5">
            <DialogHeader>
              <DialogTitle>Курс создан</DialogTitle>
              <DialogDescription className="text-sm text-foreground">
                Вы преподаватель курса «{createdCourse.title}».
              </DialogDescription>
            </DialogHeader>

            <div className="space-y-1.5">
              <p className="text-sm text-muted-foreground">Инвайт-код курса</p>
              <p
                data-testid="created-invite-code"
                className="font-mono text-2xl font-bold text-foreground select-all"
              >
                {createdCourse.invite_code}
              </p>
              <span className="sr-only" aria-live="polite">
                {isCopied ? 'Инвайт-код скопирован в буфер обмена.' : ''}
              </span>
              {copyError && (
                <p role="alert" className="text-sm text-destructive">
                  {copyError}
                </p>
              )}
            </div>

            <DialogFooter>
              <Button type="button" onClick={handleOpenCreatedCourse}>
                Открыть курс
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => void handleCopyCode()}
              >
                {isCopied ? 'Скопировано' : 'Скопировать код'}
              </Button>
            </DialogFooter>
          </div>
        ) : (
          <form noValidate onSubmit={(e) => void handleSubmit(e)} className="space-y-5">
            <DialogHeader>
              <DialogTitle>Создать курс</DialogTitle>
              <DialogDescription className="sr-only">
                Заполните название и необязательное описание нового курса.
              </DialogDescription>
            </DialogHeader>

            {submitError && (
              <Alert variant="destructive">
                <AlertDescription>{submitError}</AlertDescription>
              </Alert>
            )}

            <div className="space-y-4">
              <div className="space-y-1.5">
                <label
                  htmlFor={titleId}
                  className="block text-sm font-medium text-foreground"
                >
                  Название курса
                </label>
                <Input
                  ref={titleInputRef}
                  id={titleId}
                  name="title"
                  type="text"
                  value={title}
                  maxLength={255}
                  autoComplete="off"
                  enterKeyHint="next"
                  required
                  disabled={isSubmitting}
                  aria-invalid={titleError ? 'true' : 'false'}
                  aria-describedby={titleError ? titleErrorId : undefined}
                  onChange={(event) => {
                    const nextValue = event.target.value;
                    setTitle(nextValue);
                    if (titleError && nextValue.trim().length > 0) {
                      setTitleError(null);
                    }
                  }}
                />
                {titleError && (
                  <p
                    id={titleErrorId}
                    role="alert"
                    className="text-sm text-destructive"
                  >
                    {titleError}
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor={descriptionId}
                  className="block text-sm font-medium text-foreground"
                >
                  Описание · необязательно
                </label>
                <Textarea
                  id={descriptionId}
                  name="description"
                  rows={3}
                  value={description}
                  disabled={isSubmitting}
                  onChange={(event) => setDescription(event.target.value)}
                />
              </div>
            </div>

            <DialogFooter>
              <Button type="submit" disabled={isSubmitting}>
                {isSubmitting ? 'Создание...' : 'Создать'}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={isSubmitting}
                onClick={() => handleOpenChange(false)}
              >
                Отмена
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
