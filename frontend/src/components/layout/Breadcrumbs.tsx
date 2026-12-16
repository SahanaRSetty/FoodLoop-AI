import { ChevronRight } from "lucide-react";
import { Link, useLocation } from "react-router";

import { getBreadcrumbs } from "@/config/navigation";
import { cn } from "@/lib/utils";

export function Breadcrumbs() {
    const { pathname } = useLocation();
    const crumbs = getBreadcrumbs(pathname);

    return (
        <nav aria-label="Breadcrumb" className="min-w-0">
            <ol className="flex items-center gap-1.5 text-sm">
                {crumbs.map((crumb, index) => {
                    const isLast = index === crumbs.length - 1;
                    return (
                        // Only the current page shows on very small screens.
                        <li key={`${crumb.label}-${index}`} className={cn("flex min-w-0 items-center gap-1.5", !isLast && "hidden sm:flex")}>
                            {crumb.path && !isLast ? (
                                <Link to={crumb.path} className="truncate text-muted-foreground hover:text-foreground">
                                    {crumb.label}
                                </Link>
                            ) : (
                                <span
                                    className={cn("truncate", isLast ? "font-semibold text-foreground" : "text-muted-foreground")}
                                    aria-current={isLast ? "page" : undefined}
                                >
                                    {crumb.label}
                                </span>
                            )}
                            {!isLast && <ChevronRight className="hidden size-3.5 shrink-0 text-muted-foreground sm:block" aria-hidden="true" />}
                        </li>
                    );
                })}
            </ol>
        </nav>
    );
}