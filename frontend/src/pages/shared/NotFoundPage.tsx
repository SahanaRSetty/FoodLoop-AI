import { SearchX } from "lucide-react";
import { Link, useLocation } from "react-router";

import { PageContainer } from "@/components/layout/PageContainer";
import { EmptyState } from "@/components/shared/EmptyState";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export function NotFoundPage() {
    const { pathname } = useLocation();

    return (
        <PageContainer title="Page not found">
            <Card>
                <CardContent>
                    <EmptyState
                        icon={SearchX}
                        title="This page does not exist"
                        description={`Nothing is available at ${pathname}. Check the address, or go back to the overview.`}
                        action={
                            <Button asChild>
                                <Link to="/">Back to overview</Link>
                            </Button>
                        }
                    />
                </CardContent>
            </Card>
        </PageContainer>
    );
}