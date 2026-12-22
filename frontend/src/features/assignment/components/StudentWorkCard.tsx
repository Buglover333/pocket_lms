import { useRef } from 'react';
import { Button } from '@/components/ui/button';
import type {
  SubmissionFileResponse,
  SubmissionResponse,
} from '@/features/assignment/types';
import { formatFileSize, formatSubmittedAt } from '@/features/assignment/utils';

export type WorkViewState =
  | 'empty'
  | 'file_selected'
  | 'file_too_large'
  | 'uploading'
  | 'network_error'
  | 'submitted'
  | 'graded';

export interface StudentWorkCardProps {
  maxScore: number;
  submission: SubmissionResponse | null;
  submittedFiles: SubmissionFileResponse[];
  selectedFile: File | null;
  isFileTooLarge: boolean;
  isUploading: boolean;
  uploadProgress: number;
  submitError: string | null;
  isNetworkError: boolean;
  isDownloadingId: string | null;
  downloadError: string | null;
  onFileSelect: (file: File) => void;
  onSubmit: () => void;
  onDownload: (file: SubmissionFileResponse) => void;
}

export function StudentWorkCard({
  maxScore,
  submission,
  submittedFiles,
  selectedFile,
  isFileTooLarge,
  isUploading,
  uploadProgress,
  submitError,
  isNetworkError,
  isDownloadingId,
  downloadError,
  onFileSelect,
  onSubmit,
  onDownload,
}: StudentWorkCardProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  const isGraded = submission?.status === 'graded' || submission?.score != null;
  const hasSubmission = submission != null && !selectedFile;
  const primaryFile = submittedFiles[0] ?? null;

  let viewState: WorkViewState = 'empty';
  if (isUploading) {
    viewState = 'uploading';
  } else if (isNetworkError && selectedFile) {
    viewState = 'network_error';
  } else if (isFileTooLarge && selectedFile) {
    viewState = 'file_too_large';
  } else if (selectedFile) {
    viewState = 'file_selected';
  } else if (isGraded) {
    viewState = 'graded';
  } else if (hasSubmission) {
    viewState = 'submitted';
  }

  const openPicker = () => {
    inputRef.current?.click();
  };

  const handleInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      onFileSelect(file);
    }
    event.target.value = '';
  };

  const displayScore =
    submission?.score != null
      ? Number.isInteger(submission.score)
        ? submission.score
        : submission.score.toFixed(1).replace('.', ',')
      : null;

  return (
    <section
      aria-label="Ваша работа"
      className="rounded-[18px] border border-border bg-card p-6 space-y-[30px]"
    >
      <h2 className="text-[23px] font-bold text-foreground">Ваша работа</h2>

      <input
        ref={inputRef}
        type="file"
        className="hidden"
        onChange={handleInputChange}
        aria-label="Выбрать файл"
      />

      {viewState === 'empty' && (
        <div className="space-y-[30px]">
          <p className="text-base font-medium text-foreground">
            Один файл, до 25 МБ
          </p>
          <div className="flex flex-col items-start gap-[30px]">
            <Button
              type="button"
              variant="outline"
              className="h-10 bg-card border-input shadow-none font-semibold text-secondary-foreground"
              onClick={openPicker}
            >
              Выбрать файл
            </Button>
            <Button
              type="button"
              disabled
              className="h-10 bg-muted font-semibold text-muted-foreground opacity-100"
            >
              Сдать работу
            </Button>
          </div>
        </div>
      )}

      {viewState === 'file_selected' && selectedFile && (
        <div className="space-y-[30px]">
          <p className="text-base font-medium text-foreground">
            Один файл, до 25 МБ
          </p>
          <p className="break-words text-base font-bold text-foreground">
            {selectedFile.name} · {formatFileSize(selectedFile.size)}
          </p>
          {submitError && (
            <p role="alert" className="text-sm font-medium text-destructive">
              {submitError}
            </p>
          )}
          <div className="flex flex-col items-start gap-[30px]">
            <Button
              type="button"
              variant="outline"
              className="h-10 bg-card border-input shadow-none font-semibold text-secondary-foreground"
              onClick={openPicker}
            >
              Выбрать другой файл
            </Button>
            <Button
              type="button"
              className="h-10 font-semibold"
              onClick={onSubmit}
            >
              Сдать работу
            </Button>
          </div>
        </div>
      )}

      {viewState === 'file_too_large' && selectedFile && (
        <div className="space-y-[30px]">
          <p className="text-base font-medium text-foreground">
            Один файл, до 25 МБ
          </p>
          <p className="break-words text-base font-bold text-foreground">
            {selectedFile.name} · {formatFileSize(selectedFile.size)}
          </p>
          <p role="alert" className="text-sm font-medium text-destructive">
            Файл превышает лимит 25 МБ.
          </p>
          <div>
            <Button
              type="button"
              variant="outline"
              className="h-10 bg-card border-input shadow-none font-semibold text-secondary-foreground"
              onClick={openPicker}
            >
              Выбрать другой файл
            </Button>
          </div>
        </div>
      )}

      {viewState === 'uploading' && selectedFile && (
        <div className="space-y-4">
          <p className="text-base font-medium text-foreground">
            Один файл, до 25 МБ
          </p>
          <p className="break-words text-base font-bold text-foreground">
            {selectedFile.name} · {formatFileSize(selectedFile.size)}
          </p>
          <div
            className="h-2 w-full overflow-hidden rounded-full bg-accent"
            role="progressbar"
            aria-valuenow={uploadProgress}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Загрузка работы"
          >
            <div
              className="h-full rounded-full bg-secondary-foreground transition-[width] duration-200"
              style={{ width: `${Math.max(10, uploadProgress)}%` }}
            />
          </div>
          <p className="text-base font-medium text-foreground">
            Сохраняем работу... {uploadProgress} %
          </p>
        </div>
      )}

      {viewState === 'network_error' && selectedFile && (
        <div className="space-y-[30px]">
          <p className="text-base font-medium text-foreground">
            Один файл, до 25 МБ
          </p>
          <p className="break-words text-base font-bold text-foreground">
            {selectedFile.name} · {formatFileSize(selectedFile.size)}
          </p>
          <p role="alert" className="text-base font-medium text-foreground">
            {submitError ??
              'Связь прервалась. Файл сохранён для повторной отправки.'}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              className="h-10 font-semibold"
              onClick={onSubmit}
            >
              Повторить
            </Button>
            <Button
              type="button"
              variant="outline"
              className="h-10 bg-card border-input shadow-none font-semibold text-secondary-foreground"
              onClick={openPicker}
            >
              Выбрать другой файл
            </Button>
          </div>
        </div>
      )}

      {viewState === 'submitted' && submission && (
        <div className="space-y-[30px]">
          {primaryFile ? (
            <button
              type="button"
              onClick={() => onDownload(primaryFile)}
              disabled={isDownloadingId === primaryFile.id}
              className="break-words text-left text-base font-bold text-foreground underline-offset-4 hover:text-secondary-foreground hover:underline disabled:opacity-60"
            >
              {primaryFile.file_name ?? 'Прикреплённый файл'}
              {primaryFile.size_bytes != null
                ? ` · ${formatFileSize(primaryFile.size_bytes)}`
                : ''}
            </button>
          ) : (
            <p className="text-sm font-medium text-muted-foreground">
              Файл не найден
            </p>
          )}
          <p className="text-sm font-semibold text-success">
            {formatSubmittedAt(submission.submitted_at)}
            {submission.is_late ? ' (после срока)' : ''}
          </p>
          {downloadError && (
            <p role="alert" className="text-sm font-medium text-destructive">
              {downloadError}
            </p>
          )}
          {submitError && (
            <p role="alert" className="text-sm font-medium text-destructive">
              {submitError}
            </p>
          )}
          <div>
            <Button
              type="button"
              variant="outline"
              className="h-10 bg-card border-input shadow-none font-semibold text-secondary-foreground"
              onClick={openPicker}
            >
              Заменить файл
            </Button>
          </div>
        </div>
      )}

      {viewState === 'graded' && submission && (
        <div className="space-y-[30px]">
          {primaryFile ? (
            <button
              type="button"
              onClick={() => onDownload(primaryFile)}
              disabled={isDownloadingId === primaryFile.id}
              className="break-words text-left text-base font-bold text-foreground underline-offset-4 hover:text-secondary-foreground hover:underline disabled:opacity-60"
            >
              {primaryFile.file_name ?? 'Прикреплённый файл'}
              {primaryFile.size_bytes != null
                ? ` · ${formatFileSize(primaryFile.size_bytes)}`
                : ''}
            </button>
          ) : (
            <p className="text-sm font-medium text-muted-foreground">
              Файл не найден
            </p>
          )}
          <p className="text-sm font-semibold text-success">
            {formatSubmittedAt(submission.submitted_at)}
            {submission.is_late ? ' (после срока)' : ''}
          </p>
          {downloadError && (
            <p role="alert" className="text-sm font-medium text-destructive">
              {downloadError}
            </p>
          )}
          <div>
            <Button
              type="button"
              disabled
              className="h-10 bg-muted font-semibold text-muted-foreground opacity-100"
            >
              Заменить файл
            </Button>
          </div>
          <p className="text-base font-medium text-foreground">
            Работа уже оценена
          </p>
          {displayScore != null && (
            <p className="text-[23px] font-bold text-foreground">
              Оценка: {displayScore} / {maxScore}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
