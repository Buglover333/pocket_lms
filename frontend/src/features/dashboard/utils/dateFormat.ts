function isSameLocalCalendarDay(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

function formatLocalTime(date: Date): string {
  return new Intl.DateTimeFormat('ru-RU', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

function formatLocalDayMonth(date: Date, referenceDate: Date): string {
  const sameYear = date.getFullYear() === referenceDate.getFullYear();
  const formatted = new Intl.DateTimeFormat('ru-RU', {
    day: 'numeric',
    month: 'long',
    ...(sameYear ? {} : { year: 'numeric' }),
  }).format(date);
  return formatted.replace(/\s*г\.?$/, '');
}

export function formatDeadlineDate(
  isoDate: string,
  now: Date = new Date(),
): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) {
    return '';
  }

  const datePart = formatLocalDayMonth(date, now);
  const timePart = formatLocalTime(date);
  return `До ${datePart}, ${timePart}`;
}

export function formatSubmissionDate(
  isoDate: string,
  now: Date = new Date(),
): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) {
    return '';
  }

  const timePart = formatLocalTime(date);
  if (isSameLocalCalendarDay(date, now)) {
    return `Сегодня в ${timePart}`;
  }

  const yesterday = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate() - 1,
  );
  if (isSameLocalCalendarDay(date, yesterday)) {
    return `Вчера в ${timePart}`;
  }

  const datePart = formatLocalDayMonth(date, now);
  return `${datePart}, ${timePart}`;
}
