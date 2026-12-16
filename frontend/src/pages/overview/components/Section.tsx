import type { ReactNode } from "react";

interface SectionProps {
    id: string;
    title: string;
    description?: string;
    actions?: ReactNode;
    children: ReactNode;
}

export function Section({ id, title, description, actions, children }: SectionProps) {
    return (
        <section aria-labelledby={`${id}-heading`} className="space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
                <div className="min-w-0">
                    <h2 id={`${id}-heading`} className="text-lg">
                        {title}
                    </h2>
                    {description && <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{description}</p>}
                </div>
                {actions}
            </div>
            {children}
        </section>
    );
}