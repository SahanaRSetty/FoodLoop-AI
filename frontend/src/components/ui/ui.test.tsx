import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button, type ButtonProps } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

type ButtonVariant = NonNullable<ButtonProps["variant"]>;
type ButtonSize = NonNullable<ButtonProps["size"]>;
type BadgeVariant = NonNullable<BadgeProps["variant"]>;

describe("Button", () => {
    it("defaults to type=button so it never submits a form by accident", async () => {
        const onSubmit = vi.fn();
        render(
            <form
                onSubmit={(event) => {
                    event.preventDefault();
                    onSubmit();
                }}
            >
                <Button>Plain</Button>
            </form>,
        );
        const button = screen.getByRole("button", { name: "Plain" });
        expect(button).toHaveAttribute("type", "button");
        await userEvent.setup().click(button);
        expect(onSubmit).not.toHaveBeenCalled();
    });

    it("submits a form when type=submit", async () => {
        const onSubmit = vi.fn();
        render(
            <form
                onSubmit={(event) => {
                    event.preventDefault();
                    onSubmit();
                }}
            >
                <Button type="submit">Send</Button>
            </form>,
        );
        await userEvent.setup().click(screen.getByRole("button", { name: "Send" }));
        expect(onSubmit).toHaveBeenCalledOnce();
    });

    const variants: Array<[ButtonVariant, string]> = [
        ["default", "bg-primary"],
        ["secondary", "bg-secondary"],
        ["outline", "border-input"],
        ["destructive", "bg-destructive"],
        ["link", "underline-offset-4"],
    ];
    it.each(variants)("applies the %s variant", (variant, className) => {
        render(<Button variant={variant}>Go</Button>);
        expect(screen.getByRole("button", { name: "Go" })).toHaveClass(className);
    });

    const sizes: Array<[ButtonSize, string]> = [
        ["sm", "h-8"],
        ["lg", "h-10"],
        ["icon", "size-9"],
    ];
    it.each(sizes)("applies the %s size", (size, className) => {
        render(<Button size={size}>Go</Button>);
        expect(screen.getByRole("button", { name: "Go" })).toHaveClass(className);
    });

    it("calls onClick by mouse and by keyboard", async () => {
        const user = userEvent.setup();
        const onClick = vi.fn();
        render(<Button onClick={onClick}>Press</Button>);
        const button = screen.getByRole("button", { name: "Press" });
        await user.click(button);
        button.focus();
        await user.keyboard("{Enter}");
        expect(onClick).toHaveBeenCalledTimes(2);
    });

    it("does not fire when disabled", async () => {
        const onClick = vi.fn();
        render(
            <Button disabled onClick={onClick}>
                Off
            </Button>,
        );
        const button = screen.getByRole("button", { name: "Off" });
        expect(button).toBeDisabled();
        await userEvent.setup().click(button);
        expect(onClick).not.toHaveBeenCalled();
    });

    it("renders the child element with asChild", () => {
        render(
            <Button asChild>
                <a href="/somewhere">Link button</a>
            </Button>,
        );
        const link = screen.getByRole("link", { name: "Link button" });
        expect(link).toHaveAttribute("href", "/somewhere");
        expect(link).toHaveAttribute("data-slot", "button");
        expect(link).not.toHaveAttribute("type");
    });
});

describe("Badge", () => {
    const variants: Array<[BadgeVariant, string]> = [
        ["default", "bg-primary"],
        ["success", "bg-success-soft"],
        ["warning", "bg-warning-soft"],
        ["info", "bg-info-soft"],
        ["destructive", "bg-destructive"],
        ["outline", "border-border"],
        ["simulation", "bg-simulation-soft"],
    ];
    it.each(variants)("applies the %s variant", (variant, className) => {
        render(<Badge variant={variant}>Label</Badge>);
        expect(screen.getByText("Label")).toHaveClass(className);
    });

    it("gives the simulation variant its amber border", () => {
        render(<Badge variant="simulation">SIMULATION</Badge>);
        expect(screen.getByText("SIMULATION")).toHaveClass("border-simulation-border", "text-simulation");
    });

    it("renders the child element with asChild", () => {
        render(
            <Badge asChild>
                <a href="/x">Tag</a>
            </Badge>,
        );
        expect(screen.getByRole("link", { name: "Tag" })).toHaveAttribute("data-slot", "badge");
    });
});

describe("Card", () => {
    it("renders every slot with its content", () => {
        const { container } = render(
            <Card>
                <CardHeader>
                    <CardTitle>Title</CardTitle>
                    <CardDescription>Description</CardDescription>
                </CardHeader>
                <CardContent>Body</CardContent>
                <CardFooter>Footer</CardFooter>
            </Card>,
        );
        for (const slot of ["card", "card-header", "card-title", "card-description", "card-content", "card-footer"]) {
            expect(container.querySelector(`[data-slot="${slot}"]`)).toBeInTheDocument();
        }
        expect(screen.getByText("Body")).toBeInTheDocument();
    });

    it("merges custom classes", () => {
        const { container } = render(<Card className="border-dashed">x</Card>);
        expect(container.querySelector('[data-slot="card"]')).toHaveClass("border-dashed", "rounded-xl");
    });
});

describe("Input", () => {
    it("accepts typing", async () => {
        render(<Input aria-label="Name" placeholder="Enter a name" />);
        const input = screen.getByRole("textbox", { name: "Name" });
        await userEvent.setup().type(input, "Green Kitchen");
        expect(input).toHaveValue("Green Kitchen");
    });

    it("can be disabled", async () => {
        render(<Input aria-label="Locked" disabled />);
        const input = screen.getByRole("textbox", { name: "Locked" });
        expect(input).toBeDisabled();
        await userEvent.setup().type(input, "x");
        expect(input).toHaveValue("");
    });

    it("exposes the invalid state to assistive technology", () => {
        render(<Input aria-label="Email" aria-invalid="true" />);
        expect(screen.getByRole("textbox", { name: "Email" })).toBeInvalid();
    });

    it("passes the type through", () => {
        render(<Input aria-label="Email" type="email" />);
        expect(screen.getByRole("textbox", { name: "Email" })).toHaveAttribute("type", "email");
    });
});