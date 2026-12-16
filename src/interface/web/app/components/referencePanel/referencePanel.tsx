"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
    ArrowCircleDown,
    ArrowRight,
    Code,
    Note,
    Globe,
    Clipboard,
    X,
    Books,
} from "@phosphor-icons/react";
import {
    Sheet,
    SheetContent,
    SheetDescription,
    SheetTitle,
    SheetTrigger,
} from "@/components/ui/sheet";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { getIconFromFilename } from "@/app/common/iconUtils";
import {
    basename,
    extractSnippet,
    References,
    CodeReferenceData,
    NotesContextReferenceData,
    OnlineReferenceData,
} from "@/app/common/referenceAdapter";
import type { CodeContextFile } from "../chatMessage/chatMessage";
import type { SourceControl } from "./useSourceSelection";

function CopyButton({ label, text }: { label: string; text: string }) {
    const [feedback, setFeedback] = useState("");
    useEffect(() => {
        if (!feedback) return;
        const timeout = setTimeout(() => setFeedback(""), 1800);
        return () => clearTimeout(timeout);
    }, [feedback]);
    return (
        <Button
            variant="ghost"
            size="sm"
            className="h-8 px-2 text-xs text-primary"
            aria-live="polite"
            onClick={async () => {
                try {
                    await navigator.clipboard.writeText(text);
                    setFeedback("Copied");
                } catch {
                    setFeedback("Copy failed");
                }
            }}
        >
            <Clipboard className="mr-1 h-4 w-4" />
            {feedback || label}
        </Button>
    );
}

function Excerpt({ text }: { text: string }) {
    const [expanded, setExpanded] = useState(false);
    if (!text) return null;
    const long = text.length > 180;
    return (
        <>
            <p className="whitespace-pre-wrap">
                {long && !expanded ? text.slice(0, 180) + "…" : text}
            </p>
            {long && (
                <button
                    type="button"
                    className="text-xs font-medium text-primary hover:underline"
                    aria-expanded={expanded}
                    onClick={() => setExpanded(!expanded)}
                >
                    {expanded ? "Show less" : "View excerpt"}
                </button>
            )}
        </>
    );
}

function NotesContextReferenceCard(props: NotesContextReferenceData) {
    const snippet = extractSnippet(props);
    const extension = props.title.match(/\.([a-z0-9]{1,10})$/i)?.[1];
    return (
        <Card className="space-y-2 p-3 shadow-none">
            <div className="flex gap-2">
                {getIconFromFilename(props.title, "h-5 w-5 shrink-0 text-primary")}
                <div>
                    <h3 className="font-semibold">{props.title}</h3>
                    <p className="text-xs text-muted-foreground">
                        Knowledge Library{extension && " · " + extension.toUpperCase()}
                    </p>
                </div>
            </div>
            <Excerpt text={snippet} />
            {snippet && <CopyButton label="Copy excerpt" text={snippet} />}
        </Card>
    );
}

function GenericOnlineReferenceCard({
    title,
    domain,
    query,
    description,
    link,
}: OnlineReferenceData) {
    return (
        <Card className="space-y-2 p-3 shadow-none">
            <div className="flex gap-2">
                <Globe className="h-5 w-5 shrink-0 text-primary" />
                <div>
                    <h3 className="font-semibold">{title}</h3>
                    {domain && <p className="text-xs text-muted-foreground">{domain}</p>}
                </div>
            </div>
            {query && <p className="text-xs text-muted-foreground">Query · {query}</p>}
            <Excerpt text={description} />
            {link && (
                <a
                    className="block text-xs text-primary underline underline-offset-2"
                    href={link}
                    target="_blank"
                    rel="noopener noreferrer"
                >
                    {link}
                </a>
            )}
            <CopyButton
                label="Copy source"
                text={[title, link, description].filter(Boolean).join("\n")}
            />
        </Card>
    );
}

