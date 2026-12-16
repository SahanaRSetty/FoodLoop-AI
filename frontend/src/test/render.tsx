import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { createMemoryRouter, MemoryRouter, RouterProvider } from "react-router";

import { TooltipProvider } from "@/components/ui/tooltip";
import { appRoutes } from "@/routes/appRoutes";

/** Isolated client for tests. Never the production instance. */
export function createTestQueryClient(): QueryClient {
    return new QueryClient({
        defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } },
    });
}

interface RenderOptions {
    route?: string;
    queryClient?: QueryClient;
}

/** Render a single component with query, router and tooltip providers. */
export function renderWithProviders(ui: ReactElement, { route = "/", queryClient }: RenderOptions = {}) {
    const client = queryClient ?? createTestQueryClient();
    const result = render(
        <QueryClientProvider client={client}>
            <MemoryRouter initialEntries={[route]}>
                <TooltipProvider>{ui}</TooltipProvider>
            </MemoryRouter>
        </QueryClientProvider>,
    );
    return { ...result, queryClient: client };
}

/** Render the real route tree (shell included) in a memory router. */
export function renderApp(route = "/", queryClient?: QueryClient) {
    const client = queryClient ?? createTestQueryClient();
    const router = createMemoryRouter(appRoutes, { initialEntries: [route] });
    const result = render(
        <QueryClientProvider client={client}>
            <RouterProvider router={router} />
        </QueryClientProvider>,
    );
    return { ...result, router, queryClient: client };
}