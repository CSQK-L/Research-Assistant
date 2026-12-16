import { useEffect, useRef, useState } from "react";
import type { ChatHistoryData, SingleChatMessage, StreamMessage } from "../chatMessage/chatMessage";
import { responseKey } from "../../common/referenceAdapter";

export interface SourceLayout {
    host: React.RefObject<HTMLDivElement>;
    settingsOpen: boolean;
}

export interface SourceControl {
    id: string;
    open: boolean;
    toggle: (open: boolean) => void;
    host?: HTMLDivElement | null;
}

export function useSourceSelection(
    conversationId: string,
    slug: string | undefined,
    history: ChatHistoryData | null | undefined,
    incoming: StreamMessage[] | undefined,
    layout?: SourceLayout,
) {
    const scope = slug ? "shared:" + slug : "private:" + conversationId;
    const [selected, select] = useState<string | null>(null);
    const [wide, setWide] = useState(false);
    const local = useRef(new WeakMap<object, { scope: string; token: string }>());
    const sequence = useRef(0);
    const settingsOpen = layout?.settingsOpen;

    useEffect(() => {
        const media = window.matchMedia("(min-width: 1280px)");
        const resize = () => setWide(media.matches);
        resize();
        media.addEventListener("change", resize);
        return () => media.removeEventListener("change", resize);
    }, []);

    useEffect(() => {
        select(null);
    }, [scope, settingsOpen]);

    const keys = new Map<SingleChatMessage | StreamMessage, string>();
    const counts = new Map<string, number>();
    function register(message: SingleChatMessage | StreamMessage) {
        const stream = "timestamp" in message;
        // StreamMessage objects survive chunk updates. Never borrow currentTurnId
        // from a previous response while waiting for metadata.
        let identity = local.current.get(message);
        if (!identity) {
            identity = { scope, token: JSON.stringify([scope, ++sequence.current]) };
            local.current.set(message, identity);
        }
        if (identity.scope !== scope) return;
        const id =
            typeof message.turnId === "string" && message.turnId.trim()
                ? responseKey(
                      scope,
                      stream,
                      message.turnId,
                      stream ? message.timestamp : message.created,
                  )
                : identity.token;
        keys.set(message, id);
        counts.set(id, (counts.get(id) || 0) + 1);
    }
    if (slug || String(history?.conversation_id) === conversationId) {
        history?.chat.forEach((message) => {
            if (message.by === "khoj") register(message);
        });
    }
    incoming?.forEach(register);
    for (const [message, id] of keys) {
        if (counts.get(id) !== 1) keys.set(message, local.current.get(message)!.token);
    }

    const valid = selected === null || Array.from(keys.values()).includes(selected);
    useEffect(() => {
        if (!valid) select(null);
    }, [valid]);

    return (message: SingleChatMessage | StreamMessage): SourceControl | undefined => {
        const id = keys.get(message);
        if (!id) return;
        return {
            id,
            open: selected === id,
            toggle: (open) => select((current) => (open ? id : current === id ? null : current)),
            host:
                wide && !settingsOpen && counts.get(id) === 1 && !!message.turnId
                    ? layout?.host.current
                    : null,
        };
    };
}
