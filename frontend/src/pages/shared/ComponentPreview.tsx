import { Info, Plus } from "lucide-react";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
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
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

const SHEET_SIDES: SheetSide[] = ["left", "right", "top", "bottom"];
const TOOLTIP_SIDES: SheetSide[] = ["top", "right", "bottom", "left"];

/** TEMPORARY: visual check of the design system. Removed in Group E. */
export function ComponentPreview() {
    return (
        <TooltipProvider delayDuration={200}>
            <div className="mx-auto max-w-3xl space-y-6 p-6">
                <div>
                    <h1 className="text-2xl">Design system preview</h1>
                    <p className="mt-1 text-sm text-muted-foreground">
                        Temporary page for checking the FoodLoop AI UI components.
                    </p>
                </div>

                <Card>
                    <CardHeader>
                        <CardTitle>Buttons</CardTitle>
                        <CardDescription>All variants and sizes.</CardDescription>
                    </CardHeader>
                    <CardContent className="flex flex-wrap items-center gap-3">
                        <Button>Primary</Button>
                        <Button variant="secondary">Secondary</Button>
                        <Button variant="outline">Outline</Button>
                        <Button variant="ghost">Ghost</Button>
                        <Button variant="destructive">Destructive</Button>
                        <Button variant="link">Link</Button>
                        <Button size="sm">Small</Button>
                        <Button size="lg">Large</Button>
                        <Button size="icon" aria-label="Add">
                            <Plus />
                        </Button>
                        <Button disabled>Disabled</Button>
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle>Badges</CardTitle>
                        <CardDescription>The simulation badge marks anything that is not a real booking.</CardDescription>
                    </CardHeader>
                    <CardContent className="flex flex-wrap items-center gap-2">
                        <Badge>Default</Badge>
                        <Badge variant="secondary">Secondary</Badge>
                        <Badge variant="outline">Outline</Badge>
                        <Badge variant="success">Success</Badge>
                        <Badge variant="warning">Warning</Badge>
                        <Badge variant="info">Info</Badge>
                        <Badge variant="destructive">Destructive</Badge>
                        <Badge variant="simulation">SIMULATION</Badge>
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle>Form controls</CardTitle>
                        <CardDescription>Label, input and the invalid state.</CardDescription>
                    </CardHeader>
                    <CardContent className="grid gap-4 sm:grid-cols-2">
                        <div className="grid gap-2">
                            <Label htmlFor="preview-name">Organisation name</Label>
                            <Input id="preview-name" placeholder="Enter a name" />
                        </div>
                        <div className="grid gap-2">
                            <Label htmlFor="preview-email">Email (invalid example)</Label>
                            <Input id="preview-email" type="email" defaultValue="not-an-email" aria-invalid="true" />
                        </div>
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle>Avatar, separator, skeleton</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-4">
                        <div className="flex items-center gap-3">
                            <Avatar>
                                <AvatarFallback>FL</AvatarFallback>
                            </Avatar>
                            <div className="text-sm">
                                <p className="font-medium">Initials fallback</p>
                                <p className="text-muted-foreground">Shown when there is no image.</p>
                            </div>
                        </div>
                        <Separator />
                        <div className="space-y-2">
                            <Skeleton className="h-4 w-1/2" />
                            <Skeleton className="h-4 w-3/4" />
                            <Skeleton className="h-20 w-full" />
                        </div>
                    </CardContent>
                    <CardFooter className="justify-between text-xs text-muted-foreground">
                        <span>Card footer</span>
                        <span>Separator and skeleton above</span>
                    </CardFooter>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle>Dialog</CardTitle>
                        <CardDescription>Centered modal with focus trap.</CardDescription>
                    </CardHeader>
                    <CardContent>
                        <Dialog>
                            <DialogTrigger asChild>
                                <Button variant="outline">Open dialog</Button>
                            </DialogTrigger>
                            <DialogContent>
                                <DialogHeader>
                                    <DialogTitle>Example dialog</DialogTitle>
                                    <DialogDescription>
                                        Focus stays inside this dialog. Press Escape or use a button to close it.
                                    </DialogDescription>
                                </DialogHeader>
                                <DialogFooter>
                                    <DialogClose asChild>
                                        <Button variant="outline">Cancel</Button>
                                    </DialogClose>
                                    <DialogClose asChild>
                                        <Button>Confirm</Button>
                                    </DialogClose>
                                </DialogFooter>
                            </DialogContent>
                        </Dialog>
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle>Tooltip</CardTitle>
                        <CardDescription>
                            Hover or Tab to a control. Tooltips open on keyboard focus too, and Escape closes them.
                        </CardDescription>
                    </CardHeader>
                    <CardContent className="flex flex-wrap items-center gap-3">
                        {TOOLTIP_SIDES.map((side) => (
                            <Tooltip key={side}>
                                <TooltipTrigger asChild>
                                    <Button variant="outline" size="sm">
                                        Tooltip {side}
                                    </Button>
                                </TooltipTrigger>
                                <TooltipContent side={side}>Appears on the {side}</TooltipContent>
                            </Tooltip>
                        ))}
                        <Tooltip>
                            <TooltipTrigger asChild>
                                <Button size="icon" variant="ghost" aria-label="More information">
                                    <Info />
                                </Button>
                            </TooltipTrigger>
                            <TooltipContent>Icon buttons need a tooltip and an aria-label</TooltipContent>
                        </Tooltip>
                    </CardContent>
                </Card>

                <Card>
                    <CardHeader>
                        <CardTitle>Sheet</CardTitle>
                        <CardDescription>Slide-over panel from any side. Also the base for the mobile menu.</CardDescription>
                    </CardHeader>
                    <CardContent className="flex flex-wrap gap-3">
                        {SHEET_SIDES.map((side) => (
                            <Sheet key={side}>
                                <SheetTrigger asChild>
                                    <Button variant="outline" className="capitalize">
                                        {side}
                                    </Button>
                                </SheetTrigger>
                                <SheetContent side={side}>
                                    <SheetHeader>
                                        <SheetTitle className="capitalize">{side} sheet</SheetTitle>
                                        <SheetDescription>
                                            This sheet slides in from the {side}. Focus is trapped inside; press Escape to close.
                                        </SheetDescription>
                                    </SheetHeader>
                                    <div className="px-5 text-sm text-muted-foreground">
                                        Sheet body content goes here.
                                    </div>
                                    <SheetFooter>
                                        <SheetClose asChild>
                                            <Button variant="outline">Close</Button>
                                        </SheetClose>
                                    </SheetFooter>
                                </SheetContent>
                            </Sheet>
                        ))}
                    </CardContent>
                </Card>
            </div>
        </TooltipProvider>
    );
}