import { pageMetadata } from "@/app/common/brand";
import type { Metadata } from "next";

import "../globals.css";

export const metadata: Metadata = pageMetadata("Knowledge Library");

export default function ChildLayout({
    children,
}: Readonly<{
    children: React.ReactNode;
}>) {
    return <>{children}</>;
}
