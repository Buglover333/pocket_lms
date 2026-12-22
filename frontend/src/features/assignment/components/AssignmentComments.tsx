import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Loader2, Send } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { getInitials } from '../utils';
import {
  readComments,
  sendComment,
  threadPath,
  type Comment,
} from '../comments';

interface Props {
  assignmentId: string;
  studentId: string;
  studentName: string;
  teacher?: boolean;
  answer?: string | null;
  feedback?: string | null;
}

function Message({
  name,
  text,
  date,
}: {
  name: string;
  text: string;
  date?: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <span
        aria-hidden
        className="grid size-8 shrink-0 place-items-center rounded-full bg-accent text-xs font-semibold text-primary"
      >
        {getInitials(name)}
      </span>
      <div className="min-w-0 wrap-anywhere">
        <p className="font-bold">
          {name}
          {date && (
            <time
              dateTime={date}
              className="ml-2 text-xs font-medium text-muted-foreground"
            >
              {new Date(date).toLocaleString('ru-RU', {
                day: 'numeric',
                month: 'short',
                hour: '2-digit',
                minute: '2-digit',
              })}
            </time>
          )}
        </p>
        <p className="whitespace-pre-wrap">{text}</p>
      </div>
    </div>
  );
}

function combine(previous: Comment[], incoming: Comment[]) {
  const byId = new Map(previous.map((item) => [item.id, item]));
  for (const item of incoming) byId.set(item.id, item);
  return [...byId.values()].sort((a, b) => a.id - b.id);
}

// Remount for every conversation so delayed responses never cross students.
export function AssignmentComments(props: Props) {
  const path = threadPath(props.assignmentId, props.studentId);
  return <Thread key={path} path={path} {...props} />;
}

function Thread({
  path,
  teacher,
  studentName,
  answer,
  feedback,
}: Props & { path: string }) {
  const [items, setItems] = useState<Comment[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [more, setMore] = useState(false);
  const [olderError, setOlderError] = useState(false);
  const [olderBusy, setOlderBusy] = useState(false);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState(false);
  const [revision, setRevision] = useState(0);
  const retryId = useRef<string | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const oldest = useRef<number | undefined>(undefined);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const page = await readComments(path, signal);
        if (signal.aborted) return;
        if (oldest.current === undefined && page.length) {
          oldest.current = page[0].id;
          setMore(page.length === 50);
        }
        setItems((prev) => combine(prev, page));
        setLoadError(false);
      } catch {
        if (!signal.aborted) setLoadError(true);
      } finally {
        if (!signal.aborted) timer = setTimeout(refresh, 12000);
      }
    }
    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, revision]);

  useEffect(() => {
    if (log.current && follow.current)
      log.current.scrollTop = log.current.scrollHeight;
  }, [items]);

  async function older() {
    setOlderBusy(true);
    try {
      const page = await readComments(
        path,
        new AbortController().signal,
        oldest.current,
      );
      oldest.current = page[0]?.id ?? oldest.current;
      follow.current = false;
      setItems((prev) => combine(prev, page));
      setMore(page.length === 50);
      setOlderError(false);
    } catch {
      setOlderError(true);
    } finally {
      setOlderBusy(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.trim() || sending) return;
    setSending(true);
    setSendError(false);
    try {
      retryId.current ??= crypto.randomUUID();
      const sent = await sendComment(path, draft.trim(), retryId.current);
      follow.current = true;
      setItems((prev) => combine(prev, [sent]));
      setDraft('');
      retryId.current = null;
    } catch {
      setSendError(true);
    } finally {
      setSending(false);
    }
  }

  return (
    <section
      aria-label="Комментарии"
      className="min-w-0 space-y-3 rounded-[18px] border bg-card px-4 py-3.5"
    >
      <h2 className="text-xl font-bold">Комментарии</h2>
      {olderError && (
        <p role="alert" className="text-sm text-destructive">
          Не удалось загрузить предыдущие сообщения.
        </p>
      )}
      {more && (
        <button
          type="button"
          className="text-sm text-primary underline"
          disabled={olderBusy}
          onClick={older}
        >
          Показать предыдущие
        </button>
      )}
      {(answer || feedback || items.length > 0) && (
        <div
          ref={log}
          role="log"
          aria-label="Переписка по заданию"
          className="max-h-64 space-y-3 overflow-y-auto"
          onScroll={(e) => {
            const box = e.currentTarget;
            follow.current =
              box.scrollHeight - box.clientHeight - box.scrollTop < 24;
          }}
        >
          {answer && <Message name={studentName} text={answer} />}
          {feedback && <Message name="Преподаватель" text={feedback} />}
          {items.map((item) => (
            <Message
              key={item.id}
              name={item.first_name + ' ' + item.last_name}
              text={item.body}
              date={item.created_at}
            />
          ))}
        </div>
      )}
      {loadError && (
        <p role="alert" className="text-sm text-destructive">
          Не удалось загрузить переписку.{' '}
          <button
            type="button"
            className="underline"
            onClick={() => setRevision((n) => n + 1)}
          >
            Обновить
          </button>
        </p>
      )}
      <form className="flex items-center gap-2.5" onSubmit={submit}>
        <Textarea
          aria-label="Комментарий"
          placeholder="Добавьте комментарий"
          rows={1}
          maxLength={4000}
          className="min-h-11 max-h-36 resize-none bg-white text-base md:text-base"
          value={draft}
          disabled={sending}
          onChange={(event) => {
            setDraft(event.target.value);
            retryId.current = null;
            setSendError(false);
          }}
          onKeyDown={(event) => {
            if (
              event.key === 'Enter' &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <Button
          type="submit"
          size="icon"
          aria-label="Отправить комментарий"
          disabled={!draft.trim() || sending}
          className="size-10 shrink-0 rounded-full bg-[var(--link)] text-white hover:bg-[var(--link)] hover:brightness-90 disabled:opacity-100"
        >
          {sending ? (
            <Loader2 className="animate-spin" />
          ) : (
            <Send
              className="size-6 fill-white stroke-[var(--link)] stroke-[1.2]"
              aria-hidden
            />
          )}
        </Button>
      </form>
      {sendError && (
        <p role="alert" className="text-sm text-destructive">
          Не удалось отправить. Текст сохранён, повторите отправку.
        </p>
      )}
      <p className="text-sm text-muted-foreground">
        {teacher
          ? 'Комментарии видны только студенту и преподавателям курса.'
          : 'Комментарии видны только вам и преподавателям курса.'}
      </p>
    </section>
  );
}
