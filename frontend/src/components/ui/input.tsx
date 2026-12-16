import * as React from "react";

import { cn } from "@/lib/utils";

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
    return (
        <input
            type={type}
            data-slot="input"
            className={cn(
                "h-9 w-full min-w-0 rounded-md border border-input bg-card px-3 py-1 text-sm shadow-xs transition-colors",
                "placeholder:text-muted-foreground",
                "file:inline-flex file:h-7 file:border-0 file:bg-transparent file:text-sm file:font-medium",
                "focus-visible:border-ring",
                "disabled:cursor-not-allowed disabled:opacity-50",
                "aria-invalid:border-destructive",
                className,
            )}
            {...props}
        />
    );
}

export { Input };