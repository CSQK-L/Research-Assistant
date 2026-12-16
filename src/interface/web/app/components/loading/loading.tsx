import { BRAND } from "@/app/common/brand";
import { WorkspaceShell, WorkspaceHeader } from "@/app/components/workspace/WorkspaceShell";
import { SidebarProvider } from "@/components/ui/sidebar";
import { CircleNotch } from "@phosphor-icons/react";
import { AppSidebar } from "../appSidebar/appSidebar";
import { useIsMobileWidth } from "@/app/common/utils";

interface LoadingProps {
    className?: string;
    iconClassName?: string;
    message?: string;
}

export default function Loading(props: LoadingProps) {
    const isMobileWidth = useIsMobileWidth();

    return (
        // NOTE: We can display usage tips here for casual learning moments.
        <SidebarProvider>
            <AppSidebar conversationId={""} />
            <WorkspaceShell>
                <WorkspaceHeader title={BRAND.subtitle} mobile={isMobileWidth} />
            </WorkspaceShell>
            <div
                className={
                    props.className ||
                    "bg-background/80 text-primary flex items-center justify-center h-full w-full fixed top-0 left-0 z-50"
                }
            >
                <div
                    role="status"
                    className="flex items-center gap-2 rounded-lg border bg-card px-4 py-3 text-sm"
                >
                    {props.message || "Loading"}{" "}
                    <span>
                        <CircleNotch className="inline animate-spin h-5 w-5" />
                    </span>
                </div>
            </div>
        </SidebarProvider>
    );
}

export function InlineLoading(props: LoadingProps) {
    return (
        <button className={`${props.className}`}>
            <span>
                {props.message}{" "}
                <CircleNotch
                    className={`inline animate-spin ${props.iconClassName ? props.iconClassName : "h-5 w-5 mx-3"}`}
                />
            </span>
        </button>
    );
}
