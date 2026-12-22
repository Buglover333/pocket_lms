import { splitDescriptionMarkdown } from '@/features/assignment/utils';

export interface AssignmentDescriptionCardProps {
  descriptionMarkdown: string;
}

function renderParagraphs(text: string) {
  return text
    .split(/\n{2,}/)
    .map((block) => block.trim())
    .filter(Boolean)
    .map((block, idx) => (
      <p
        key={idx}
        className="whitespace-pre-line text-[17px] font-medium leading-[1.25] text-foreground"
      >
        {block}
      </p>
    ));
}

export function AssignmentDescriptionCard({
  descriptionMarkdown,
}: AssignmentDescriptionCardProps) {
  const { taskText, criteriaText } =
    splitDescriptionMarkdown(descriptionMarkdown);

  return (
    <section
      aria-label="Описание задания"
      className="rounded-[18px] border border-border bg-card p-6 space-y-8"
    >
      <div className="space-y-8">
        <h2 className="text-[23px] font-bold text-foreground">Задание</h2>
        {taskText ? (
          <div className="space-y-8">{renderParagraphs(taskText)}</div>
        ) : (
          <p className="text-base font-medium text-muted-foreground">
            Описание задания не указано.
          </p>
        )}
      </div>

      {criteriaText && (
        <div className="space-y-8">
          <h2 className="text-[23px] font-bold text-foreground">
            Критерии оценивания
          </h2>
          <div className="space-y-1">{renderParagraphs(criteriaText)}</div>
        </div>
      )}
    </section>
  );
}
