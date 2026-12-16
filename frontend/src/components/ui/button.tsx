import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
    "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
    {
        variants: {
            variant: {
                default: "bg-primary text-primary-foreground shadow-xs hover:bg-primary/90",
                secondary: "bg-secondary text-secondary-foreground hover:bg-secondary/70",
                outline:
                    "border border-input bg-card text-foreground shadow-xs hover:bg-accent hover:text-accent-foreground",
                ghost: "text-foreground hover:bg-accent hover:text-accent-foreground",
                destructive: "bg-destructive text-destructive-foreground shadow-xs hover:bg-destructive/90",
                link: "text-primary underline-offset-4 hover:underline",
            },
            size: {
                default: "h-9 px-4 py-2",
                sm: "h-8 gap-1.5 px-3 text-[13px]",
                lg: "h-10 px-6",
                icon: "size-9",
            },
        },
        defaultVariants: {
            variant: "default",
            size: "default",
        },
    },
);

type ButtonProps = React.ComponentProps<"button"> &
    VariantProps<typeof buttonVariants> & {
        /** Render the child element (for example a router Link) instead of a <button>. */
        asChild?: boolean;
    };

function Button({ className, variant, size, asChild = false, type, ...props }: ButtonProps) {
    const Comp = asChild ? Slot.Root : "button";
    return (
        <Comp
            data-slot="button"
            // Default to type="button" so buttons inside forms don't submit by accident.
            type={asChild ? type : (type ?? "button")}
            className={cn(buttonVariants({ variant, size }), className)}
            {...props}
        />
    );
}

export { Button, buttonVariants };
export type { ButtonProps };