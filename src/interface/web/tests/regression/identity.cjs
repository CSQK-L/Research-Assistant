const { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright"),
    path = require("path"),
    fs = require("fs"),
    assert = require("node:assert/strict");
const targets = [
    "A&B.md",
    "Research#1.pdf",
    "Research Survey.pdf",
    "文献综述.pdf",
    "paper(2026).pdf",
    "A+B.md",
    "100%Results.pdf",
    "literal%20name.pdf",
    "query?name.txt",
    "x=y.md",
    "folder-a/Research.pdf",
    "folder-b/Research.pdf",
];
(async () => {
    const b = await chromium.launch({ channel: process.env.CHANNEL || "msedge" });
    try {
        const p = await b.newPage({ serviceWorkers: "block" }),
            root = path.resolve(process.argv[2]);
        p.setDefaultTimeout(5000);
        await p.routeWebSocket("**/*", () => {});
        let files = [...targets, "A", "A.md", "B.md", "Research"],
            calls = [],
            current,
            fail = 0;
        await p.route("**/*", (r) => {
            const url = new URL(r.request().url()),
                u = url.pathname,
                m = r.request().method();
            if (url.origin !== "https://workspace.invalid") return r.abort();
            if (u === "/api/content/file") {
                const key = m === "GET" ? "file_name" : "filename",
                    name = url.searchParams.get(key);
                calls.push([m, name, url.searchParams.size, url.hash]);
                if (name !== current || !files.includes(name))
                    return r.fulfill({ status: 404, json: {} });
                if (m === "DELETE") files = files.filter((x) => x !== name);
                return r.fulfill({ json: { file_name: name, raw_text: "Body " + name } });
            }
            if (m !== "GET") {
                console.error("unexpected", m, u);
                process.exitCode = 1;
                return r.abort();
            }
            if (u === "/api/content/files")
                return r.fulfill({
                    json: {
                        files: files.map((file_name) => ({ file_name, raw_text: "sample" })),
                        num_pages: 1,
                    },
                });
            if (
                u.startsWith("/api/") &&
                ![
                    "/api/settings",
                    "/api/v1/user",
                    "/api/content/computer",
                    "/api/chat/sessions",
                ].includes(u)
            ) {
                console.log("unmapped", u);
                return r.fulfill({ status: 404, json: {} });
            }
            if (u.startsWith("/api/"))
                return r.fulfill({
                    json: ["/api/settings", "/api/v1/user"].includes(u)
                        ? {
                              username: "Demo",
                              is_active: true,
                              enabled_content_source: { computer: true },
                              chat_model_options: [],
                          }
                        : [],
                });
            const file = path.join(
                root,
                u.endsWith(".txt")
                    ? "/interface/built" + u
                    : u.startsWith("/static/")
                      ? u
                      : u.startsWith("/_next/")
                        ? "/static" + u
                        : "/interface/built" + u + "/index.html",
            );
            if (!file.startsWith(root + path.sep) || !fs.existsSync(file)) {
                console.log("missing", u);
                return r.fulfill({ status: 404 });
            }
            return r.fulfill({ path: file });
        });
        for (const route of ["search/", "search"]) {
            await p.goto("https://workspace.invalid/" + route, { timeout: 20000 });
            try {
                await p.getByTitle("A&B.md", { exact: true }).first().waitFor();
                console.log(route, "loaded");
            } catch {
                console.log(route, "failed");
                fail++;
            }
        }
        for (current of targets) {
            calls = [];
            const row = p.locator('[title="' + current + '"]').first();
            await row.locator("button").first().click();
            await p.waitForTimeout(200);
            await p.keyboard.press("Escape");
            await row.locator("[aria-haspopup=menu]").click();
            await p.getByText("Delete", { exact: true }).first().click();
            await p.waitForTimeout(300);
            console.log(current, calls);
            try {
                assert.deepEqual(
                    calls,
                    ["GET", "DELETE"].map((m) => [m, current, 1, ""]),
                );
                assert(!files.includes(current));
                await row.waitFor({ state: "hidden" });
            } catch {
                fail++;
            }
        }
        assert.equal(fail, 0);
        assert.deepEqual(files, ["A", "A.md", "B.md", "Research"]);
    } finally {
        await b.close();
    }
})();
