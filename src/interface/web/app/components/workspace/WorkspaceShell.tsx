import type { ReactNode } from "react";
import Link from "next/link";

import { SidebarInset, SidebarTrigger } from "@/components/ui/sidebar";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import { KhojLogoType } from "../logo/khojLogo";

type RegionProps = { children?: ReactNode; className?: string };

// Keep the inset adjacent to the page's sidebar for its peer selectors.
export function WorkspaceShell({ children }: RegionProps) {
    return <SidebarInset className="min-w-0 bg-background">{children}</SidebarInset>;
}

export function WorkspaceHeader({
    title,
    mobile,
    children,
    className,
}: RegionProps & { title?: string; mobile?: boolean }) {
    return (
        <header
            className={cn(
                "flex h-16 min-w-0 shrink-0 items-center gap-2 border-b bg-card px-3 md:px-5",
                className,
            )}
        >
            <SidebarTrigger className="-ml-1" />
            <Separator orientation="vertical" className="mr-2 h-5" />
            {mobile && (
                <Link className="min-w-0 no-underline md:hidden" href="/">
                    <KhojLogoType className="max-w-full" />
                </Link>
            )}
            {title && (
                <h2
                    className={cn(
                        "truncate text-lg font-semibold tracking-tight",
                        mobile && "hidden md:block",
                    )}
                >
                    {title}
                </h2>
            )}
            {children}
        </header>
    );
}

export function WorkspaceContent({ children, className }: RegionProps) {
    return <div className={cn("min-h-0 min-w-0 w-full bg-background", className)}>{children}</div>;
}
