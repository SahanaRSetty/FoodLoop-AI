import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
    "inline-flex w-fit shrink-0 items-center justify-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap [&_svg]:pointer-events-none [&_svg]:size-3",
    {
        variants: {
            variant: {
                default: "border-transparent bg-primary text-primary-foreground",
                secondary: "border-transparent bg-secondary text-secondary-foreground",
                outline: "border-border bg-transparent text-foreground",
                success: "border-transparent bg-success-soft text-success",
                warning: "border-transparent bg-warning-soft text-warning",
                info: "border-transparent bg-info-soft text-info",
                destructive: "border-transparent bg-destructive text-destructive-foreground",
                // Marks anything simulated so it can never be mistaken for a real booking.
                simulation: "border-simulation-border bg-simulation-soft text-simulation",
            },
        },
        defaultVariants: {
            variant: "default",
        },
    },
);

type BadgeProps = React.ComponentProps<"span"> &
    VariantProps<typeof badgeVariants> & {
        asChild?: boolean;
    };

function Badge({ className, variant, asChild = false, ...props }: BadgeProps) {
    const Comp = asChild ? Slot.Root : "span";
    return <Comp data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
export type { BadgeProps };