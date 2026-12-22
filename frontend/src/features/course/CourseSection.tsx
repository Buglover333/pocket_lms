import { useState } from 'react';
import { generatePath, Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { formatAssignmentDeadline } from '@/features/assignment/utils';
import { ROUTES } from '@/shared/config/routes';
import {
  getAssignments,
  getMaterial,
  getMaterials,
  type Material,
  type Assignment,
} from './api';
import { CreateDialog } from './CreateDialog';
import { Resource } from './Resource';

const row =
  'flex w-full items-center gap-3 rounded-[18px] border bg-card px-5 py-3.5 text-left hover:border-primary focus-visible:outline-ring';

function progress(item: Assignment) {
  if (item.submitted_count != null) {
    const total = item.student_count == null ? '' : ' из ' + item.student_count;
    const pending = item.ungraded_count;
    const info = pending
      ? ' · Проверить: ' + pending
      : pending === 0 && item.submitted_count > 0
        ? ' · Все сданные работы проверены'
        : '';
    return 'Сдали: ' + item.submitted_count + total + info;
  }
  if (item.score != null)
    return 'Оценено · ' + item.score + '/' + item.max_score;
  switch (item.submission_status) {
    case 'not_submitted':
      return 'Не сдано';
    case 'draft':
      return 'Черновик';
    case 'submitted':
    case 'in_review':
      return 'Сдано · На проверке';
    case 'returned':
      return 'На доработке';
    case 'graded':
      return 'Оценено';
    default:
      return '';
  }
}

function materialSummary(item: Material) {
  const parts = new Set<string>();
  if (item.content_markdown?.trim()) parts.add('Текст');
  for (const file of item.files ?? []) {
    if (file.file_type === 'link') parts.add('Ссылка');
    else if (
      file.mime_type === 'application/pdf' ||
      file.file_name?.toLowerCase().endsWith('.pdf')
    )
      parts.add('Файл PDF');
    else parts.add('Файл');
  }
  return [...parts].join(' · ') || 'Открыть материал';
}

function MaterialRow({ item }: { item: Material }) {
  return (
    <Dialog>
      <DialogTrigger className={row}>
        <span className="grid gap-1">
          <span className="text-xl font-bold">{item.title}</span>
          <span className="flex items-center gap-3">
            {materialSummary(item)}
            <ArrowRight className="size-4" aria-hidden />
          </span>
        </span>
      </DialogTrigger>
      <DialogContent
        aria-describedby={undefined}
        className="max-h-[85dvh] overflow-y-auto wrap-anywhere sm:max-w-2xl"
      >
        <DialogTitle className="pr-8">{item.title}</DialogTitle>
        <Resource id={item.id} load={getMaterial} label="материал">
          {({ material, files }) => (
            <>
              {material.content_markdown && (
                <p className="whitespace-pre-wrap">
                  {material.content_markdown}
                </p>
              )}
              {!material.content_markdown && !files.length && (
                <p>В этом материале пока нет текста и файлов.</p>
              )}
              {files.map((file) =>
                /^https?:\/\//i.test(file.url) ? (
                  <a
                    key={file.id}
                    className="text-primary underline"
                    href={file.url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {file.file_name || file.url}
                  </a>
                ) : (
                  <span key={file.id}>
                    {file.file_name || 'Файл'} — ссылка недоступна
                  </span>
                ),
              )}
            </>
          )}
        </Resource>
      </DialogContent>
    </Dialog>
  );
}

interface Props {
  courseId: string;
  owner: boolean;
  assignment?: boolean;
}

export function CourseSection({ courseId, owner, assignment = false }: Props) {
  const [revision, setRevision] = useState(0);
  const title = assignment ? 'Задания' : 'Материалы';
  const empty = (
    <p className="py-12 text-center text-muted-foreground">
      {assignment ? 'Заданий пока нет.' : 'Материалов пока нет.'}
    </p>
  );
  return (
    <section aria-label={title} className="min-w-0">
      <div className="flex justify-end">
        {owner && (
          <CreateDialog
            courseId={courseId}
            assignment={assignment}
            onCreated={() => setRevision((n) => n + 1)}
          />
        )}
      </div>
      {revision > 0 && (
        <p role="status" className="mb-3 text-sm text-success">
          {assignment ? 'Задание создано' : 'Материал создан'}
        </p>
      )}
      {assignment ? (
        <Resource
          key={revision}
          id={courseId}
          load={getAssignments}
          label="задания"
        >
          {(items) =>
            items.length ? (
              <ul className={owner ? 'mt-4 grid gap-4' : 'grid gap-4'}>
                {items.map((item) => (
                  <li key={item.id}>
                    <Link
                      className={row}
                      to={generatePath(ROUTES.ASSIGNMENT, {
                        assignmentId: item.id,
                      })}
                    >
                      <span className="grid gap-1">
                        <span className="text-xl font-bold">{item.title}</span>
                        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                          <span className="font-semibold">
                            {progress(item)}
                          </span>
                          <span className="text-muted-foreground">
                            {formatAssignmentDeadline(item.due_date)}
                          </span>
                          <ArrowRight className="size-4" aria-hidden />
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              empty
            )
          }
        </Resource>
      ) : (
        <Resource
          key={revision}
          id={courseId}
          load={getMaterials}
          label="материалы"
        >
          {({ items }) =>
            items.length ? (
              <ul className={owner ? 'mt-4 grid gap-4' : 'grid gap-4'}>
                {items.map((item) => (
                  <li key={item.id}>
                    <MaterialRow item={item} />
                  </li>
                ))}
              </ul>
            ) : (
              empty
            )
          }
        </Resource>
      )}
    </section>
  );
}
