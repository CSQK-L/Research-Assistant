import { workspaceDestination } from "../workspace/navigation";
import {
    Sidebar,
    SidebarContent,
    SidebarFooter,
    SidebarGroup,
    SidebarGroupContent,
    SidebarHeader,
    SidebarMenu,
    SidebarMenuButton,
    SidebarMenuItem,
    SidebarRail,
} from "@/components/ui/sidebar";
import {
    KhojAgentLogo,
    KhojAutomationLogo,
    KhojLogo,
    KhojLogoType,
    KhojSearchLogo,
} from "../logo/khojLogo";
import { Plus, Gear, HouseSimple } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import AllConversations from "../allConversations/allConversations";
import FooterMenu from "../navMenu/navMenu";
import { useSidebar } from "@/components/ui/sidebar";
import { useIsDarkMode, useIsMobileWidth } from "@/app/common/utils";
import { UserPlusIcon } from "lucide-react";
import { useAuthenticatedData, UserProfile } from "@/app/common/auth";
import LoginPrompt from "../loginPrompt/loginPrompt";
import { usePathname } from "next/navigation";
import Link from "next/link";

async function openChat(userData: UserProfile | null | undefined) {
    const unauthenticatedRedirectUrl = `/login?redirect=${encodeURIComponent(window.location.pathname)}`;
    if (!userData) {
        window.location.href = unauthenticatedRedirectUrl;
        return;
    }

    const response = await fetch(`/api/chat/sessions`, {
        method: "POST",
    });

    const data = await response.json();
    if (response.status == 200) {
        window.location.href = `/chat?conversationId=${data.conversation_id}`;
    } else if (response.status == 403 || response.status == 401) {
        window.location.href = unauthenticatedRedirectUrl;
    } else {
        alert("Failed to start chat session");
    }
}

// Menu items.
const items = [
    {
        title: "Research Chat",
        url: "/",
        icon: HouseSimple,
    },
    {
        title: "Research Agents",
        url: "/agents",
        icon: KhojAgentLogo,
    },
    {
        title: "Automations",
        url: "/automations",
        icon: KhojAutomationLogo,
    },
    {
        title: "Knowledge Library",
        url: "/search",
        icon: KhojSearchLogo,
    },
    {
        title: "Settings",
        url: "/settings",
        icon: Gear,
    },
];

const SIDEBAR_KEYBOARD_SHORTCUT = "b";
const SIDEBAR_WIDTH = "18rem";
const SIDEBAR_WIDTH_MOBILE = "20rem";

interface AppSidebarProps {
    conversationId: string | null;
}

export function AppSidebar(props: AppSidebarProps) {
    const isMobileWidth = useIsMobileWidth();
    const { data, isLoading, error } = useAuthenticatedData();
    const pathname = usePathname();
    const destination = workspaceDestination(pathname);

    const { state, open, setOpen, openMobile, setOpenMobile, isMobile, toggleSidebar } =
        useSidebar();

    const [showLoginPrompt, setShowLoginPrompt] = useState(false);

    // Check if we're on a shared chat page
    const isSharedChatPage = pathname?.startsWith("/share/chat");

    useEffect(() => {
        if (!isLoading && !data && !isSharedChatPage) {
            setShowLoginPrompt(true);
        }
    }, [isLoading, data, isSharedChatPage]);

    return (
        <Sidebar
            collapsible={"icon"}
            variant="sidebar"
            className="bg-sidebar text-sidebar-foreground"
        >
            <SidebarHeader className="h-16 justify-center border-b border-sidebar-border">
                <SidebarMenu className="p-0 m-0">
                    <SidebarMenuItem className="p-0 m-0">
                        <SidebarMenuButton asChild className="h-10 rounded-lg">
                            <Link className="no-underline" href="/">
                                {open || isMobile ? (
                                    <KhojLogoType className="max-w-full" />
                                ) : (
                                    <KhojLogo className="size-5" />
                                )}
                            </Link>
                        </SidebarMenuButton>
                    </SidebarMenuItem>
                </SidebarMenu>
            </SidebarHeader>
            <SidebarContent>
                {showLoginPrompt && (
                    <LoginPrompt
                        onOpenChange={(isOpen) => setShowLoginPrompt(isOpen)}
                        isMobileWidth={isMobileWidth}
                    />
                )}
                <SidebarGroup>
                    <SidebarGroupContent className="pb-3 mb-2 border-b border-sidebar-border">
                        <SidebarMenu className="p-0 m-0">
                            {!isLoading && !data && (
                                <SidebarMenuItem className="p-0 m-0 list-none">
                                    <SidebarMenuButton
                                        type="button"
                                        aria-label="Sign up to get started"
                                        variant={"default"}
                                        onClick={() => setShowLoginPrompt(true)}
                                    >
                                        <UserPlusIcon />
                                        <span>Sign up to get started</span>
                                    </SidebarMenuButton>
                                </SidebarMenuItem>
                            )}
                            {
                                <SidebarMenuItem className="p-0 m-0 list-none">
                                    <SidebarMenuButton
                                        type="button"
                                        className="mb-2 h-10 rounded-lg bg-primary font-medium text-primary-foreground hover:bg-primary/90 hover:text-primary-foreground active:bg-primary active:text-primary-foreground"
                                        aria-label="New Conversation"
                                        variant={"default"}
                                        onClick={() => openChat(data)}
                                    >
                                        <Plus />
                                        <span>New Conversation</span>
                                    </SidebarMenuButton>
                                </SidebarMenuItem>
                            }
                            {items.map((item) => (
                                <SidebarMenuItem key={item.title} className="p-0 list-none m-0">
                                    <SidebarMenuButton
                                        asChild
                                        isActive={destination === item.url}
                                        className="h-9 rounded-lg"
                                    >
                                        <a
                                            href={item.url}
                                            aria-label={item.title}
                                            aria-current={
                                                destination === item.url ? "page" : undefined
                                            }
                                            className="flex items-center gap-2 no-underline"
                                        >
                                            <item.icon />
                                            <span>{item.title}</span>
                                        </a>
                                    </SidebarMenuButton>
                                </SidebarMenuItem>
                            ))}
                        </SidebarMenu>
                    </SidebarGroupContent>
                    <AllConversations
                        isMobileWidth={isMobileWidth}
                        conversationId={props.conversationId}
                        uploadedFiles={[]}
                        sideBarOpen={open}
                    />
                </SidebarGroup>
            </SidebarContent>
            <SidebarFooter className="border-t border-sidebar-border p-2">
                <FooterMenu sideBarIsOpen={open} />
            </SidebarFooter>
            <SidebarRail />
        </Sidebar>
    );
}
