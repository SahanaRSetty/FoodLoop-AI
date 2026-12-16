import { AgentOverviewGrid } from "@/pages/overview/components/AgentOverviewGrid";
import { ImpactOverview } from "@/pages/overview/components/ImpactOverview";
import { PlatformStatusGrid } from "@/pages/overview/components/PlatformStatusGrid";
import { QuickNavigation } from "@/pages/overview/components/QuickNavigation";
import { RecentActivity } from "@/pages/overview/components/RecentActivity";
import { WelcomeSection } from "@/pages/overview/components/WelcomeSection";
import { WorkflowOverview } from "@/pages/overview/components/WorkflowOverview";

/** Real data appears only for backend health, readiness and runtime mode. Everything else is labelled as planned. */
export function OverviewPage() {
    return (
        <div className="mx-auto w-full max-w-6xl space-y-10 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
            <WelcomeSection />
            <PlatformStatusGrid />
            <AgentOverviewGrid />
            <WorkflowOverview />
            <RecentActivity />
            <ImpactOverview />
            <QuickNavigation />
        </div>
    );
}