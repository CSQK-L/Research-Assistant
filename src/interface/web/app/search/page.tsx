"use client";

import { Input } from "@/components/ui/input";

import { useEffect, useRef, useState } from "react";
import styles from "./search.module.css";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
    Card,
    CardContent,
    CardDescription,
    CardFooter,
    CardHeader,
    CardTitle,
} from "@/components/ui/card";
import {
    ArrowLeft,
    ArrowRight,
    FileDashed,
    GithubLogo,
    Lightbulb,
    LinkSimple,
    MagnifyingGlass,
    NoteBlank,
    NotionLogo,
    Trash,
    DotsThreeVertical,
    Waveform,
    Plus,
    Download,
    Check,
    UploadSimple,
    Funnel,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import Link from "next/link";
import { formatDateTime, useIsMobileWidth } from "../common/utils";
import {
    WorkspaceShell,
    WorkspaceHeader,
    WorkspaceContent,
} from "@/app/components/workspace/WorkspaceShell";
import { SidebarProvider } from "@/components/ui/sidebar";
import { AppSidebar } from "../components/appSidebar/appSidebar";
import { InlineLoading } from "../components/loading/loading";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from "@/components/ui/dialog";
import { useToast } from "@/components/ui/use-toast";
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
    Pagination,
    PaginationContent,
    PaginationEllipsis,
    PaginationItem,
    PaginationLink,
    PaginationNext,
    PaginationPrevious,
} from "@/components/ui/pagination";

import {
    Command,
    CommandEmpty,
    CommandGroup,
    CommandInput,
    CommandItem,
    CommandList,
} from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { uploadDataForIndexing } from "../common/chatFunctions";
import { getIconFromFilename } from "../common/iconUtils";
import { cn } from "@/lib/utils";
interface AdditionalData {
    file: string;
    source: string;
    compiled: string;
    heading: string;
}

interface SearchResult {
    type: string;
    additional: AdditionalData;
    entry: string;
    score: number;
    "corpus-id": string;
}

interface FileObject {
    file_name: string;
    raw_text: string;
    updated_at: string;
}

function getNoteTypeIcon(source: string) {
    if (source === "notion") {
        return <NotionLogo className="text-muted-foreground" />;
    }
    if (source === "github") {
        return <GithubLogo className="text-muted-foreground" />;
    }
    return <NoteBlank className="text-muted-foreground" />;
}

interface FileCardProps {
    file: FileObject;
    index: number;
    setSelectedFile: (file: string | null) => void;
    setSelectedFileFullText: (file: string | null) => void;
    handleDownload: (fileName: string, content: string) => void;
    handleDelete: (fileName: string) => void;
    isDeleting: boolean;
    selectedFileFullText: string | null;
}

