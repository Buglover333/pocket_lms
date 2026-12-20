import { useState } from 'react';
import { generatePath, Link } from 'react-router-dom';
import { ChevronRight, ClipboardList, FileText } from 'lucide-react';
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { ROUTES } from '@/shared/config/routes';
import {
  getAssignments,
  getMaterial,
  getMaterials,
  type Material,
} from './api';
import { CreateDialog } from './CreateDialog';
import { Resource } from './Resource';

const row =
  'flex w-full items-center gap-3 rounded-md p-3 text-left hover:bg-accent focus-visible:outline-ring';

function MaterialRow({ item }: { item: Material }) {
  return (
    <Dialog>
      <DialogTrigger className={row}>
        <FileText className="size-5 shrink-0 text-primary" aria-hidden />
        <span className="flex-1 font-semibold">{item.title}</span>
        <ChevronRight className="size-4 shrink-0" aria-hidden />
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
    <section
      aria-label={title}
      className="min-w-0 rounded-lg border bg-card p-5 sm:p-6"
    >
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-bold">{title}</h2>
        {owner && (
          <CreateDialog
            courseId={courseId}
            assignment={assignment}
            onCreated={() => setRevision((n) => n + 1)}
          />
        )}
      </div>
      {revision > 0 && (
        <p key={revision} role="status" className="mb-3 text-sm text-success">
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
              <ul className="divide-y">
                {items.map((item) => (
                  <li key={item.id}>
                    <Link
                      className={row}
                      to={generatePath(ROUTES.ASSIGNMENT, {
                        assignmentId: item.id,
                      })}
                    >
                      <ClipboardList
                        className="size-5 shrink-0 text-primary"
                        aria-hidden
                      />
                      <span className="grid flex-1 gap-1">
                        <span className="font-semibold">{item.title}</span>
                        <span className="text-sm text-muted-foreground">
                          {item.due_date
                            ? 'Сдать до ' +
                              new Date(item.due_date).toLocaleString('ru-RU', {
                                dateStyle: 'medium',
                                timeStyle: 'short',
                              })
                            : 'Без срока сдачи'}
                        </span>
                      </span>
                      <ChevronRight className="size-4 shrink-0" aria-hidden />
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
              <ul className="divide-y">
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
