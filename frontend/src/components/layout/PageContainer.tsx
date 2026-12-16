import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface PageContainerProps {
    title: string;
    description?: string;
    /** Optional buttons shown beside the title. */
    actions?: ReactNode;
    children?: ReactNode;
    className?: string;
}

export function PageContainer({ title, description, actions, children, className }: PageContainerProps) {
    return (
        <div className={cn("mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8", className)}>
            <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0">
                    <h1 className="text-2xl sm:text-3xl">{title}</h1>
                    {description && <p className="mt-1.5 max-w-2xl text-sm text-muted-foreground">{description}</p>}
                </div>
                {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
            </header>
            {children}
        </div>
    );
}