function FileCard({
    file,
    setSelectedFile,
    setSelectedFileFullText,
    handleDownload,
    handleDelete,
    isDeleting,
    selectedFileFullText,
}: FileCardProps) {
    const name = file.file_name.split("/").pop() || file.file_name;
    const folder = file.file_name.slice(0, -name.length);
    const extension = name.match(/\.([a-z0-9]{1,8})$/i)?.[1];

    return (
        <div className={styles.row} title={file.file_name}>
            <Dialog onOpenChange={(open) => !open && setSelectedFile(null)}>
                <DialogTrigger asChild>
                    <button
                        className="flex min-w-0 items-center gap-3 text-left rounded-md hover:text-primary focus-visible:ring-2 ring-ring"
                        onClick={() => {
                            setSelectedFileFullText(null);
                            setSelectedFile(file.file_name);
                        }}
                    >
                        <span className="grid place-items-center shrink-0 rounded-lg bg-accent size-10">
                            {getIconFromFilename(name.toLowerCase(), "size-5 text-primary")}
                        </span>
                        <span className="min-w-0 text-sm">
                            <span className="block font-medium [overflow-wrap:anywhere]">
                                {name}
                            </span>
                            {folder && (
                                <span className="block text-xs text-muted-foreground [overflow-wrap:anywhere]">
                                    {folder}
                                </span>
                            )}
                            <span className="block truncate text-muted-foreground text-xs mt-1">
                                {file.raw_text.slice(0, 100)}
                            </span>
                        </span>
                    </button>
                </DialogTrigger>
                <DialogContent className="w-[94vw] max-w-3xl grid-cols-1 rounded-xl max-h-[92dvh] overflow-auto">
                    <DialogHeader className="pr-6 text-left">
                        <DialogTitle className="flex items-center gap-2 [overflow-wrap:anywhere]">
                            {name}
                            <Button
                                variant="ghost"
                                title="Download as plaintext"
                                aria-label="Download as plaintext"
                                onClick={() => handleDownload(file.file_name, file.raw_text)}
                            >
                                <Download className="size-4" />
                            </Button>
                        </DialogTitle>
                        <DialogDescription className="[overflow-wrap:anywhere]">
                            Document text {folder && " · " + folder}
                        </DialogDescription>
                    </DialogHeader>
                    <ScrollArea className="h-[55dvh] border-t">
                        <div className="whitespace-pre-wrap [overflow-wrap:anywhere] text-sm leading-7 pt-4 pr-4">
                            {selectedFileFullText === null && (
                                <InlineLoading
                                    className="mt-4"
                                    message={"Loading"}
                                    iconClassName="h-5 w-5"
                                />
                            )}
                            {selectedFileFullText}
                        </div>
                    </ScrollArea>
                </DialogContent>
            </Dialog>
            <span className="uppercase text-xs text-muted-foreground">{extension}</span>
            <span className="text-xs text-muted-foreground">
                {file.updated_at && formatDateTime(file.updated_at)}
            </span>
            <DropdownMenu>
                <DropdownMenuTrigger asChild>
                    <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Actions for ${file.file_name}`}
                    >
                        <DotsThreeVertical className="size-5" />
                    </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="max-w-[85vw]">
                    <div className="p-2 text-xs text-muted-foreground [overflow-wrap:anywhere]">
                        {file.file_name}
                    </div>
                    <DropdownMenuItem
                        className="text-destructive focus:text-destructive gap-2"
                        onClick={() => {
                            handleDelete(file.file_name);
                        }}
                    >
                        <Trash className="size-4" />
                        <span>{isDeleting ? "Deleting..." : "Delete"}</span>
                    </DropdownMenuItem>
                </DropdownMenuContent>
            </DropdownMenu>
        </div>
    );
}

interface NoteResultProps {
    note: SearchResult;
    setFocusSearchResult: (note: SearchResult) => void;
}

function Note(props: NoteResultProps) {
    const note = props.note;
    const isFileNameURL = (note.additional.file || "").startsWith("http");
    const fileName = isFileNameURL
        ? note.additional.heading
        : note.additional.file.split("/").pop();

    return (
        <Card className="shadow-none mb-4 [overflow-wrap:anywhere]">
            <CardHeader className="p-5 pb-2">
                <CardTitle className="flex gap-2 items-center text-base">
                    {getNoteTypeIcon(note.additional.source)}
                    {fileName}
                </CardTitle>
            </CardHeader>
            <CardContent>
                <div className="line-clamp-4 text-sm leading-7 whitespace-pre-wrap">
                    {note.entry}
                </div>
                <Button
                    onClick={() => props.setFocusSearchResult(note)}
                    variant={"ghost"}
                    className="p-0 mt-2 text-primary hover:bg-inherit"
                >
                    See content
                    <ArrowRight className="inline ml-2" />
                </Button>
            </CardContent>
            {isFileNameURL && (
                <CardFooter>
                    <a
                        href={note.additional.file}
                        target="_blank"
                        className="underline text-sm bg-muted p-1 rounded-lg text-muted-foreground"
                    >
                        <LinkSimple className="inline m-2" />
                        {note.additional.file}
                    </a>
                </CardFooter>
            )}
        </Card>
    );
}

function focusNote(note: SearchResult) {
    const isFileNameURL = (note.additional.file || "").startsWith("http");
    const fileName = isFileNameURL
        ? note.additional.heading
        : note.additional.file.split("/").pop();

    return (
        <Card className="shadow-none mb-4 [overflow-wrap:anywhere]">
            <CardHeader className="p-5 pb-2">
                <CardTitle className="text-base">{fileName}</CardTitle>
            </CardHeader>
            {isFileNameURL && (
                <CardFooter>
                    <a
                        href={note.additional.file}
                        target="_blank"
                        className="underline text-sm bg-muted p-3 rounded-lg text-muted-foreground flex items-center gap-2"
                    >
                        <LinkSimple className="inline" />
                        {note.additional.file}
                    </a>
                </CardFooter>
            )}
            <CardContent>
                <div className="text-sm leading-7 whitespace-pre-wrap">{note.entry}</div>
            </CardContent>
        </Card>
    );
}

const UploadFiles: React.FC<{
    setUploadedFiles: (files: string[]) => void;
}> = ({ setUploadedFiles }) => {
    const [isDragAndDropping, setIsDragAndDropping] = useState(false);

    const [warning, setWarning] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [uploading, setUploading] = useState(false);
    const fileInputRef = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (!uploading) {
            if (!warning && !error) {
                // Force close the dialog by simulating a click on the escape key
                const event = new KeyboardEvent("keydown", { key: "Escape" });
                document.dispatchEvent(event);
            }
        }
    }, [uploading]);

    function handleDragOver(event: React.DragEvent<HTMLDivElement>) {
        event.preventDefault();
        setIsDragAndDropping(true);
    }

    function handleDragLeave(event: React.DragEvent<HTMLDivElement>) {
        event.preventDefault();
        setIsDragAndDropping(false);
    }

    function handleDragAndDropFiles(event: React.DragEvent<HTMLDivElement>) {
        event.preventDefault();
        setIsDragAndDropping(false);

        if (!event.dataTransfer.files) return;

        uploadFiles(event.dataTransfer.files);
    }

    function openFileInput() {
        if (fileInputRef && fileInputRef.current) {
            fileInputRef.current.click();
        }
    }

    function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
        if (!event.target.files) return;

        uploadFiles(event.target.files);
    }

    function uploadFiles(files: FileList) {
        setError(null);
        setWarning(null);
        uploadDataForIndexing(files, setWarning, setUploading, setError, setUploadedFiles);
    }

    return (
        <Dialog>
            <DialogTrigger asChild>
                <Button className="gap-2">
                    <UploadSimple className="size-5" />
                    Upload files
                </Button>
            </DialogTrigger>
            <DialogContent className="w-[94vw] max-h-[90dvh] overflow-auto rounded-xl">
                <DialogHeader>
                    <DialogTitle>Upload documents</DialogTitle>
                    <DialogDescription>
                        Choose files to add to your research library.
                    </DialogDescription>
                </DialogHeader>
                <div
                    className={`flex flex-col h-full`}
                    onDragOver={handleDragOver}
                    onDragLeave={handleDragLeave}
                    onDrop={handleDragAndDropFiles}
                    onClick={openFileInput}
                >
                    <input
                        type="file"
                        multiple
                        ref={fileInputRef}
                        style={{ display: "none" }}
                        onChange={handleFileChange}
                    />
                    {uploading && (
                        <div role="status" className="p-3 text-sm">
                            Uploading files…
                        </div>
                    )}
                    {warning && (
                        <div className="flex-none p-4 border-b rounded-lg">
                            <div className="flex items-center gap-2">
                                <Lightbulb className="h-6 w-6" />
                                <span>{warning}</span>
                            </div>
                            <Button
                                onClick={() => setWarning(null)}
                                className="mt-2"
                                variant={"ghost"}
                            >
                                Dismiss
                            </Button>
                        </div>
                    )}
                    {error && (
                        <div className="flex-none p-4 border-b rounded-lg">
                            <div className="flex items-center gap-2">
                                <Lightbulb className="h-6 w-6" />
                                <span>{error}</span>
                            </div>
                            <Button
                                onClick={() => setError(null)}
                                className="mt-2"
                                variant={"ghost"}
                            >
                                Dismiss
                            </Button>
                        </div>
                    )}
                    <div
                        className={`flex-none p-4 border-b ${isDragAndDropping ? "border-ring bg-accent" : "bg-secondary"} rounded-lg`}
                    >
                        <div className="flex items-center justify-center w-full h-32 border-2 border-dashed border-input rounded-lg">
                            {isDragAndDropping ? (
                                <div className="flex items-center justify-center w-full h-full">
                                    <Waveform className="h-6 w-6 mr-2" />
                                    <span>Drop files to upload</span>
                                </div>
                            ) : (
                                <div className="flex items-center justify-center w-full h-full">
                                    <Plus className="h-6 w-6 mr-2" />
                                    <button type="button" className="font-medium text-primary">
                                        Choose files or drop them here
                                    </button>
                                </div>
                            )}
                        </div>
                    </div>
                </div>
            </DialogContent>
        </Dialog>
    );
};

interface FileFilterComboBoxProps {
    allFiles: string[];
    onChooseFile: (file: string) => void;
    isMobileWidth: boolean;
    inputText?: string;
    onClose: () => void;
}

function FileFilterComboBox(props: FileFilterComboBoxProps) {
    const [open, setOpen] = useState(false);
    const [value, setValue] = useState(props.inputText || "");
    const [noMatchingFiles, setNoMatchingFiles] = useState(false);
    const [inputText, setInputText] = useState("");

    useEffect(() => {
        if (props.inputText) {
            if (props.inputText === "INITIALIZE") {
                setOpen(true);
                setInputText("");
            } else {
                setInputText(props.inputText);
                if (props.allFiles.includes(props.inputText)) {
                    setValue(props.inputText);
                }
            }
        } else {
            setInputText("");
        }
    }, [props.inputText]);

    useEffect(() => {
        if (inputText && !props.allFiles.includes(inputText)) {
            setNoMatchingFiles(true);
            setValue("");
        } else if (!inputText) {
            setNoMatchingFiles(false);
            setValue("");
        } else {
            setNoMatchingFiles(false);
            setValue(inputText);
        }
    }, [inputText, props.allFiles]);

    useEffect(() => {
        if (!open) {
            props.onClose();
        }
    }, [open]);

    return (
        <Popover open={open || (noMatchingFiles && !!inputText)} onOpenChange={setOpen}>
            <PopoverTrigger asChild>
                <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={open}
                    aria-label="Select file"
                    className="gap-2"
                >
                    {value
                        ? props.isMobileWidth
                            ? "✔️"
                            : "Selected"
                        : props.isMobileWidth
                          ? " "
                          : "Select file"}
                    <Funnel className="opacity-50" />
                </Button>
            </PopoverTrigger>
            <PopoverContent className="w-[200px] p-0">
                <Command>
                    <CommandInput
                        placeholder="Search files..."
                        value={inputText}
                        onInput={(e) => setInputText(e.currentTarget.value)}
                    />
                    <CommandList>
                        <CommandEmpty>No files found.</CommandEmpty>
                        <CommandGroup>
                            {props.allFiles.map((file) => (
                                <CommandItem
                                    key={file}
                                    value={file}
                                    onSelect={(currentValue) => {
                                        setValue(currentValue === value ? "" : currentValue);
                                        setOpen(false);
                                        props.onChooseFile(currentValue);
                                    }}
                                >
                                    {file}
                                    <Check
                                        className={cn(
                                            "ml-auto",
                                            value === file ? "opacity-100" : "opacity-0",
                                        )}
                                    />
                                </CommandItem>
                            ))}
                        </CommandGroup>
                    </CommandList>
                </Command>
            </PopoverContent>
        </Popover>
    );
}

function activatePage(event: React.KeyboardEvent<HTMLAnchorElement>) {
    if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        event.currentTarget.click();
    }
}

export default function Search() {
    const [searchQuery, setSearchQuery] = useState("");
    const [searchResults, setSearchResults] = useState<SearchResult[] | null | "failed">(null);
    const [searchResultsLoading, setSearchResultsLoading] = useState(false);
    const searchInputRef = useRef<HTMLInputElement>(null);
    const [focusSearchResult, setFocusSearchResult] = useState<SearchResult | null>(null);
    const [files, setFiles] = useState<FileObject[]>([]);
    const [error, setError] = useState<string | null>(null);
    const [fileObjectsLoading, setFileObjectsLoading] = useState(true);
    const [allFiles, setAllFiles] = useState<string[]>([]);
    const searchTimeoutRef = useRef<NodeJS.Timeout | null>(null);
    const [selectedFile, setSelectedFile] = useState<string | null>(null);
    const [selectedFileFilter, setSelectedFileFilter] = useState<string | undefined>(undefined);
    const [selectedFileFullText, setSelectedFileFullText] = useState<string | null>(null);
    const [isDeleting, setIsDeleting] = useState(false);
    const [uploadedFiles, setUploadedFiles] = useState<string[]>([]);
    const [pageNumber, setPageNumber] = useState(0);
    const [numPages, setNumPages] = useState(1);

    const { toast } = useToast();

    const isMobileWidth = useIsMobileWidth();

    useEffect(() => {
        // Load all files once on page load
        fetch("/api/content/computer", {
            method: "GET",
            headers: {
                "Content-Type": "application/json",
            },
        })
            .then((response) => response.json())
            .then((data) => {
                setAllFiles(data);
            })
            .catch((error) => {
                console.error("Error loading files:", error);
            });
    }, []);

    useEffect(() => {
        // Replace the file: filter with the selected suggestion
        const fileFilterMatch = searchQuery.match(/file:([^"\s]*|"[^"]*")?/);

        if (fileFilterMatch) {
            const extractedFileFilter = fileFilterMatch[1];
            // Strip the double quotes
            const extractedFileFilterValue = extractedFileFilter?.replace(/"/g, "");

            if (extractedFileFilterValue) {
                setSelectedFileFilter(extractedFileFilterValue);
            } else {
                setSelectedFileFilter("INITIALIZE");
            }
        }
    }, [searchQuery]);

    function handleSearchInputChange(value: string) {
        setSearchQuery(value);

        if (!value.trim()) {
            setSearchResults(null);
            return;
        }

        // Clear previous search timeout
        if (searchTimeoutRef.current) {
            clearTimeout(searchTimeoutRef.current);
        }

        // Debounce search
        if (value.trim()) {
            searchTimeoutRef.current = setTimeout(() => {
                search();
            }, 750);
        }
    }

    function applySuggestion(suggestion: string) {
        // Scrub any existing `file:` filter
        const fileFilterRegex = /file:([^"\s]*|"[^"]*")?/i;
        const searchQueryWithoutFileFilter = searchQuery.replace(fileFilterRegex, "").trim();

        // Prepend the file: filter with the selected suggestion
        const newQuery = `file:"${suggestion}" ${searchQueryWithoutFileFilter}`;
        setSearchQuery(newQuery);
        searchInputRef.current?.focus();
        search();
    }

    function search() {
        if (searchResultsLoading || !searchQuery.trim()) return;

        setSearchResultsLoading(true);

        const apiUrl = `/api/search?q=${encodeURIComponent(searchQuery)}&client=web`;
        fetch(apiUrl, {
            method: "GET",
            headers: {
                "Content-Type": "application/json",
            },
        })
            .then((response) => {
                if (!response.ok) throw new Error("Search failed");
                return response.json();
            })
            .then((data) => setSearchResults(data))
            .catch(() => setSearchResults("failed"))
            .finally(() => setSearchResultsLoading(false));
    }

    const fetchFiles = async (currentPageNumber: number) => {
        try {
            const url = `/api/content/files?page=${currentPageNumber}`;
            const response = await fetch(url);
            if (!response.ok) throw new Error("Failed to fetch files");

            const filesData = await response.json();
            const filesList = filesData.files;
            const totalPages = filesData.num_pages;

            setNumPages(totalPages);

            if (Array.isArray(filesList)) {
                setFiles(filesList.toSorted());
            }
        } catch (error) {
            setError("Failed to load files");
            console.error("Error fetching files:", error);
        } finally {
            setFileObjectsLoading(false);
        }
    };

    useEffect(() => {
        fetchFiles(pageNumber);
    }, [pageNumber]);

    const fetchSpecificFile = async (fileName: string, signal: AbortSignal) => {
        try {
            const response = await fetch(
                `/api/content/file?file_name=${encodeURIComponent(fileName)}`,
                { signal },
            );
            if (!response.ok) throw new Error("Failed to fetch file");

            const file = await response.json();
            if (!signal.aborted) setSelectedFileFullText(file.raw_text ?? "");
        } catch (error) {
            if (signal.aborted) return;
            setSelectedFileFullText("Failed to load file");
            console.error("Error fetching file:", error);
        }
    };

    const handleDownload = (fileName: string, content: string) => {
        const blob = new Blob([content], { type: "text/plain" });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${fileName.split("/").pop()}.txt`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
    };

    useEffect(() => {
        if (selectedFile) {
            const controller = new AbortController();
            fetchSpecificFile(selectedFile, controller.signal);
            return () => controller.abort();
        }
    }, [selectedFile]);

    useEffect(() => {
        fetchFiles(pageNumber);
    }, []);

    useEffect(() => {
        if (uploadedFiles.length > 0) {
            setPageNumber(0);
            fetchFiles(0);
        }
    }, [uploadedFiles]);

    const handleDelete = async (fileName: string) => {
        setIsDeleting(true);
        try {
            const response = await fetch(
                `/api/content/file?filename=${encodeURIComponent(fileName)}`,
                {
                    method: "DELETE",
                },
            );
            if (!response.ok) throw new Error("Failed to delete file");
            toast({
                title: "File deleted",
                description: `File ${fileName} has been deleted`,
                variant: "default",
            });

            // Refresh files list
            fetchFiles(pageNumber);
        } catch (error) {
            toast({
                title: "Error deleting file",
                description: `Failed to delete file ${fileName}`,
                variant: "destructive",
            });
        } finally {
            setIsDeleting(false);
        }
    };

    return (
        <SidebarProvider>
            <AppSidebar conversationId={""} />
            <WorkspaceShell>
                <WorkspaceHeader title="Knowledge Library" mobile={isMobileWidth} />
                <WorkspaceContent>
                    <div className={styles.searchLayout}>
                        <div className="w-full">
                            <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
                                <div>
                                    <h1 className="text-[28px] font-semibold tracking-tight">
                                        Your research library
                                    </h1>
                                    <p className="mt-1 text-sm text-muted-foreground">
                                        Search your documents and explore matching passages.
                                    </p>
                                </div>
                                {searchResults === null && (
                                    <UploadFiles setUploadedFiles={setUploadedFiles} />
                                )}
                            </div>
                            <div>
                                <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-card p-2 focus-within:border-ring">
                                    <div className="relative flex-1 min-w-[min(100%,16rem)]">
                                        <Input
                                            autoFocus={true}
                                            className="border-none bg-transparent pl-3 shadow-none focus-visible:ring-0 focus-visible:ring-offset-0"
                                            onChange={(e) =>
                                                handleSearchInputChange(e.currentTarget.value)
                                            }
                                            onKeyDown={(e) => {
                                                if (e.key === "Enter") {
                                                    search();
                                                }
                                            }}
                                            ref={searchInputRef}
                                            type="search"
                                            aria-label="Search documents"
                                            placeholder="Search your research documents…"
                                            value={searchQuery}
                                        />
                                    </div>
                                    <div id="actions" className="flex gap-2 ml-auto">
                                        <FileFilterComboBox
                                            allFiles={allFiles}
                                            onChooseFile={(file) => applySuggestion(file)}
                                            isMobileWidth={isMobileWidth}
                                            inputText={selectedFileFilter}
                                            onClose={() => searchInputRef.current?.focus()}
                                        />
                                        <Button
                                            className="gap-2 text-primary bg-accent"
                                            variant={"ghost"}
                                            onClick={() => search()}
                                        >
                                            <MagnifyingGlass className="h-4 w-4" />
                                            <span>Find</span>
                                        </Button>
                                    </div>
                                </div>
                                {!searchResultsLoading &&
                                    searchResults !== null &&
                                    (!Array.isArray(searchResults) ||
                                        searchResults.length === 0) && (
                                        <div
                                            role="status"
                                            className="my-6 p-8 text-center border rounded-xl bg-card text-sm"
                                        >
                                            {Array.isArray(searchResults)
                                                ? "No matching documents found."
                                                : "Unable to display search results."}
                                            <Button
                                                variant="link"
                                                onClick={() => handleSearchInputChange("")}
                                            >
                                                Clear search
                                            </Button>
                                        </div>
                                    )}
                                {searchResultsLoading && (
                                    <div className="mt-4 flex items-center justify-center">
                                        <InlineLoading
                                            className="mt-4"
                                            message={"Searching"}
                                            iconClassName="h-5 w-5"
                                        />
                                    </div>
                                )}
                                {focusSearchResult && (
                                    <div className="mt-4">
                                        <Button
                                            onClick={() => setFocusSearchResult(null)}
                                            className="mb-4"
                                            variant={"outline"}
                                        >
                                            <ArrowLeft className="inline mr-2" />
                                            Back
                                        </Button>
                                        {focusNote(focusSearchResult)}
                                    </div>
                                )}
                                {!focusSearchResult &&
                                    !searchResultsLoading &&
                                    Array.isArray(searchResults) &&
                                    searchResults.length > 0 && (
                                        <div className="mt-5 min-w-0">
                                            <Button
                                                onClick={() => handleSearchInputChange("")}
                                                className="mb-4"
                                                variant={"outline"}
                                            >
                                                <ArrowLeft className="inline mr-2" />
                                                See All
                                            </Button>
                                            <ScrollArea className="h-[70vh] pr-3">
                                                {searchResults.map((result, index) => {
                                                    return (
                                                        <Note
                                                            key={result["corpus-id"]}
                                                            note={result}
                                                            setFocusSearchResult={
                                                                setFocusSearchResult
                                                            }
                                                        />
                                                    );
                                                })}
                                            </ScrollArea>
                                        </div>
                                    )}
                                {!searchResultsLoading &&
                                    searchResults === null &&
                                    !searchQuery.trim() && (
                                        <div className="w-full mt-4">
                                            {fileObjectsLoading && (
                                                <div className="mt-4 flex items-center justify-center">
                                                    <InlineLoading
                                                        className="mt-4"
                                                        message={"Loading"}
                                                        iconClassName="h-5 w-5"
                                                    />
                                                </div>
                                            )}
                                            {error && (
                                                <div role="alert" className="text-destructive">
                                                    {error}
                                                </div>
                                            )}

                                            {!searchResults &&
                                                !fileObjectsLoading &&
                                                !error &&
                                                files.length === 0 && (
                                                    <Card className="flex flex-col items-center justify-center border-none shadow-none">
                                                        <CardHeader className="flex flex-col items-center justify-center">
                                                            <CardDescription className="border-muted-foreground border w-fit rounded-lg mb-2 text-center text-lg p-4">
                                                                <FileDashed
                                                                    weight="fill"
                                                                    className="text-muted-foreground h-10 w-10"
                                                                />
                                                            </CardDescription>
                                                            <CardTitle className="text-center">
                                                                No documents to show
                                                            </CardTitle>
                                                        </CardHeader>
                                                        <CardContent>
                                                            <div className="text-muted-foreground items-center justify-center text-center flex">
                                                                Upload files to search your
                                                                documents here.
                                                            </div>
                                                            <Link
                                                                href="https://docs.khoj.dev/data-sources/share_your_data"
                                                                className="no-underline"
                                                            >
                                                                <div className="mt-4 text-center text-secondary-foreground bg-secondary w-fit m-auto p-2 rounded-lg">
                                                                    Learn More
                                                                </div>
                                                            </Link>
                                                        </CardContent>
                                                    </Card>
                                                )}

                                            <div className={styles.documents}>
                                                {files.length > 0 && (
                                                    <div className={styles.columns}>
                                                        <span>Document name</span>
                                                        <span>Type</span>
                                                        <span>Last updated</span>
                                                        <span className="sr-only">Actions</span>
                                                    </div>
                                                )}
                                                {files.map((file, index) => (
                                                    <FileCard
                                                        key={index}
                                                        file={file}
                                                        index={index}
                                                        setSelectedFile={setSelectedFile}
                                                        setSelectedFileFullText={
                                                            setSelectedFileFullText
                                                        }
                                                        handleDownload={handleDownload}
                                                        handleDelete={handleDelete}
                                                        isDeleting={isDeleting}
                                                        selectedFileFullText={selectedFileFullText}
                                                    />
                                                ))}
                                            </div>

                                            <Pagination>
                                                <PaginationContent className="p-0 my-4 flex-wrap justify-center">
                                                    {/* Show prev button if not on first page */}
                                                    {pageNumber > 0 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationPrevious
                                                                role="button"
                                                                tabIndex={0}
                                                                onKeyDown={activatePage}
                                                                onClick={() =>
                                                                    setPageNumber(pageNumber - 1)
                                                                }
                                                            />
                                                        </PaginationItem>
                                                    )}

                                                    {/* Show first page if not on first two pages */}
                                                    {pageNumber > 1 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationLink
                                                                role="button"
                                                                tabIndex={0}
                                                                onKeyDown={activatePage}
                                                                onClick={() => setPageNumber(0)}
                                                            >
                                                                1
                                                            </PaginationLink>
                                                        </PaginationItem>
                                                    )}

                                                    {/* Show ellipsis if there's a gap */}
                                                    {pageNumber > 2 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationEllipsis />
                                                        </PaginationItem>
                                                    )}

                                                    {/* Show previous page if not on first page */}
                                                    {pageNumber > 0 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationLink
                                                                role="button"
                                                                tabIndex={0}
                                                                onKeyDown={activatePage}
                                                                onClick={() =>
                                                                    setPageNumber(pageNumber - 1)
                                                                }
                                                            >
                                                                {pageNumber}
                                                            </PaginationLink>
                                                        </PaginationItem>
                                                    )}

                                                    {/* Current page */}
                                                    <PaginationItem className="list-none">
                                                        <PaginationLink isActive>
                                                            {pageNumber + 1}
                                                        </PaginationLink>
                                                    </PaginationItem>

                                                    {/* Show next page if not on last page */}
                                                    {pageNumber < numPages - 1 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationLink
                                                                role="button"
                                                                tabIndex={0}
                                                                onKeyDown={activatePage}
                                                                onClick={() =>
                                                                    setPageNumber(pageNumber + 1)
                                                                }
                                                            >
                                                                {pageNumber + 2}
                                                            </PaginationLink>
                                                        </PaginationItem>
                                                    )}

                                                    {/* Show ellipsis if there's a gap before last page */}
                                                    {pageNumber < numPages - 3 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationEllipsis />
                                                        </PaginationItem>
                                                    )}

                                                    {/* Show last page if not on last two pages */}
                                                    {pageNumber < numPages - 2 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationLink
                                                                role="button"
                                                                tabIndex={0}
                                                                onKeyDown={activatePage}
                                                                onClick={() =>
                                                                    setPageNumber(numPages - 1)
                                                                }
                                                            >
                                                                {numPages}
                                                            </PaginationLink>
                                                        </PaginationItem>
                                                    )}

                                                    {/* Show next button if not on last page */}
                                                    {pageNumber < numPages - 1 && (
                                                        <PaginationItem className="list-none">
                                                            <PaginationNext
                                                                role="button"
                                                                tabIndex={0}
                                                                onKeyDown={activatePage}
                                                                onClick={() =>
                                                                    setPageNumber(pageNumber + 1)
                                                                }
                                                            />
                                                        </PaginationItem>
                                                    )}
                                                </PaginationContent>
                                            </Pagination>
                                        </div>
                                    )}
                            </div>
                        </div>
                    </div>
                </WorkspaceContent>
            </WorkspaceShell>
        </SidebarProvider>
    );
}