function CodeContextReferenceCard(props: CodeReferenceData) {
    const [failed, setFailed] = useState(false);
    const handleDownload = (file: CodeContextFile) => {
        // Determine MIME type
        let mimeType = "text/plain";
        let byteString = file.b64_data;
        if (file.filename.match(/\.(png|jpg|jpeg|webp)$/)) {
            mimeType = `image/${file.filename.split(".").pop()}`;
            try {
                byteString = atob(file.b64_data);
            } catch {
                setFailed(true);
                return;
            }
        } else if (file.filename.endsWith(".json")) {
            mimeType = "application/json";
        } else if (file.filename.endsWith(".csv")) {
            mimeType = "text/csv";
        }

        const arrayBuffer = new ArrayBuffer(byteString.length);
        const bytes = new Uint8Array(arrayBuffer);

        for (let i = 0; i < byteString.length; i++) {
            bytes[i] = byteString.charCodeAt(i);
        }

        const blob = new Blob([arrayBuffer], { type: mimeType });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = basename(file.filename);
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    };

    return (
        <Card className="space-y-2 p-3 shadow-none">
            <h3 className="flex items-center gap-2 font-semibold">
                <Code className="h-5 w-5 text-primary" />
                Code execution
            </h3>
            <pre className="max-h-32 overflow-auto rounded bg-muted p-2 text-xs">{props.code}</pre>
            {(props.output || props.error) && (
                <details>
                    <summary className="cursor-pointer text-xs font-medium text-primary">
                        Execution output
                    </summary>
                    {[
                        ["stdout", props.output],
                        ["stderr", props.error],
                    ].map(
                        ([key, value]) =>
                            value && (
                                <div key={key} className="mt-2 text-xs">
                                    {key}
                                    <pre className="max-h-48 overflow-auto rounded bg-muted p-2">
                                        {value}
                                    </pre>
                                </div>
                            ),
                    )}
                </details>
            )}
            {props.output_files.map((file, index) => (
                <div key={index} className="border-t pt-2">
                    <button
                        type="button"
                        className="flex items-center gap-1 text-left text-xs text-primary"
                        onClick={() => handleDownload(file)}
                    >
                        <ArrowCircleDown className="h-4 w-4 shrink-0" />
                        Download {basename(file.filename)}
                    </button>
                    {/\.(txt|org|md|csv|json)$/.test(file.filename) ? (
                        <pre className="max-h-32 overflow-auto text-xs">{file.b64_data}</pre>
                    ) : /\.(png|jpg|jpeg|webp)$/.test(file.filename) ? (
                        <img
                            src={`data:image/${file.filename.split(".").pop()};base64,${file.b64_data}`}
                            alt={basename(file.filename)}
                            className="mt-1 max-h-32 rounded"
                        />
                    ) : null}
                </div>
            ))}
            {failed && <p role="status">Could not download this file.</p>}
        </Card>
    );
}

function formatReferencesAsMarkdown({
    notesReferenceCardData,
    onlineReferenceCardData,
    codeReferenceCardData,
}: References) {
    return [
        ...notesReferenceCardData.map((note) => `- ${note.title}`),
        ...onlineReferenceCardData.map((online) =>
            online.link ? `- [${online.title}](${online.link})` : `- ${online.title}`,
        ),
        ...codeReferenceCardData.map((_, index) => `- Code Reference ${index + 1}`),
    ].join("\n");
}

function counts(refs: References) {
    const Documents = refs.notesReferenceCardData.length,
        Web = refs.onlineReferenceCardData.length,
        Code = refs.codeReferenceCardData.length;
    return { All: Documents + Web + Code, Documents, Web, Code };
}

const empty = {
    All: "No sources available for this response.",
    Documents: "No document sources available.",
    Web: "No web sources available.",
    Code: "No code execution results available.",
};
type Category = keyof typeof empty;

interface PanelProps extends References {
    isMobileWidth: boolean;
    control?: SourceControl;
}

export function TeaserReferencesSection(props: PanelProps) {
    if (!counts(props).All && !props.control?.open) return null;
    return (
        <>
            <span className="hidden print:inline">{counts(props).All} sources</span>
            <ReferencePanel {...props} />
        </>
    );
}

