import { Textarea } from '@/components/ui/textarea';
import { getInitials } from '@/features/assignment/utils';

export interface StudentCommentsCardProps {
  studentName: string;
  draftAnswerText: string;
  submittedAnswerText: string | null;
  feedback: string | null;
  isGraded: boolean;
  isDisabled: boolean;
  onDraftChange: (value: string) => void;
}

export function StudentCommentsCard({
  studentName,
  draftAnswerText,
  submittedAnswerText,
  feedback,
  isGraded,
  isDisabled,
  onDraftChange,
}: StudentCommentsCardProps) {
  const hasSubmittedAnswer = Boolean(submittedAnswerText?.trim());
  const hasFeedback = Boolean(feedback?.trim());
  const initials = getInitials(studentName || 'Студент');

  return (
    <section
      aria-label="Комментарии"
      className="rounded-[18px] border border-border bg-card p-6 space-y-4"
    >
      <h2 className="text-xl font-bold text-foreground">Комментарии</h2>

      {(hasSubmittedAnswer || hasFeedback) && (
        <div className="space-y-4">
          {hasSubmittedAnswer && (
            <div className="flex items-start gap-3">
              <span
                aria-hidden="true"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-bold text-secondary-foreground"
              >
                {initials}
              </span>
              <div className="min-w-0 space-y-0.5">
                <p className="text-sm font-bold text-foreground">
                  {studentName || 'Вы'}
                </p>
                <p className="whitespace-pre-line break-words text-sm font-medium text-foreground">
                  {submittedAnswerText}
                </p>
              </div>
            </div>
          )}

          {hasFeedback && (
            <div className="flex items-start gap-3">
              <span
                aria-hidden="true"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-bold text-secondary-foreground"
              >
                П
              </span>
              <div className="min-w-0 space-y-0.5">
                <p className="text-sm font-bold text-foreground">
                  Преподаватель
                </p>
                <p className="whitespace-pre-line break-words text-sm font-medium text-foreground">
                  {feedback}
                </p>
              </div>
            </div>
          )}
        </div>
      )}

      {!isGraded && (
        <div className="space-y-2">
          <Textarea
            value={draftAnswerText}
            onChange={(e) => onDraftChange(e.target.value)}
            disabled={isDisabled}
            placeholder="Добавьте комментарий к работе"
            rows={2}
            className="min-h-12 resize-none rounded-lg border-border bg-card text-sm text-foreground placeholder:text-muted-foreground"
          />
          <p className="text-xs font-medium text-muted-foreground">
            Комментарий отправляется вместе с файлом и виден только вам и преподавателю.
          </p>
        </div>
      )}

      {isGraded && !hasSubmittedAnswer && !hasFeedback && (
        <p className="text-sm font-medium text-muted-foreground">
          Комментариев нет.
        </p>
      )}
    </section>
  );
}
