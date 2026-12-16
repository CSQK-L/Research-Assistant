import { Books, Code, FileMagnifyingGlass, PenNib } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";

const prompts = [
    {
        title: "Paper Analysis",
        description: "Understand a paper's methods, contributions, and limitations.",
        icon: FileMagnifyingGlass,
        prompt: `Analyze the following paper from the perspectives of research background, problem definition, core methodology, main contributions, experimental evidence, and limitations.

Distinguish the claims made by the authors from conclusions supported by the available evidence.

Paper or document:`,
    },
    {
        title: "Literature Review",
        description: "Organize research directions and compare existing studies.",
        icon: Books,
        prompt: `Help me conduct a literature review on the following research topic.

Organize the available studies by research direction, compare their assumptions and methodologies, summarize their findings and limitations, and identify possible research gaps.

Clearly distinguish verified references from information that cannot be confirmed.

Research topic:`,
    },
    {
        title: "Code Analysis",
        description: "Explore algorithms, implementations, and technical details.",
        icon: Code,
        prompt: `Analyze the following code or algorithm in detail.

Explain its purpose, architecture, execution flow, important data structures, computational complexity, and potential limitations.

Code or algorithm:`,
    },
    {
        title: "Academic Writing",
        description: "Improve clarity, structure, and academic rigor.",
        icon: PenNib,
        prompt: `Review the following academic text.

Improve its clarity, logical structure, terminology, and academic writing style while preserving its original technical meaning.

Do not introduce unsupported claims, fabricated experimental results, or unverified citations.

Text:`,
    },
];

export function ResearchPrompts({ onInsert }: { onInsert: (prompt: string) => void }) {
    return (
        <section
            aria-label="Research templates"
            className="mt-6 grid grid-cols-[repeat(auto-fit,minmax(min(100%,17rem),1fr))] gap-3"
        >
            {prompts.map(({ title, description, prompt, icon: Icon }) => (
                <Button
                    key={title}
                    type="button"
                    variant="outline"
                    className="h-auto items-start justify-start gap-3 whitespace-normal rounded-xl border-border bg-card p-4 text-left text-foreground hover:border-ring motion-reduce:transition-none"
                    onClick={() => onInsert(prompt)}
                >
                    <span className="rounded-lg bg-accent p-2 text-accent-foreground">
                        <Icon aria-hidden className="size-5" />
                    </span>
                    <span>
                        <span className="block text-[15px] font-semibold">{title}</span>
                        <span className="mt-1 block font-normal text-muted-foreground">
                            {description}
                        </span>
                    </span>
                </Button>
            ))}
        </section>
    );
}
