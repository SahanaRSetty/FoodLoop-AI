import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

interface RouteErrorBoundaryState {
    hasError: boolean;
    message: string;
}

export class RouteErrorBoundary extends Component<
    { children: ReactNode },
    RouteErrorBoundaryState
> {
    state: RouteErrorBoundaryState = { hasError: false, message: "" };

    static getDerivedStateFromError(error: Error): RouteErrorBoundaryState {
        return {
            hasError: true,
            message: error.message || "Unexpected rendering error.",
        };
    }

    componentDidCatch(error: Error, info: ErrorInfo) {
        console.error("Route rendering error:", error, info.componentStack);
    }

    render() {
        if (this.state.hasError) {
            return (
                <div className="mx-auto max-w-lg p-6 text-sm space-y-3">
                    <h2 className="text-lg font-semibold">Unable to display this view</h2>
                    <p className="text-muted-foreground">{this.state.message}</p>
                    <Button
                        size="sm"
                        variant="outline"
                        onClick={() => this.setState({ hasError: false, message: "" })}
                    >
                        Retry
                    </Button>
                </div>
            );
        }
        return this.props.children;
    }
}
