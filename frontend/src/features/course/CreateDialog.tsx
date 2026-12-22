import { useState, type FormEvent } from 'react';
import { Plus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { createAssignment, createMaterial } from './api';

interface Props {
  courseId: string;
  assignment: boolean;
  onCreated: () => void;
}

export function CreateDialog({ courseId, assignment, onCreated }: Props) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const action = assignment ? 'Создать задание' : 'Создать материал';

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name) ?? '').trim();
    const title = value('title');
    const description = value('description');
    const criteria = value('criteria');
    const due = value('due');
    if (!title || (assignment && !description)) {
      setError(!title ? 'Введите название.' : 'Добавьте описание задания.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const common = { discipline_id: courseId, title };
      if (assignment) {
        await createAssignment({
          ...common,
          description_markdown: criteria
            ? [description, '## Критерии оценивания', criteria].join('\n\n')
            : description,
          due_date: due ? new Date(due).toISOString() : null,
        });
      } else {
        await createMaterial({
          ...common,
          content_markdown: description || null,
        });
      }
      setOpen(false);
      onCreated();
    } catch {
      setError('Не удалось сохранить. Проверьте данные и повторите попытку.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!busy) {
          setOpen(next);
          setError('');
        }
      }}
    >
      <DialogTrigger asChild>
        <Button>
          <Plus aria-hidden />
          {action}
        </Button>
      </DialogTrigger>
      <DialogContent
        className="max-h-[90dvh] overflow-y-auto"
        showCloseButton={!busy}
      >
        <DialogHeader>
          <DialogTitle>{action}</DialogTitle>
          <DialogDescription>
            После создания{' '}
            {assignment ? 'задание будет доступно' : 'материал будет доступен'}{' '}
            участникам курса.
          </DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" onSubmit={submit}>
          <label className="grid gap-2 text-sm">
            Название
            <Input required name="title" maxLength={255} />
          </label>
          <label className="grid gap-2 text-sm">
            {assignment ? 'Описание задания' : 'Текст материала'}
            <Textarea name="description" rows={5} required={assignment} />
          </label>
          {assignment && (
            <label className="grid gap-2 text-sm">
              Критерии оценивания (необязательно)
              <Textarea
                name="criteria"
                rows={3}
                placeholder="Например, верные результаты — 60 баллов"
              />
            </label>
          )}
          {assignment && (
            <label className="grid gap-2 text-sm">
              Дедлайн (местное время, необязательно)
              <Input type="datetime-local" name="due" />
            </label>
          )}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button disabled={busy} type="submit">
              {busy ? 'Сохранение…' : 'Создать'}
            </Button>
            <Button
              disabled={busy}
              type="button"
              variant="outline"
              onClick={() => setOpen(false)}
            >
              Отмена
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
