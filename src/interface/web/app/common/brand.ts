import type { Metadata } from "next";

export const BRAND = {
    name: "Research Assistant",
    shortName: "Research AI",
    subtitle: "Personal Research Workspace",
    description:
        "A personal AI research assistant for knowledge discovery, academic research, and scientific writing.",
    assets: "/static/assets/brand",
} as const;

export function pageTitle(section?: string) {
    return section ? `${BRAND.name} — ${section}` : BRAND.name;
}

export function pageMetadata(section?: string): Metadata {
    const title = pageTitle(section);
    return {
        title,
        applicationName: BRAND.name,
        description: BRAND.description,
        keywords: ["academic research", "knowledge discovery", "scientific writing", "AI"],
        icons: {
            icon: `${BRAND.assets}/favicon.ico`,
            apple: `${BRAND.assets}/icon-256.png`,
        },
        manifest: "/static/khoj.webmanifest",
        openGraph: { siteName: BRAND.name, title, description: BRAND.description, type: "website" },
    };
}

// Display only. Session summaries without an agent slug cannot establish identity.
type AgentIdentity = { slug?: string; name?: string };

export function isDefaultAgent(agent?: AgentIdentity | null) {
    return agent?.slug === "khoj" && agent.name === "Khoj";
}

export function agentLabel(agent: AgentIdentity) {
    return isDefaultAgent(agent) ? BRAND.name : agent.name;
}
