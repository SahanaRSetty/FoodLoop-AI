import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Merge conditional class names and resolve Tailwind conflicts.
 * Later classes win: cn("px-2", "px-4") -> "px-4".
 */
export function cn(...inputs: ClassValue[]): string {
    return twMerge(clsx(inputs));
}