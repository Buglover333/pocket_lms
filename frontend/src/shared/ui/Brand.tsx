import symbol from '@/assets/iks-symbol.svg';
import wordmark from '@/assets/iks-wordmark.svg';

export function Brand() {
  return (
    <span className="inline-flex shrink-0 items-center gap-3">
      <img src={symbol} width={32} height={32} alt="" />
      <img src={wordmark} width={94} height={22} alt="Икс.Класс" />
    </span>
  );
}
