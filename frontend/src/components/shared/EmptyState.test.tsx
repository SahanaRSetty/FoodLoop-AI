import { render, screen } from "@testing-library/react";
import { Bell } from "lucide-react";
import { describe, expect, it } from "vitest";

import { EmptyState } from "@/components/shared/EmptyState";

describe("EmptyState", () => {
    it("renders the title, description and action", () => {
        render(<EmptyState icon={Bell} title="Nothing here" description="Explanation" action={<button>Do it</button>} />);
        expect(screen.getByText("Nothing here")).toBeInTheDocument();
        expect(screen.getByText("Explanation")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Do it" })).toBeInTheDocument();
    });

    it("omits the description when none is given", () => {
        const { container } = render(<EmptyState icon={Bell} title="Only a title" />);
        expect(container.querySelectorAll("p")).toHaveLength(1);
    });

    it("hides the decorative icon from assistive technology", () => {
        const { container } = render(<EmptyState icon={Bell} title="Title" />);
        expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    });

    it("uses tighter spacing when compact", () => {
        const { container } = render(<EmptyState icon={Bell} title="Title" compact />);
        expect(container.firstChild).toHaveClass("py-6");
        expect(container.firstChild).not.toHaveClass("py-12");
    });
});