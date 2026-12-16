import { BRAND } from "@/app/common/brand";
import { cn } from "@/lib/utils";

interface BrandMarkProps {
    variant?: "icon" | "wordmark";
    className?: string;
    decorative?: boolean;
}

export function BrandMark({ variant = "icon", className, decorative }: BrandMarkProps) {
    const wordmark = variant === "wordmark";
    return (
        <span
            role={decorative ? undefined : "img"}
            aria-label={decorative ? undefined : BRAND.name}
            aria-hidden={decorative}
            className={cn(
                "inline-flex items-center text-primary",
                wordmark ? "gap-2 text-base font-semibold tracking-tight" : "size-6",
                className,
            )}
        >
            <svg
                viewBox="0 0 32 32"
                aria-hidden="true"
                className={wordmark ? "size-7 shrink-0" : "w-full h-auto"}
                fill="currentColor"
            >
                <path
                    d="M6 12 19 5 26 19 13 27 6 12 26 19M13 27 19 5"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.2"
                />
                <circle cx="6" cy="12" r="4" />
                <circle cx="19" cy="5" r="4" />
                <circle cx="26" cy="19" r="4" />
                <circle cx="13" cy="27" r="4" />
            </svg>
            {wordmark && <span className="truncate">{BRAND.name}</span>}
        </span>
    );
}
