import { useState, type ComponentProps, type ReactNode } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

interface AuthFieldProps extends ComponentProps<'input'> {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  action?: ReactNode;
}

export function AuthField({
  id, label, error, hint, action, type = 'text', ...input
}: AuthFieldProps) {
  const [visible, setVisible] = useState(false);
  const isPassword = type === 'password';
  const Icon = visible ? EyeOff : Eye;

  return (
    <div className="min-w-0 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-1 text-sm">
        <label htmlFor={id} className="font-medium">{label}</label>
        {action}
      </div>
      <div className="relative">
        <Input
          {...input}
          required
          id={id}
          type={isPassword && visible ? 'text' : type}
          className={isPassword ? 'h-10 pr-11' : 'h-10'}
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
        <p
          id={id + '-message'}
          aria-live="polite"
          className={error ? 'text-xs text-destructive' : 'text-xs text-muted-foreground'}
        >
          {error || hint}
        </p>
      )}
    </div>
  );
}
