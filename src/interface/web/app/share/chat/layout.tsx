import { pageMetadata } from "@/app/common/brand";
import type { Metadata } from "next";
import "../../globals.css";

export const metadata: Metadata = pageMetadata("Shared Conversation");

export default function ChildLayout({
    children,
}: Readonly<{
    children: React.ReactNode;
}>) {
    return (
        <>
            {children}
            <script
                dangerouslySetInnerHTML={{
                    __html: `window.EXCALIDRAW_ASSET_PATH = 'https://assets.khoj.dev/@excalidraw/excalidraw/dist/';`,
                }}
            />
        </>
    );
}
