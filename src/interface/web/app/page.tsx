"use client";
import { BRAND, agentLabel, isDefaultAgent, pageTitle } from "@/app/common/brand";
import { BrandMark } from "@/app/components/logo/BrandMark";
import "./globals.css";
import styles from "./page.module.css";
import "katex/dist/katex.min.css";

import React, { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { ArrowsVertical } from "@phosphor-icons/react";

import { Card, CardTitle } from "@/components/ui/card";
import {
    StepOneSuggestionCard,
    StepOneSuggestionRevertCard,
    StepTwoSuggestionCard,
} from "@/app/components/suggestions/suggestionCard";
import { ResearchPrompts } from "./components/suggestions/ResearchPrompts";
import Loading from "@/app/components/loading/loading";
import {
    AttachedFileText,
    ChatInputArea,
    ChatInputFocus,
    ChatOptions,
} from "@/app/components/chatInputArea/chatInputArea";
import {
    StepOneSuggestion,
    stepOneSuggestions,
    StepTwoSuggestion,
    getStepTwoSuggestions,
} from "@/app/components/suggestions/suggestionsData";
import LoginPrompt from "@/app/components/loginPrompt/loginPrompt";

import {
    isUserSubscribed,
    useAuthenticatedData,
    UserConfig,
    useUserConfig,
} from "@/app/common/auth";
import { convertColorToBorderClass } from "@/app/common/colorUtils";
import { getIconFromIconName } from "@/app/common/iconUtils";
import { AgentData } from "@/app/components/agentCard/agentCard";
import { createNewConversation } from "./common/chatFunctions";
import { useDebounce, useIsMobileWidth } from "./common/utils";
import { useRouter, useSearchParams } from "next/navigation";
import { ScrollArea, ScrollBar } from "@/components/ui/scroll-area";
import { AgentCard } from "@/app/components/agentCard/agentCard";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import LoginPopup from "./components/loginPrompt/loginPopup";
import {
    WorkspaceShell,
    WorkspaceHeader,
    WorkspaceContent,
} from "@/app/components/workspace/WorkspaceShell";
import { SidebarProvider } from "@/components/ui/sidebar";
import { DeprecationBanner } from "@/app/components/deprecationBanner";
import { AppSidebar } from "./components/appSidebar/appSidebar";
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";

const fetcher = (url: string) =>
    fetch(url)
        .then((res) => res.json())
        .catch((err) => console.warn(err));

interface ChatBodyDataProps {
    chatOptionsData: ChatOptions | null;
    onConversationIdChange?: (conversationId: string) => void;
    setUploadedFiles: (files: AttachedFileText[]) => void;
    isMobileWidth?: boolean;
    isLoggedIn: boolean;
    userConfig: UserConfig | null;
    isLoadingUserConfig: boolean;
}

function AgentCards({
    agents,
    agentIcons,
    selectedAgent,
    isPopoverOpen,
    debouncedHoveredAgent,
    setHoveredAgent,
    setIsPopoverOpen,
    setSelectedAgent,
    chatInputRef,
    openAgentEditCard,
    userConfig,
    isMobileWidth,
}: {
    agents: AgentData[];
    agentIcons: JSX.Element[];
    selectedAgent: string | null;
    isPopoverOpen: boolean;
    debouncedHoveredAgent: string | null;
    setHoveredAgent: (agent: string | null) => void;
    setIsPopoverOpen: (open: boolean) => void;
    setSelectedAgent: (agent: string | null) => void;
    chatInputRef: React.RefObject<HTMLTextAreaElement>;
    openAgentEditCard: (slug: string) => void;
    userConfig: UserConfig | null;
    isMobileWidth?: boolean;
}) {
    return (
        <ScrollArea className="w-full max-w-[600px] mx-auto">
            <div className="flex pb-2 gap-2 items-center justify-center">
                {agents.map((agent, index) => (
                    <Popover
                        key={`${index}-${agent.slug}`}
                        open={isPopoverOpen && debouncedHoveredAgent === agent.slug}
                        onOpenChange={(open) => {
                            if (!open) {
                                setHoveredAgent(null);
                                setIsPopoverOpen(false);
                            }
                        }}
                    >
                        <PopoverTrigger asChild>
                            <Card
                                className={`${
                                    selectedAgent === agent.slug
                                        ? isDefaultAgent(agent)
                                            ? "border-primary"
                                            : convertColorToBorderClass(agent.color)
                                        : "border-border text-muted-foreground"
                                }
                            hover:cursor-pointer rounded-lg px-3 py-1.5 shadow-none hover:bg-accent`}
                                onDoubleClick={() => openAgentEditCard(agent.slug)}
                                onClick={() => {
                                    setSelectedAgent(agent.slug);
                                    chatInputRef.current?.focus();
                                    setHoveredAgent(null);
                                    setIsPopoverOpen(false);
                                }}
                                onMouseEnter={() => setHoveredAgent(agent.slug)}
                                onMouseLeave={() => {
                                    setHoveredAgent(null);
                                    setIsPopoverOpen(false);
                                }}
                            >
                                <CardTitle className="text-center text-sm gap-2 font-medium flex justify-center items-center whitespace-nowrap">
                                    {isDefaultAgent(agent) ? (
                                        <BrandMark decorative />
                                    ) : (
                                        agentIcons[index]
                                    )}{" "}
                                    {agentLabel(agent)}
                                </CardTitle>
                            </Card>
                        </PopoverTrigger>
                        <PopoverContent
                            className="w-80 p-0 border-none bg-transparent shadow-none"
                            onMouseLeave={() => {
                                setHoveredAgent(null);
                                setIsPopoverOpen(false);
                            }}
                        >
                            <AgentCard
                                data={agent}
                                userProfile={null}
                                isMobileWidth={isMobileWidth || false}
                                showChatButton={false}
                                editCard={false}
                                filesOptions={[]}
                                selectedChatModelOption=""
                                agentSlug=""
                                isSubscribed={isUserSubscribed(userConfig)}
                                setAgentChangeTriggered={() => {}}
                                modelOptions={[]}
                                inputToolOptions={{}}
                                outputModeOptions={{}}
                            />
                        </PopoverContent>
                    </Popover>
                ))}
            </div>
            <ScrollBar orientation="horizontal" />
        </ScrollArea>
    );
}

function ChatBodyData(props: ChatBodyDataProps) {
    const [message, setMessage] = useState("");
    const [prefillMessage, setPrefillMessage] = useState("");
    const [chatInputFocus, setChatInputFocus] = useState<ChatInputFocus>(ChatInputFocus.MESSAGE);
    const [images, setImages] = useState<string[]>([]);
    const [processingMessage, setProcessingMessage] = useState(false);
    const [greeting, setGreeting] = useState("");
    const [stepOneSuggestionOptions, setStepOneSuggestionOptions] = useState<StepOneSuggestion[]>(
        stepOneSuggestions.slice(0, 3),
    );
    const [stepTwoSuggestionOptions, setStepTwoSuggestionOptions] = useState<StepTwoSuggestion[]>(
        [],
    );
    const [selectedStepOneSuggestion, setSelectedStepOneSuggestion] =
        useState<StepOneSuggestion | null>(null);
    const [hoveredAgent, setHoveredAgent] = useState<string | null>(null);
    const debouncedHoveredAgent = useDebounce(hoveredAgent, 500);
    const [isPopoverOpen, setIsPopoverOpen] = useState(false);
    const [selectedAgent, setSelectedAgent] = useState<string | null>("khoj");
    const [agentIcons, setAgentIcons] = useState<JSX.Element[]>([]);
    const [agents, setAgents] = useState<AgentData[]>([]);
    const chatInputRef = useRef<HTMLTextAreaElement>(null);
    const [showLoginPrompt, setShowLoginPrompt] = useState(false);
    const router = useRouter();
    const searchParams = useSearchParams();
    const queryParam = searchParams.get("q");

    useEffect(() => {
        if (queryParam) {
            setMessage(decodeURIComponent(queryParam));
        }
    }, [queryParam]);

    useEffect(() => {
        if (debouncedHoveredAgent) {
            setIsPopoverOpen(true);
        }
    }, [debouncedHoveredAgent]);

    const onConversationIdChange = props.onConversationIdChange;

    const { data: agentsData, error } = useSWR<AgentData[]>("/api/agents", fetcher, {
        revalidateOnFocus: false,
    });

    const openAgentEditCard = (agentSlug: string) => {
        router.push(`/agents?agent=${agentSlug}`);
    };

    useEffect(() => {
        if (props.isLoadingUserConfig) return;

        const today = new Date();
        const timeOfDay =
            today.getHours() >= 17 || today.getHours() < 4
                ? "evening"
                : today.getHours() >= 12
                  ? "afternoon"
                  : "morning";
        const nameSuffix = props.userConfig?.given_name ? `, ${props.userConfig?.given_name}` : "";
        setGreeting(`Good ${timeOfDay}${nameSuffix}`);
    }, [props.isLoadingUserConfig, props.userConfig]);

    useEffect(() => {
        const agents = (agentsData || []).filter((agent) => agent !== null && agent !== undefined);
        setAgents(agents);
        // set the first agent, which is always the default agent, as the default for chat
        setSelectedAgent(agents.length > 1 ? agents[0].slug : "khoj");

        // generate colored icons for the available agents
        const agentIcons = agents.map((agent) => getIconFromIconName(agent.icon, agent.color)!);
        setAgentIcons(agentIcons);
    }, [agentsData]);

    function showAllSuggestionsCards() {
        setStepOneSuggestionOptions(stepOneSuggestions);
    }

    useEffect(() => {
        const processMessage = async () => {
            if (message && !processingMessage) {
                setProcessingMessage(true);
                try {
                    const newConversationId = await createNewConversation(selectedAgent || "khoj");
                    onConversationIdChange?.(newConversationId);
                    localStorage.setItem("message", message);
                    if (images.length > 0) {
                        localStorage.setItem("images", JSON.stringify(images));
                    }

                    window.location.href = `/chat?conversationId=${newConversationId}`;
                } catch (error) {
                    console.error("Error creating new conversation:", error);
                    setProcessingMessage(false);
                }
                setMessage("");
                setImages([]);
            }
        };
        processMessage();
        if (message || images.length > 0) {
            setProcessingMessage(true);
        }
    }, [selectedAgent, message, processingMessage, onConversationIdChange]);

    // Close the agent detail hover card when scroll on agent pane
    useEffect(() => {
        const scrollAreaSelector = "[data-radix-scroll-area-viewport]";
        const scrollAreaEl = document.querySelector<HTMLElement>(scrollAreaSelector);
        const handleScroll = () => {
            setHoveredAgent(null);
            setIsPopoverOpen(false);
        };

        scrollAreaEl?.addEventListener("scroll", handleScroll);

        return () => scrollAreaEl?.removeEventListener("scroll", handleScroll);
    }, []);

    function clickStepOneSuggestion(suggestion: StepOneSuggestion) {
        setPrefillMessage(suggestion.intent);
        const stepTwoSuggestions = getStepTwoSuggestions(suggestion.type);
        setSelectedStepOneSuggestion(suggestion);
        setStepTwoSuggestionOptions(stepTwoSuggestions);
        setChatInputFocus(suggestion.focus);
    }

    const activeAgent = agents.find((agent) => agent.slug === selectedAgent);
    const displayColor = isDefaultAgent(activeAgent) ? undefined : activeAgent?.color;

    return (
        <div className={styles.homeGreetings}>
            {showLoginPrompt && (
                <LoginPrompt
                    onOpenChange={setShowLoginPrompt}
                    isMobileWidth={props.isMobileWidth}
                />
            )}
            {!props.isLoggedIn && (
                <LoginPopup
                    isMobileWidth={props.isMobileWidth}
                    setShowLoginPrompt={setShowLoginPrompt}
                />
            )}
            <div className="w-full text-center">
                <BrandMark className="size-12" />
                <p className="mt-3 text-sm font-medium text-primary [overflow-wrap:anywhere]">
                    {greeting}
                </p>
                <h1 className="mt-1 text-balance text-[28px] font-semibold leading-tight tracking-tight md:text-[32px]">
                    What are you researching today?
                </h1>
                <p className="mt-2 mb-5 text-balance text-[15px] text-muted-foreground">
                    Read papers, explore ideas, and work with your knowledge.
                </p>
                {!props.isMobileWidth && (
                    <AgentCards
                        agents={agents}
                        agentIcons={agentIcons}
                        selectedAgent={selectedAgent}
                        isPopoverOpen={isPopoverOpen}
                        debouncedHoveredAgent={debouncedHoveredAgent}
                        setHoveredAgent={setHoveredAgent}
                        setIsPopoverOpen={setIsPopoverOpen}
                        setSelectedAgent={setSelectedAgent}
                        chatInputRef={chatInputRef}
                        openAgentEditCard={openAgentEditCard}
                        userConfig={props.userConfig}
                    />
                )}
            </div>
            <div className="min-w-0">
                {!props.isMobileWidth && (
                    <ChatInputArea
                        DraftPrompts={ResearchPrompts}
                        isLoggedIn={props.isLoggedIn}
                        prefillMessage={prefillMessage}
                        focus={chatInputFocus}
                        sendMessage={(message) => setMessage(message)}
                        sendImage={(image) => setImages((prevImages) => [...prevImages, image])}
                        sendDisabled={processingMessage}
                        chatOptionsData={props.chatOptionsData}
                        conversationId={null}
                        isMobileWidth={props.isMobileWidth}
                        setUploadedFiles={props.setUploadedFiles}
                        agentColor={displayColor}
                        ref={chatInputRef}
                        setTriggeredAbort={() => {}}
                    />
                )}
                {props.isMobileWidth && (
                    <>
                        <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                                <Button
                                    className="mb-2 w-full whitespace-normal h-auto [overflow-wrap:anywhere]"
                                    variant="outline"
                                >
                                    {isDefaultAgent(activeAgent) ? (
                                        <BrandMark decorative />
                                    ) : selectedAgent ? (
                                        getIconFromIconName(
                                            agents.find((agent) => agent.slug === selectedAgent)
                                                ?.icon ?? "Lightbulb",
                                            agents.find((agent) => agent.slug === selectedAgent)
                                                ?.color ?? "orange",
                                        )
                                    ) : (
                                        <ArrowsVertical className="h-5 w-5" />
                                    )}
                                    {selectedAgent
                                        ? activeAgent
                                            ? agentLabel(activeAgent)
                                            : selectedAgent === "khoj"
                                              ? BRAND.name
                                              : "Agent"
                                        : "Select Agent"}
                                </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end" className="overflow-y-scroll max-h-96">
                                {agentIcons.length > 0 ? (
                                    agentIcons.map((icon, index) => (
                                        <DropdownMenuItem
                                            key={`${index}-${agents[index].slug}`}
                                            onClick={() => {
                                                setSelectedAgent(agents[index].slug);
                                                chatInputRef.current?.focus();
                                            }}
                                        >
                                            {isDefaultAgent(agents[index]) ? (
                                                <BrandMark decorative />
                                            ) : (
                                                icon
                                            )}{" "}
                                            {agentLabel(agents[index])}
                                        </DropdownMenuItem>
                                    ))
                                ) : (
                                    <DropdownMenuItem
                                        key="0-khoj"
                                        onClick={() => {
                                            setSelectedAgent("khoj");
                                            chatInputRef.current?.focus();
                                        }}
                                    >
                                        <BrandMark decorative /> {BRAND.name}
                                    </DropdownMenuItem>
                                )}
                            </DropdownMenuContent>
                        </DropdownMenu>
                        <ChatInputArea
                            DraftPrompts={ResearchPrompts}
                            isLoggedIn={props.isLoggedIn}
                            sendMessage={(message) => setMessage(message)}
                            sendImage={(image) => setImages((prevImages) => [...prevImages, image])}
                            sendDisabled={processingMessage}
                            chatOptionsData={props.chatOptionsData}
                            conversationId={null}
                            isMobileWidth={props.isMobileWidth}
                            setUploadedFiles={props.setUploadedFiles}
                            agentColor={displayColor}
                            ref={chatInputRef}
                            setTriggeredAbort={() => {}}
                        />
                    </>
                )}
                <details className="mt-5 text-sm text-muted-foreground">
                    <summary className="mx-auto w-fit cursor-pointer rounded-md px-3 py-2 hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring">
                        More suggestions
                    </summary>
                    {stepTwoSuggestionOptions.length == 0 && (
                        <div
                            className={`${styles.suggestions} w-full ${props.isMobileWidth ? (stepOneSuggestions.length > 3 ? "grid grid-cols-2" : "grid grid-cols-3") : "grid grid-cols-3"} "justify-center items-center"`}
                        >
                            {stepOneSuggestionOptions.map((suggestion, index) => (
                                <div
                                    key={`${suggestion.type} ${suggestion.actionTagline}`}
                                    onClick={(event) => {
                                        if (props.isLoggedIn) {
                                            clickStepOneSuggestion(suggestion);
                                        } else {
                                            event.preventDefault();
                                            event.stopPropagation();
                                            setShowLoginPrompt(true);
                                        }
                                    }}
                                >
                                    <StepOneSuggestionCard
                                        key={suggestion.type + Math.random()}
                                        title={suggestion.type}
                                        body={suggestion.actionTagline}
                                        color={suggestion.color}
                                    />
                                </div>
                            ))}
                        </div>
                    )}
                    {stepTwoSuggestionOptions.length == 0 &&
                        stepOneSuggestionOptions.length < stepOneSuggestions.length && (
                            <div className="flex items-center justify-center margin-auto">
                                <button
                                    onClick={showAllSuggestionsCards}
                                    className="m-2 p-1.5 rounded-lg dark:hover:bg-[var(--background-color)] hover:bg-stone-100 border border-stone-100 text-sm text-stone-500 dark:text-stone-300 dark:border-neutral-700"
                                >
                                    Show All <ArrowsVertical className="h-4 w-4 inline" />
                                </button>
                            </div>
                        )}
                    {selectedStepOneSuggestion && (
                        <StepOneSuggestionRevertCard
                            title={selectedStepOneSuggestion.type}
                            body={selectedStepOneSuggestion.actionTagline}
                            color={selectedStepOneSuggestion.color}
                            onClick={() => {
                                setPrefillMessage("");
                                setSelectedStepOneSuggestion(null);
                                setStepTwoSuggestionOptions([]);
                                setChatInputFocus(ChatInputFocus.MESSAGE);
                            }}
                        />
                    )}
                    {stepTwoSuggestionOptions.length > 0 && (
                        <div
                            className={`w-full ${props.isMobileWidth ? "grid" : "grid grid-cols-1"} justify-center items-center gap-2 p-2`}
                        >
                            {stepTwoSuggestionOptions.map((suggestion, index) => (
                                <div
                                    key={`${suggestion.prompt} ${index}`}
                                    className={`w-full cursor-pointer animate-fade-in-up`}
                                    onClick={(event) => {
                                        setMessage(suggestion.prompt);
                                    }}
                                >
                                    <StepTwoSuggestionCard
                                        key={suggestion.prompt}
                                        prompt={suggestion.prompt}
                                    />
                                </div>
                            ))}
                        </div>
                    )}
                </details>
            </div>
        </div>
    );
}

export default function Home() {
    const [chatOptionsData, setChatOptionsData] = useState<ChatOptions | null>(null);
    const [isLoading, setLoading] = useState(true);
    const [conversationId, setConversationID] = useState<string | null>(null);
    const [uploadedFiles, setUploadedFiles] = useState<AttachedFileText[] | null>(null);
    const isMobileWidth = useIsMobileWidth();

    const { data: initialUserConfig, isLoading: isLoadingUserConfig } = useUserConfig(true);
    const [userConfig, setUserConfig] = useState<UserConfig | null>(null);

    const {
        data: authenticatedData,
        error: authenticationError,
        isLoading: authenticationLoading,
    } = useAuthenticatedData();

    const handleConversationIdChange = (newConversationId: string) => {
        setConversationID(newConversationId);
    };

    useEffect(() => {
        setUserConfig(initialUserConfig);
    }, [initialUserConfig]);

    useEffect(() => {
        if (uploadedFiles) {
            localStorage.setItem("uploadedFiles", JSON.stringify(uploadedFiles));
        }
    }, [uploadedFiles]);

    useEffect(() => {
        fetch("/api/chat/options")
            .then((response) => response.json())
            .then((data: ChatOptions) => {
                setLoading(false);
                if (data) {
                    setChatOptionsData(data);
                }
            })
            .catch((err) => {
                console.error(err);
                return;
            });
    }, []);

    if (isLoading) {
        return <Loading />;
    }

    return (
        <SidebarProvider>
            <AppSidebar conversationId={conversationId} />
            <WorkspaceShell>
                <DeprecationBanner />
                <WorkspaceHeader title="Research Chat" mobile={isMobileWidth} />
                <WorkspaceContent className={`${styles.main} ${styles.chatLayout}`}>
                    <title>{pageTitle()}</title>
                    <div className={`${styles.chatBox}`}>
                        <div className={`${styles.chatBoxBody}`}>
                            {!authenticationLoading && (
                                <ChatBodyData
                                    isLoggedIn={authenticatedData ? true : false}
                                    chatOptionsData={chatOptionsData}
                                    setUploadedFiles={setUploadedFiles}
                                    isMobileWidth={isMobileWidth}
                                    onConversationIdChange={handleConversationIdChange}
                                    userConfig={userConfig}
                                    isLoadingUserConfig={isLoadingUserConfig}
                                />
                            )}
                        </div>
                    </div>
                </WorkspaceContent>
            </WorkspaceShell>
        </SidebarProvider>
    );
}
