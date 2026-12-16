import type { CodeContextFile } from "../components/chatMessage/chatMessage";

export interface NotesContextReferenceData {
    title: string;
    content: string;
}

export interface OnlineReferenceData {
    title: string;
    description: string;
    link: string;
    query: string;
    domain: string;
}

export interface CodeReferenceData {
    code: string;
    output: string;
    output_files: CodeContextFile[];
    error: string;
}

function record(value: unknown): value is Record<string, unknown> {
    return !!value && typeof value === "object" && !Array.isArray(value);
}

function text(value: unknown) {
    return typeof value === "string" ? value : "";
}

export function basename(name: string) {
    return name.split(/[\\/]/).pop()?.trim() || "Document excerpt";
}

function webLink(value: unknown) {
    const link = text(value).trim();
    if (/^https?:\/\/[^/\\\s]/i.test(link) && !/[\s\\]/.test(link)) {
        try {
            const url = new URL(link);
            if (!url.username && !url.password) return { link, domain: url.hostname };
        } catch {
            // Retain the returned description even when the URL is malformed.
        }
    }
    return { link: "", domain: "" };
}

function isFile(value: unknown): value is CodeContextFile {
    return record(value) && !!text(value.filename) && typeof value.b64_data === "string";
}

// The existing inline renderer interpolates filenames into a regular expression.
export function canRenderInline(context: unknown) {
    return (
        record(context) &&
        Object.values(context).every((entry) => {
            if (!record(entry)) return false;
            if (!record(entry.results)) return true;
            const files = entry.results.output_files;
            return (
                files == null ||
                (Array.isArray(files) &&
                    files.every(
                        (file) => isFile(file) && /^[\p{L}\p{N} ._/-]+$/u.test(file.filename),
                    ))
            );
        })
    );
}

export function constructAllReferences(
    contextData: unknown,
    onlineData: unknown,
    codeContext: unknown,
) {
    const notesReferenceCardData: NotesContextReferenceData[] = [];
    const onlineReferenceCardData: OnlineReferenceData[] = [];
    const codeReferenceCardData: CodeReferenceData[] = [];

    for (const item of Array.isArray(contextData) ? contextData : []) {
        if (typeof item === "string") {
            const [title, ...lines] = item.split("\n");
            notesReferenceCardData.push({ title: basename(title), content: lines.join("\n") });
        } else if (record(item) && (text(item.file) || typeof item.compiled === "string")) {
            notesReferenceCardData.push({
                title: basename(text(item.file)),
                content: text(item.compiled),
            });
        }
    }

    for (const [query, group] of Object.entries(record(onlineData) ? onlineData : {})) {
        if (!record(group)) continue;
        function add(item: unknown, description = "snippet", url = "link") {
            if (!record(item)) return;
            const target = webLink(item[url]);
            onlineReferenceCardData.push({
                ...target,
                query: text(item.query) || query,
                title: text(item.title).trim() || target.domain || "Web source",
                description: text(item[description]),
            });
        }
        add(group.answerBox, "answer", "source");
        add(group.knowledgeGraph, "description", "descriptionLink");
        for (const page of Array.isArray(group.webpages) ? group.webpages : [group.webpages])
            add(page);
        if (Array.isArray(group.organic)) for (const result of group.organic) add(result);
    }

    for (const entry of Object.values(record(codeContext) ? codeContext : {})) {
        if (!record(entry) || !record(entry.results)) continue;
        const { std_out, std_err, output_files } = entry.results;
        codeReferenceCardData.push({
            code: text(entry.code),
            output: text(std_out),
            error: text(std_err),
            output_files: Array.isArray(output_files) ? output_files.filter(isFile) : [],
        });
    }
    return { notesReferenceCardData, onlineReferenceCardData, codeReferenceCardData };
}

export type References = ReturnType<typeof constructAllReferences>;

export function extractSnippet({ title, content }: NotesContextReferenceData) {
    // Keep single-line snippets and legacy bodies that have no heading to remove.
    return /\.(org|md|markdown)$/.test(title) && /^[#*]+\s.*\n/.test(content)
        ? content.slice(content.indexOf("\n") + 1) || content
        : content;
}

export function responseKey(scope: string, stream: boolean, turnId: string, created: string) {
    return JSON.stringify([scope, stream, turnId, created]);
}
