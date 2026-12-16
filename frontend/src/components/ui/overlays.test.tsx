import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogClose,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from "@/components/ui/dialog";
import {
    Sheet,
    SheetClose,
    SheetContent,
    SheetDescription,
    SheetFooter,
    SheetHeader,
    SheetTitle,
    SheetTrigger,
    type SheetSide,
} from "@/components/ui/sheet";

function ExampleDialog({ hideCloseButton = false }: { hideCloseButton?: boolean }) {
    return (
        <Dialog>
            <DialogTrigger asChild>
                <Button>Open</Button>
            </DialogTrigger>
            <DialogContent hideCloseButton={hideCloseButton}>
                <DialogHeader>
                    <DialogTitle>Example dialog</DialogTitle>
                    <DialogDescription>Dialog description</DialogDescription>
                </DialogHeader>
                <DialogFooter>
                    <DialogClose asChild>
                        <Button variant="outline">Cancel</Button>
                    </DialogClose>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}

function ExampleSheet({ side, hideCloseButton = false }: { side?: SheetSide; hideCloseButton?: boolean }) {
    return (
        <Sheet>
            <SheetTrigger asChild>
                <Button>Open</Button>
            </SheetTrigger>
            <SheetContent side={side} hideCloseButton={hideCloseButton}>
                <SheetHeader>
                    <SheetTitle>Example sheet</SheetTitle>
                    <SheetDescription>Sheet description</SheetDescription>
                </SheetHeader>
                <SheetFooter>
                    <SheetClose asChild>
                        <Button variant="outline">Done</Button>
                    </SheetClose>
                </SheetFooter>
            </SheetContent>
        </Sheet>
    );
}

const dialogGone = () => waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

describe("Dialog", () => {
    it("opens with an accessible name and description", async () => {
        render(<ExampleDialog />);
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        await userEvent.setup().click(screen.getByRole("button", { name: "Open" }));
        const dialog = await screen.findByRole("dialog", { name: "Example dialog" });
        expect(dialog).toHaveAccessibleDescription("Dialog description");
    });

    it("closes with Escape and returns focus to the trigger", async () => {
        const user = userEvent.setup();
        render(<ExampleDialog />);
        const trigger = screen.getByRole("button", { name: "Open" });
        await user.click(trigger);
        await screen.findByRole("dialog");
        await user.keyboard("{Escape}");
        await dialogGone();
        await waitFor(() => expect(trigger).toHaveFocus());
    });

    it("closes with the corner close button", async () => {
        const user = userEvent.setup();
        render(<ExampleDialog />);
        await user.click(screen.getByRole("button", { name: "Open" }));
        await user.click(await screen.findByRole("button", { name: "Close" }));
        await dialogGone();
    });

    it("closes with a DialogClose button", async () => {
        const user = userEvent.setup();
        render(<ExampleDialog />);
        await user.click(screen.getByRole("button", { name: "Open" }));
        await user.click(await screen.findByRole("button", { name: "Cancel" }));
        await dialogGone();
    });

    it("can hide the corner close button", async () => {
        render(<ExampleDialog hideCloseButton />);
        await userEvent.setup().click(screen.getByRole("button", { name: "Open" }));
        await screen.findByRole("dialog");
        expect(screen.queryByRole("button", { name: "Close" })).not.toBeInTheDocument();
    });
});

describe("Sheet", () => {
    const sides: Array<[SheetSide, string[]]> = [
        ["left", ["inset-y-0", "left-0", "border-r"]],
        ["right", ["inset-y-0", "right-0", "border-l"]],
        ["top", ["inset-x-0", "top-0", "border-b"]],
        ["bottom", ["inset-x-0", "bottom-0", "border-t"]],
    ];

    it.each(sides)("opens from the %s side", async (side, classes) => {
        render(<ExampleSheet side={side} />);
        await userEvent.setup().click(screen.getByRole("button", { name: "Open" }));
        const sheet = await screen.findByRole("dialog", { name: "Example sheet" });
        expect(sheet).toHaveClass(...classes);
        expect(sheet).toHaveAccessibleDescription("Sheet description");
    });

    it("opens from the right by default", async () => {
        render(<ExampleSheet />);
        await userEvent.setup().click(screen.getByRole("button", { name: "Open" }));
        expect(await screen.findByRole("dialog")).toHaveClass("right-0");
    });

    it("closes with Escape, the close button and a SheetClose", async () => {
        const user = userEvent.setup();
        render(<ExampleSheet />);

        await user.click(screen.getByRole("button", { name: "Open" }));
        await screen.findByRole("dialog");
        await user.keyboard("{Escape}");
        await dialogGone();

        await user.click(screen.getByRole("button", { name: "Open" }));
        await user.click(await screen.findByRole("button", { name: "Close" }));
        await dialogGone();

        await user.click(screen.getByRole("button", { name: "Open" }));
        await user.click(await screen.findByRole("button", { name: "Done" }));
        await dialogGone();
    });

    it("can hide the corner close button", async () => {
        render(<ExampleSheet hideCloseButton />);
        await userEvent.setup().click(screen.getByRole("button", { name: "Open" }));
        await screen.findByRole("dialog");
        expect(screen.queryByRole("button", { name: "Close" })).not.toBeInTheDocument();
    });
});