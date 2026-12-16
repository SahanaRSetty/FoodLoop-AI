import { Activity } from "lucide-react";
import { Link } from "react-router";

import { EmptyState } from "@/components/shared/EmptyState";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Section } from "@/pages/overview/components/Section";

export function RecentActivity() {
    return (
        <Section id="activity" title="Recent activity">
            <Card>
                <CardContent>
                    <EmptyState
                        icon={Activity}
                        title="No activity to show"
                        description="The backend has no activity or audit endpoint yet. Donations, matches and deliveries will appear here once those features exist."
                        action={
                            <Button asChild variant="outline" size="sm">
                                <Link to="/activity">Open Activity</Link>
                            </Button>
                        }
                    />
                </CardContent>
            </Card>
        </Section>
    );
}