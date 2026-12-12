import { useId, useRef, useState, type FormEvent } from 'react';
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
import {
  MAX_INVITE_CODE_LENGTH,
  mapJoinCourseError,
} from '@/features/dashboard/api/dashboardApi';
import type { JoinCourseError } from '@/features/dashboard/api/types';

export interface JoinCourseDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmitCode: (rawCode: string) => Promise<void>;
  onOpenCourse: (courseId: string) => void;
}

export function JoinCourseDialog({
  open,
  onOpenChange,
  onSubmitCode,
  onOpenCourse,
}: JoinCourseDialogProps) {
  const codeId = useId();
  const hintId = useId();
  const errorId = useId();
  const codeInputRef = useRef<HTMLInputElement | null>(null);

  const [code, setCode] = useState('');
  const [error, setError] = useState<JoinCourseError | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const resetState = () => {
    setCode('');
    setError(null);
    setIsSubmitting(false);
  };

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

    const trimmed = code.trim();
    if (!trimmed) {
      setError({ message: 'Введите инвайт-код.' });
      codeInputRef.current?.focus();
      return;
    }

    if (trimmed.length > MAX_INVITE_CODE_LENGTH) {
      setError({ message: 'Код приглашения слишком длинный.' });
      codeInputRef.current?.focus();
      return;
    }

    setError(null);
    setIsSubmitting(true);

    try {
      await onSubmitCode(code);
      resetState();
      onOpenChange(false);
    } catch (err) {
      setError(mapJoinCourseError(err));
      codeInputRef.current?.focus();
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleOpenExistingCourse = (disciplineId: string) => {
    resetState();
    onOpenChange(false);
    onOpenCourse(disciplineId);
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        <form
          noValidate
          onSubmit={(event) => void handleSubmit(event)}
          className="space-y-5"
        >
          <DialogHeader>
            <DialogTitle>Вступить по коду</DialogTitle>
            <DialogDescription className="sr-only">
              Введите 8-символьный инвайт-код курса или персональный код
              приглашения.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-1.5">
            <label
              htmlFor={codeId}
              className="block text-sm font-medium text-foreground"
            >
              Инвайт-код
            </label>
            <Input
              ref={codeInputRef}
              id={codeId}
              name="invite_code"
              type="text"
              value={code}
              maxLength={MAX_INVITE_CODE_LENGTH}
              autoComplete="off"
              autoCorrect="off"
              autoCapitalize="characters"
              spellCheck={false}
              enterKeyHint="done"
              required
              disabled={isSubmitting}
              aria-invalid={error ? 'true' : 'false'}
              aria-describedby={error ? errorId : hintId}
              onChange={(event) => {
                setCode(event.target.value);
                if (error) {
                  setError(null);
                }
              }}
            />

            {error ? (
              <div className="space-y-2 pt-0.5">
                <p
                  id={errorId}
                  role="alert"
                  className="text-sm text-destructive"
                >
                  {error.message}
                </p>
                {error.alreadyMemberDisciplineId && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      handleOpenExistingCourse(error.alreadyMemberDisciplineId!)
                    }
                  >
                    Открыть курс
                  </Button>
                )}
              </div>
            ) : (
              <p id={hintId} className="text-sm text-muted-foreground">
                8 символов
              </p>
            )}
          </div>

          <DialogFooter>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? 'Вступление...' : 'Вступить'}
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
      </DialogContent>
    </Dialog>
  );
}
