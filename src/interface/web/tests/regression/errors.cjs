const fs = require("fs"),
    path = require("path"),
    { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright");
const user = {
    username: "Demo",
    given_name: "Sam",
    is_active: true,
    enabled_content_source: { computer: true },
    chat_model_options: [],
    voice_model_options: [],
    paint_model_options: [],
    search_model_options: [],
    subscription_state: "unsubscribed",
    billing_enabled: false,
};
const agent = {
    name: "Khoj",
    slug: "khoj",
    icon: "Lightbulb",
    color: "orange",
    persona: "Sample",
    input_tools: [],
    output_modes: [],
    files: [],
    privacy_level: "public",
};
const sessions = Array.from({ length: 14 }, (_, i) => ({
    slug: i ? "Study " + i : "Long conversation ".repeat(15),
    conversation_id: "" + (i + 1),
    updated: new Date().toISOString(),
    created: new Date().toISOString(),
    agent_name: "Khoj",
}));
(async () => {
    const b = await chromium.launch({
        channel: process.env.CHANNEL || "msedge",
        headless: true,
        args: ["--disable-background-networking"],
    });
    console.log(b.version());
    try {
        for (const stage of [process.argv[2]]) {
            const root = path.resolve(stage),
                p = await b.newPage({
                    viewport: { width: 1440, height: 900 },
                    serviceWorkers: "block",
                });
            let errors = [],
                delay = 0;
            p.setDefaultTimeout(3000);
            const docs = [
                "Research Survey.pdf",
                "A&B.md",
                "Research#1.pdf",
                "文献综述.pdf",
                "paper(2026).pdf",
                "folder-a/Research.pdf",
                "folder-b/Research.pdf",
                "Notes.txt",
                "<img onerror=alert(1)>.org",
                "FieldStudy".repeat(14) + ".docx",
                ...Array.from({ length: 15 }, (_, i) => "Results " + i + ".md"),
            ];
            const profiles = [
                "Research Assistant",
                "Methods review",
                "Field notes",
                "Writing lab",
                "Quantitative methods",
                "Experimental design",
                "Literature review",
            ].map((name, i) => ({
                ...agent,
                ...(i ? { name, slug: "a" + i } : {}),
                creator: i === 1 || i === 2 ? "Demo" : "Team",
                privacy_level: i === 1 ? "private" : "public",
                color: ["orange", "blue", "green", "rose", "violet", "amber", "cyan"][i],
                chat_model: i === 2 ? "Model B" : "Model A",
                persona: [
                    "Explore questions across your documents and the web.",
                    "Check assumptions, identify confounders and suggest sensitivity analyses.",
                    "Organize field observations into dated summaries with open questions.",
                    "Review a draft for clarity, argument structure and consistent terminology.",
                    "Compare statistical models and interpret estimates.",
                    "Develop controls and evaluate sampling strategies.",
                    "Synthesize findings across studies. ".repeat(60),
                ][i],
                files: i === 1 ? [docs[5]] : undefined,
                input_tools: i === 1 ? ["notes"] : [],
                output_modes: i === 1 ? ["text"] : [],
            }));
            Object.assign(user, {
                selected_chat_model_config: 1,
                chat_model_options: [1, 2].map((id) => ({
                    id,
                    name: id === 1 ? "Model A" : "Model B",
                    tier: "free",
                })),
            });
            let fail = 0,
                events = [];
            await p.routeWebSocket("**/*", () => {});
            await p.route("**/*", async (r) => {
                const req = r.request(),
                    url = new URL(req.url()),
                    u = url.pathname,
                    m = req.method();
                if (url.origin !== "https://workspace.invalid") return r.abort();
                if (m !== "GET" && !u.startsWith("/api/")) {
                    process.exitCode = 1;
                    return r.abort();
                }
                if (u.startsWith("/api/") || u.startsWith("/auth/")) {
                    let event = m + " " + u + url.search;
                    events.push(event);
                    if (m === "PATCH") {
                        const body = req.postDataBuffer().toString();
                        if (!body.includes('name="files"') || !body.includes("Sample"))
                            process.exitCode = 1;
                    }
                    let page = Number(url.searchParams.get("page")),
                        name = url.searchParams.get("file_name");
                    const map = {
                        "/api/settings": user,
                        "/api/v1/user": user,
                        "/api/chat/sessions": m === "POST" ? { conversation_id: "42" } : sessions,
                        "/api/agents": profiles,
                        "/api/agents/options": {
                            input_tools: { notes: "Search documents", online: "Search the web" },
                            output_modes: { text: "Generate text", image: "Generate images" },
                        },
                        "/api/content/computer": docs,
                        "/api/content/files": {
                            files: docs
                                .slice(10 * page, 10 * page + 10)
                                .map((file_name, i) => ({
                                    file_name,
                                    raw_text:
                                        "Study design and sampling methods for longitudinal data.",
                                    updated_at: new Date(Date.UTC(2026, 10, 24 - i)).toISOString(),
                                })),
                            num_pages: 3,
                        },
                        "/api/content/file": {
                            id: 1,
                            file_name: name,
                            raw_text:
                                name +
                                "\n\nDocument extract\n<img src=x onerror=alert(1)>\n" +
                                "Measurements were recorded at regular intervals.\n".repeat(70),
                        },
                        "/api/search": [0, 1].map((i) => ({
                            "corpus-id": i + "",
                            entry: [
                                "Across paired observations, the treatment effect remained stable after adjustment for age and baseline measurements.",
                                "Sensitivity analysis with a smaller sample produced a wider interval around the estimate.",
                            ][i],
                            additional: { file: docs[0], source: "computer" },
                        })),
                    };
                    if (u === "/api/content/file" && delay && name === docs[0])
                        await p.waitForTimeout(delay);
                    if (
                        m !== "GET" &&
                        !["PATCH /api/content", "DELETE /api/agents/a1"].includes(m + " " + u)
                    ) {
                        console.log("unexpected", m, u);
                        process.exitCode = 1;
                        return r.abort();
                    }
                    if (
                        fail &&
                        (m !== "GET" ||
                            ["/api/search", "/api/content/file", "/api/agents/missing"].includes(u))
                    )
                        return fail === 999
                            ? r.abort()
                            : r.fulfill({ status: fail, body: "denied" });
                    if (u === "/api/content" && m === "PATCH")
                        return r.fulfill({ body: "accepted" });
                    if (!(u in map)) {
                        console.log("unmapped", u);
                        return r.fulfill({ status: 404, json: {} });
                    }
                    return r.fulfill({ json: map[u] });
                }
                const f = u.endsWith(".txt")
                    ? "/interface/built" + u
                    : u.startsWith("/static/")
                      ? u
                      : u.startsWith("/_next/")
                        ? "/static" + u
                        : u === "/home"
                          ? "/interface/web/home/index.html"
                          : u === "/server/error"
                            ? "/interface/web/error.html"
                            : u.startsWith("/home/")
                              ? "/interface/web" + u
                              : "/interface/built" +
                                (u.startsWith("/share/chat/") ? "/share/chat" : u) +
                                "/index.html";
                const file = path.join(root, f);
                if (!file.startsWith(root + path.sep) || !fs.existsSync(file))
                    return r.fulfill({ status: 404, body: "not found" });
                return r.fulfill({ path: file });
            });
            p.on("pageerror", (e) => console.log("error", e.message.slice(0, 130)));
            p.on("dialog", (d) => {
                console.log("ALERT");
                d.dismiss();
            });
            const wait = (n = 300) => p.waitForTimeout(n),
                go = async (u) => {
                    await p.goto("https://workspace.invalid/" + u, { timeout: 15000 });
                    await wait(600);
                },
                t = (s) => p.getByText(s, { exact: true }).first(),
                click = (s) => t(s).click(),
                esc = async () => {
                    await p.keyboard.press("Escape");
                    await wait(210);
                },
                dialog = p.locator("[role=dialog]").last();
            const search = async (q) => {
                await p.locator("input[type=search]").fill(q);
                await p.keyboard.press("Enter");
                await wait();
            };
            const upload = () =>
                p
                    .getByText(/^(Upload files|Add Documents)$/)
                    .first()
                    .click();
            const card = () => t("Methods review").locator("xpath=ancestor::h3"),
                menu = () => card().locator("button").nth(1).click();
            let failed = 0;
            const check = (k, v) => {
                console.log(k, v);
                if (!v) failed++;
            };
            p.on("pageerror", (e) => errors.push(e.name));
            await go("search");
            for (const code of [999, 500, 200]) {
                fail = code;
                await search("trial" + code);
                await wait(800);
                check(
                    "search " + code,
                    await p
                        .getByText(/Unable to display search results|Search failed/)
                        .first()
                        .isVisible(),
                );
                await go("search");
            }
            for (const code of [0, 0, 401, 403, 404, 500, 999]) {
                fail = code;
                await click("Research Survey.pdf");
                await wait();
                check(
                    "preview " + code,
                    (await dialog.innerText()).includes(
                        code ? "Failed to load file" : "Document extract",
                    ),
                );
                await esc();
            }
            fail = 0;
            delay = 1400;
            await click(docs[0]);
            await wait(100);
            await esc();
            await click(docs[1]);
            await wait(1600);
            check(
                "slow preview",
                (await dialog.innerText()).includes(docs[1] + "\n\nDocument extract"),
            );
            await esc();
            for (const code of [400, 403, 413, 429, 500, 999, 0]) {
                fail = code;
                await upload();
                events = [];
                await p
                    .locator("input[type=file]")
                    .last()
                    .setInputFiles({
                        name: "test.md",
                        mimeType: "text/markdown",
                        buffer: Buffer.from("Sample"),
                    });
                await wait(500);
                check(
                    "upload " + code,
                    events.filter((x) => x.startsWith("PATCH")).length === 1 &&
                        (code
                            ? (await dialog.isVisible()) &&
                              (await dialog.innerText()).includes("Error uploading file") &&
                              !events.some((x) => x.includes("files?page"))
                            : !(await dialog.isVisible())),
                );
                if (await dialog.isVisible()) await esc();
            }
            for (const code of [403, 404, 999]) {
                fail = code;
                await go("agents?agent=missing");
                check(
                    "deep " + code,
                    !errors.length &&
                        !(await dialog.isVisible()) &&
                        (await p
                            .getByText(/Unable to open agent/)
                            .first()
                            .isVisible()),
                );
            }
            fail = 0;
            await go("agents");
            events = [];
            fail = 500;
            await menu();
            await click("Delete");
            await wait();
            check(
                "delete",
                events.filter((x) => x.startsWith("DELETE")).length === 1 &&
                    !events.includes("GET /api/agents") &&
                    (await p
                        .getByText(/Unable to delete agent/)
                        .first()
                        .isVisible()),
            );
            fail = 0;
            await go("agents?agent=a1");
            await dialog.getByRole("tab").nth(2).click();
            await click("1 files selected");
            fail = 500;
            events = [];
            await p
                .locator("input[type=file]")
                .last()
                .setInputFiles({
                    name: "sample.md",
                    mimeType: "text/markdown",
                    buffer: Buffer.from("Sample"),
                });
            await wait(650);
            check(
                "agent upload",
                events.filter((e) => e.startsWith("PATCH /api/content")).length === 1 &&
                    (await p
                        .getByText(/Error uploading file/)
                        .first()
                        .isVisible()),
            );
            if (failed) process.exitCode = 1;
        }
    } finally {
        await b.close();
    }
})();
