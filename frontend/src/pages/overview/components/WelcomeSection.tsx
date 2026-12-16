import { Badge } from "@/components/ui/badge";
import { useSystemInfo } from "@/hooks/api/useSystemInfo";

function greetingFor(hour: number): string {
    if (hour < 12) return "Good morning";
    if (hour < 18) return "Good afternoon";
    return "Good evening";
}

export function WelcomeSection() {
    const info = useSystemInfo();
    const greeting = greetingFor(new Date().getHours());

    return (
        <header className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
                <p className="text-sm font-medium text-primary">{greeting}</p>
                {info.data && (
                    <Badge variant="outline" className="capitalize">
                        {info.data.environment} environment
                    </Badge>
                )}
            </div>
            <h1 className="text-3xl sm:text-4xl">Welcome to FoodLoop AI</h1>
            <p className="max-w-2xl text-muted-foreground">
                Intelligent surplus food redistribution, powered by coordinated AI agents.
            </p>
        </header>
    );
}