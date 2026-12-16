import { Toaster } from "@/components/ui/toaster";
import { pageMetadata } from "@/app/common/brand";
import type { Metadata } from "next";
import "../globals.css";

export const metadata: Metadata = pageMetadata("Research Agents");

export default function ChildLayout({
    children,
}: Readonly<{
    children: React.ReactNode;
}>) {
    return (
        <>
            {children}
            <Toaster />
        </>
    );
}