export default function ReferencePanel(props: PanelProps) {
    const {
        control,
        codeReferenceCardData: code,
        notesReferenceCardData: notes,
        onlineReferenceCardData: web,
    } = props;
    const [localOpen, setLocalOpen] = useState(false);
    const open = control?.open ?? localOpen;
    const toggle = control?.toggle ?? setLocalOpen;
    const [category, setCategory] = useState<Category>("All");
    const trigger = useRef<HTMLButtonElement>(null);
    const close = useRef<HTMLButtonElement>(null);
    const host = control?.host;
    const total = counts(props);
    const change = (value: boolean) => {
        toggle(value);
        if (!value) setCategory("All");
    };
    useEffect(() => {
        if (!open) setCategory("All");
        else if (host) close.current?.focus({ preventScroll: true });
    }, [open, host]);
    const previews = [
        ...code.map((item) => ({ Icon: Code, title: item.code.slice(0, 100) })),
        ...notes.map((item) => ({
            Icon: Note,
            title: item.title + " · " + extractSnippet(item).slice(0, 100),
        })),
        ...web.map((item) => ({ Icon: Globe, title: item.title })),
    ].slice(0, props.isMobileWidth ? 3 : 5);
    const button = (
        <button
            type="button"
            ref={trigger}
            aria-expanded={open}
            onClick={host ? () => change(!open) : undefined}
            className="my-2 inline-flex max-w-full flex-wrap items-center gap-1 rounded-lg border bg-card px-3 py-2 text-sm font-medium text-primary hover:bg-accent aria-expanded:border-primary aria-expanded:bg-accent print:hidden"
        >
            <span className="mr-1">Sources ({total.All})</span>
            {previews.map(({ Icon, title }, index) => (
                <span key={index} title={title}>
                    <Icon className="h-4 w-4 text-muted-foreground" />
                </span>
            ))}
            <ArrowRight className="ml-1 h-4 w-4" />
        </button>
    );
    const heading = <>Research Sources ({total.All})</>;
    const content = (
        <>
            <div
                className="flex flex-wrap gap-1 border-b px-3 pb-3"
                role="group"
                aria-label="Filter sources"
            >
                {(Object.keys(total) as Category[]).map((name) => (
                    <button
                        type="button"
                        key={name}
                        aria-pressed={category === name}
                        onClick={() => setCategory(name)}
                        className="rounded-md px-1.5 py-2 text-xs font-medium text-muted-foreground hover:bg-muted aria-pressed:bg-accent aria-pressed:text-primary"
                    >
                        {name} ({total[name]})
                    </button>
                ))}
            </div>
            <div
                key={category}
                tabIndex={0}
                className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain bg-muted/30 p-3 text-sm [overflow-wrap:anywhere]"
            >
                {!total[category] && (
                    <p className="py-10 text-center text-muted-foreground">{empty[category]}</p>
                )}
                {(category === "All" || category === "Code") &&
                    code.map((item, i) => <CodeContextReferenceCard key={"code" + i} {...item} />)}
                {(category === "All" || category === "Documents") &&
                    notes.map((item, i) => <NotesContextReferenceCard key={"doc" + i} {...item} />)}
                {(category === "All" || category === "Web") &&
                    web.map((item, i) => <GenericOnlineReferenceCard key={"web" + i} {...item} />)}
            </div>
            <div className="border-t p-3 text-xs text-muted-foreground">
                {total.All > 0 && (
                    <CopyButton label="Copy references" text={formatReferencesAsMarkdown(props)} />
                )}
                <p>Sources returned for this response have not been independently verified.</p>
            </div>
        </>
    );
    if (!host)
        return (
            <Sheet open={open} onOpenChange={change}>
                <SheetTrigger asChild>{button}</SheetTrigger>
                <SheetContent
                    data-source-sheet=""
                    className="flex w-full flex-col gap-0 p-0 print:hidden"
                >
                    <SheetTitle className="px-4 pt-4 text-base">{heading}</SheetTitle>
                    <SheetDescription className="px-4 pb-3 text-xs">
                        Selected response
                    </SheetDescription>
                    {content}
                </SheetContent>
            </Sheet>
        );
    function dismiss() {
        change(false);
        trigger.current?.focus({ preventScroll: true });
    }
    return (
        <>
            {button}
            {open &&
                createPortal(
                    <aside
                        aria-label="Research Sources"
                        className="flex h-full w-[340px] flex-col border-l bg-background text-foreground print:hidden"
                        onKeyDown={(event) => {
                            if (event.key === "Escape") dismiss();
                        }}
                    >
                        <div className="flex items-center justify-between p-4">
                            <div>
                                <h2 className="flex items-center gap-2 text-base font-semibold">
                                    <Books className="h-5 w-5 text-primary" />
                                    {heading}
                                </h2>
                                <p className="text-xs text-muted-foreground">Selected response</p>
                            </div>
                            <Button
                                ref={close}
                                size="icon"
                                variant="ghost"
                                aria-label="Close research sources"
                                onClick={dismiss}
                            >
                                <X />
                            </Button>
                        </div>
                        {content}
                    </aside>,
                    host,
                )}
        </>
    );
}
