import { useLocation } from "react-router";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { findNavItem } from "@/config/navigation";
import { NotFoundPage } from "@/pages/shared/NotFoundPage";

/** Honest placeholder for sections that are planned but not built. Shows no data of any kind. */
export function PlaceholderPage() {
    const { pathname } = useLocation();
    const item = findNavItem(pathname);

    if (!item) return <NotFoundPage />;

    return (
        <PageContainer
            title={item.label}
            description="This section is planned but not built yet, so nothing is shown here."
        >
            <Card>
                <CardContent>
                    <EmptyState
                        icon={item.icon}
                        title="Not available yet"
                        description={item.description}
                        action={<Badge variant="outline">Planned: {item.phase}</Badge>}
                    />
                </CardContent>
            </Card>
        </PageContainer>
    );
}