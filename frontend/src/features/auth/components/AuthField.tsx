import { useState, type ComponentProps } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

interface AuthFieldProps extends ComponentProps<'input'> {
  id: string;
  label: string;
  error?: string;
  hint?: string;
}

export function AuthField({
  id, label, error, hint, type = 'text', ...input
}: AuthFieldProps) {
  const [visible, setVisible] = useState(false);
  const isPassword = type === 'password';
  const Icon = visible ? EyeOff : Eye;

  return (
    <div className="min-w-0 space-y-1.5">
      <label htmlFor={id} className="block text-sm font-semibold">{label}</label>
      <div className="relative">
        <Input
          {...input}
          required
          id={id}
          type={isPassword && visible ? 'text' : type}
          className={isPassword ? 'h-10 bg-white pr-11 dark:bg-input/30' : 'h-10 bg-white dark:bg-input/30'}
          aria-invalid={Boolean(error)}
          aria-describedby={error || hint ? id + '-message' : undefined}
        />
        {isPassword && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="absolute top-0.5 right-0.5 text-muted-foreground"
            aria-label={`${visible ? 'Скрыть' : 'Показать'} ${label.toLowerCase()}`}
            onClick={() => setVisible(!visible)}
          >
            <Icon aria-hidden="true" />
          </Button>
        )}
      </div>
      {(error || hint) && (
        <div id={id + '-message'} className="space-y-1 text-xs" aria-live="polite">
          {hint && <p className="text-muted-foreground">{hint}</p>}
          {error && <p className="text-destructive">{error}</p>}
        </div>
      )}
    </div>
  );
}
