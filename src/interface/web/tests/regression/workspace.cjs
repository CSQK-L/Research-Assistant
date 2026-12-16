const { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright"),
    path = require("path"),
    fs = require("fs"),
    assert = require("node:assert/strict");
const root = path.resolve(process.argv[2]),
    mode = process.argv[3] || "all",
    screens = path.resolve(process.argv[4] || "shots");
fs.mkdirSync(screens, { recursive: true });
const user = {
    username: "Demo",
    email: "demo@example.invalid",
    given_name: "Sam",
    is_active: true,
    enabled_content_source: { computer: true },
    enable_memory: true,
    server_memory_mode: "enabled_default_on",
    subscription_state: "unsubscribed",
    billing_enabled: false,
    search_model_options: [],
};
for (const kind of ["chat", "paint", "voice"]) {
    user[kind + "_model_options"] = [1, 2].map((id) => ({
        id,
        name: kind + " " + id,
        tier: "free",
    }));
    user["selected_" + kind + "_model_config"] = 1;
}
const agent = {
    name: "Khoj",
    slug: "khoj",
    color: "orange",
    icon: "Lightbulb",
    persona: "Research",
    input_tools: [],
    output_modes: [],
    files: [],
    privacy_level: "public",
};
const sample = [
    "What can change an effect estimate?",
    "## Sensitivity analysis\n\nCompare estimates with and without adjustment for baseline differences.\n\n- Check missing values\n- Report confidence intervals\n\n```python\nprint(42)\n```",
].map((message, i) => ({
    message,
    by: i ? "khoj" : "you",
    turnId: "alpha",
    codeContext: {},
    onlineContext: {},
    intent: { query: "sample" },
    created: new Date().toISOString(),
    context: i ? [{ file: "Methods.md", compiled: "Study design" }] : [],
}));
(async () => {
    const b = await chromium.launch({ channel: process.env.CHANNEL || "msedge" });
    try {
        const p = await b.newPage({
            viewport: { width: 1440, height: 900 },
            serviceWorkers: "block",
        });
        console.log("browser", b.version());
        p.setDefaultTimeout(5500);
        const pause = (ms = 450) => p.waitForTimeout(ms),
            t = (s) => p.getByText(s, { exact: true }).first(),
            click = (s) => t(s).click(),
            dialog = p.getByRole("dialog").last(),
            esc = async () => {
                await p.keyboard.press("Escape");
                await pause();
            },
            shot = async (name) => {
                await pause();
                await p.screenshot({ path: path.join(screens, name + ".png"), timeout: 12000 });
            };
        let guest = false,
            owner = false,
            revoked = false,
            status = 0,
            events = [],
            tasks = [
                {
                    id: 37,
                    subject: "Weekly methods digest",
                    scheduling_request:
                        "Summarize recent papers on causal inference and highlight changes in study design.",
                    crontime: "0 9 * * 1",
                    next: "",
                    query_to_run: "Review",
                },
            ],
            mem = [
                { id: 42, raw: "Use SI units" },
                { id: 86, raw: "Include confidence intervals" },
            ],
            keys = [];
        const go = async (u) => {
            await p.goto("https://workspace.invalid/" + u, { timeout: 25000 });
            await pause(1300);
        };
        const check = async (name, f) => {
            events = [];
            try {
                await f();
                console.log(name, "PASS");
            } catch (e) {
                console.log(name, "FAIL", e.message.split("\n")[0]);
                process.exitCode = 1;
                await esc();
            } finally {
                console.log(name, events.join("|"));
                status = 0;
            }
        };
        p.on("pageerror", (e) =>
            console.log("pageerror", e.name, mode === "guest" ? e.message : ""),
        );
        await p.routeWebSocket("**/*", (ws) => {
            events.push("socket");
            ws.onMessage((raw) => {
                events.push("send");
                if (mode !== "copy" || JSON.parse(raw).q !== "code sample") {
                    process.exitCode = 1;
                    return;
                }
                const end = "␃🔚␗",
                    ev = (type, data) => JSON.stringify({ type, data }) + end;
                ws.send(ev("metadata", { turnId: "code" }) + "```python\nprint(" + end);
                setTimeout(() => ws.send("123)\n```" + end + ev("end_response", "")), 350);
            });
        });
        await p.route("**/*", (r) => {
            const req = r.request(),
                url = new URL(req.url()),
                u = url.pathname,
                m = req.method(),
                q = url.searchParams,
                ok = (json) => r.fulfill({ json }),
                deny = (code = 404) => r.fulfill({ status: code, json: { detail: "Denied" } });
            if (url.href === "https://ipapi.co/json")
                return ok({
                    city: "Shanghai",
                    country: "CN",
                    timezone: "Asia/Shanghai",
                    region: "Shanghai",
                });
            if (url.origin !== "https://workspace.invalid") return r.abort();
            if (/^\/(api|auth)\//.test(u)) {
                events.push(m + " " + u + (u.startsWith("/auth/") ? "" : url.search));
                if (mode === "copy" && m === "POST" && u === "/api/chat/title")
                    return ok({ title: "Methods" });
                if (
                    u === "/auth/magic" &&
                    m === "GET" &&
                    status === 200 &&
                    q.get("code") === "123456" &&
                    q.get("email") === "demo@example.invalid"
                )
                    return mode === "redirect"
                        ? r.fulfill({ status: 302, headers: { location: "/settings" } })
                        : r.fulfill({
                              status: 200,
                              headers: { "x-test-redirect": "/settings" },
                              body: "{}",
                          });
                if (u === "/auth/magic")
                    return m === "POST" && req.postDataJSON().email === "demo@example.invalid"
                        ? ok({})
                        : deny(status || 401);
                if (status && m !== "GET")
                    return status === 502 ? r.fulfill({ status, body: "offline" }) : deny(status);
                if (u === "/api/automation") {
                    if (m === "GET") return ok(tasks);
                    const id = Number(q.get("automation_id")),
                        i = tasks.findIndex((x) => x.id === id);
                    if (m !== "POST" && i < 0) return deny();
                    if (m === "DELETE") {
                        tasks.splice(i, 1);
                        return ok({});
                    }
                    if (["POST", "PUT"].includes(m)) {
                        const task = {
                            id: id || 73,
                            subject: q.get("subject") || "New digest",
                            scheduling_request: q.get("q"),
                            crontime: q.get("crontime"),
                            next: "",
                            query_to_run: "",
                        };
                        tasks.splice(i < 0 ? tasks.length : i, i < 0 ? 0 : 1, task);
                        return ok(task);
                    }
                }
                if (
                    u === "/api/automation/trigger" &&
                    m === "POST" &&
                    tasks.some((a) => String(a.id) === q.get("automation_id"))
                )
                    return ok({});
                if (u === "/api/chat/stats" && m === "GET") return ok({ num_conversations: 11 });
                if (u === "/api/chat/export" && m === "GET")
                    return ok(
                        Array.from({ length: q.get("offset") === "0" ? 10 : 1 }, (_, i) => ({
                            id: i + Number(q.get("offset")),
                            chat: [],
                        })),
                    );
                if (
                    u === "/api/subscription" &&
                    m === "PATCH" &&
                    ["cancel", "resubscribe"].includes(q.get("operation"))
                )
                    return ok({});
                if (u === "/api/self" && m === "DELETE") return ok({});
                if (
                    u === "/api/content/notion" &&
                    m === "POST" &&
                    req.postDataJSON().token === "sample"
                )
                    return ok({});
                if (u === "/api/content/source/notion" && m === "DELETE") return ok({});
                if (u === "/api/memories") return ok(mem);
                if (u.startsWith("/api/memories/")) {
                    const i = mem.findIndex((x) => u === "/api/memories/" + x.id);
                    if (i < 0) return deny();
                    if (m === "DELETE") return ok(mem.splice(i, 1)[0]);
                    if (m === "PUT" && req.postDataJSON().memory_id === mem[i].id) {
                        mem[i].raw = req.postDataJSON().raw;
                        return ok(mem[i]);
                    }
                }
                if (u === "/auth/token") {
                    if (m === "GET") return ok(keys);
                    if (m === "POST") {
                        keys.push({ name: "Local sample", token: "synthetic-only" });
                        return ok(keys[0]);
                    }
                    if (m === "DELETE" && q.get("token") === keys[0]?.token)
                        return ok(keys.shift());
                }
                if (
                    u === "/api/chat/share" &&
                    owner &&
                    m === "DELETE" &&
                    q.get("public_conversation_slug") === "demo"
                ) {
                    revoked = true;
                    return ok({});
                }
                if (
                    (m === "POST" && u.startsWith("/api/model/")) ||
                    (m === "PATCH" && ["/api/user/name", "/api/user/memory"].includes(u))
                )
                    return ok({});
                if (m !== "GET") {
                    console.log("unexpected write", m, u);
                    process.exitCode = 1;
                    return deny();
                }
                const history = {
                    status: "success",
                    response: {
                        slug: "Methods review",
                        chat: sample,
                        conversation_id: "1",
                        agent,
                        is_owner: owner,
                    },
                };
                const map = {
                    "/api/chat/conversation/file-filters/1": [],
                    "/api/settings": user,
                    "/api/v1/user": user,
                    "/api/chat/history": history,
                    "/api/chat/share/history": history,
                    "/api/chat/sessions": [],
                    "/api/chat/options": { notes: "Read notes" },
                    "/api/content/files": { files: [], num_pages: 0 },
                    "/api/agents": [agent],
                    "/api/agents/conversation": agent,
                    "/api/agents/options": { input_tools: {}, output_modes: {} },
                    "/auth/oauth/metadata": {},
                    "/api/content/computer": [],
                };
                if (guest && ["/api/settings", "/api/v1/user"].includes(u))
                    return ok({ detail: "Forbidden" });
                if (revoked && u === "/api/chat/share/history") return deny();
                if (!(u in map)) {
                    console.log("unmapped", u);
                    return deny();
                }
                return ok(map[u]);
            }
            const f = u.startsWith("/static/")
                ? u
                : u.startsWith("/_next/")
                  ? "/static" + u
                  : u.startsWith("/home")
                    ? "/interface/web" + (u === "/home" ? "/home/index.html" : u)
                    : "/interface/built" +
                      (u.startsWith("/share/chat/") ? "/share/chat" : u) +
                      (u.endsWith(".txt") ? "" : "/index.html");
            const file = path.join(root, f);
            return m === "GET" && file.startsWith(root + path.sep) && fs.existsSync(file)
                ? r.fulfill({ path: file })
                : deny();
        });
        const one = (s) => assert.equal(events.filter((x) => x.startsWith(s)).length, 1);
        if (["all", "settings"].includes(mode)) {
            await check("models", async () => {
                await go("settings");
                if (await p.locator('nav a[href="#models"]').count()) {
                    const count = events.length;
                    await p.locator('nav a[href="#models"]').first().click();
                    await pause();
                    assert.equal(events.length, count);
                }
                await t("chat 1").scrollIntoViewIfNeeded();
                await shot("settings-models");
                for (const kind of ["chat", "paint", "voice"]) {
                    await click(kind + " 1");
                    await click(kind + " 2");
                    await pause();
                    one("POST /api/model/" + kind + "?id=2");
                }
            });
            await check("account", async () => {
                await go("settings#account");
                await t("Export Chats").scrollIntoViewIfNeeded();
                await shot("settings-account");
                await p.locator("#enable-memory").click();
                await pause();
                one("PATCH /api/user/memory?enable_memory=false");
                await click("Browse Memories");
                await dialog.getByTitle("Edit").first().click();
                await shot("settings-memory");
                await dialog.locator("input").first().fill("Edited sample");
                await dialog.getByTitle("Save").click();
                await pause();
                assert.equal(mem[0].raw, "Edited sample");
                for (status of [403, 404, 409]) {
                    await dialog.getByTitle("Delete").first().click();
                    await pause();
                    assert.equal(mem.length, 2);
                    console.log(
                        "memory failure",
                        status,
                        await p.getByText("Memory Deleted", { exact: true }).count(),
                    );
                }
                status = 0;
                await dialog.getByTitle("Delete").first().click();
                await pause();
                assert.deepEqual(
                    mem.map((x) => x.id),
                    [86],
                );
                await esc();
            });
        }
        if (["all", "settings"].includes(mode))
            await check("profile", async () => {
                await go("settings");
                const name = p.locator("main input[type=text]").first();
                await name.fill("Draft");
                await p.evaluate(() => document.documentElement.classList.toggle("dark"));
                await pause();
                assert.equal(await name.inputValue(), "Draft");
                await click("Save");
                await pause();
                one("PATCH /api/user/name?name=Draft");
                await click("Generate Key");
                await pause();
                one("POST /auth/token");
                await p
                    .locator("tr")
                    .filter({ hasText: "Local sample" })
                    .locator("svg")
                    .last()
                    .click();
                await pause();
                one("DELETE /auth/token");
                assert.equal(keys.length, 0);
                await p.getByRole("button", { name: "Delete Account" }).click();
                await click("Cancel");
                assert(!events.includes("DELETE /api/self"));
            });
        if (["all", "automations"].includes(mode)) {
            const menu = async () => {
                await t("Weekly methods digest").locator("button").first().click();
            };
            await check("tasks", async () => {
                await go("automations");
                await t("Weekly methods digest").waitFor();
                await shot("automations-list");
                await click("Create Automation");
                await shot("automation-form");
                await esc();
                assert(!events.some((e) => e.startsWith("POST")));
                await click("Create Automation");
                await dialog.locator("textarea").fill("Summarize methods from recent papers");
                await click("Save");
                await pause();
                one("POST /api/automation?");
                assert.equal(tasks.length, 2);
                await t("New digest").waitFor();
                await menu();
                await click("Run Now");
                await pause();
                one("POST /api/automation/trigger?automation_id=37");
                await esc();
                await go("automations");
                await menu();
                await click("Edit");
                await dialog.locator("textarea").fill("Updated summary of research methods");
                await dialog.getByText("Save", { exact: true }).click();
                await pause();
                one("PUT /api/automation?");
                assert.equal(tasks[0].scheduling_request, "Updated summary of research methods");
                assert.equal(tasks[0].crontime, "00 9 * * 1");
                assert(
                    events.some(
                        (e) => e.startsWith("PUT ") && e.includes("timezone=Asia%2FShanghai"),
                    ),
                );
            });
            for (const code of [403, 429, 500, 502])
                await check("create-error-" + code, async () => {
                    await go("automations");
                    status = code;
                    await click("Create Automation");
                    await dialog.locator("textarea").fill("Synthetic request");
                    await click("Save");
                    await pause(850);
                    one("POST /api/automation?");
                    assert(
                        await p
                            .getByText(/Sorry, something went wrong/)
                            .first()
                            .isVisible(),
                        "Missing failure feedback",
                    );
                });
            await check("rejected-delete", async () => {
                await go("automations");
                await menu();
                status = 500;
                await click("Delete");
                await pause();
                one("DELETE /api/automation?automation_id=37");
                assert.equal(tasks[0].id, 37);
                assert(
                    await t("Weekly methods digest").isVisible(),
                    "Task hidden despite HTTP 500",
                );
            });
            await check("delete", async () => {
                await go("automations");
                await menu();
                await click("Delete");
                await pause();
                one("DELETE /api/automation?automation_id=37");
                assert(!tasks.some((x) => x.id === 37));
                assert(!(await t("Weekly methods digest").isVisible()));
            });
            await check("prefill", async () => {
                await go(
                    "automations?subject=Demo&query=Review%20methods&crontime=0%209%20*%20*%201",
                );
                assert.equal(await dialog.locator("textarea").inputValue(), "Review methods");
                await esc();
                assert(!events.some((e) => e.startsWith("POST")));
            });
        }
        if (["all", "auth", "redirect"].includes(mode)) {
            // Browser routing cannot reliably intercept a second network hop after a 302.
            // Keep the original redirect probe separate from the post-redirect UI test.
            if (mode !== "redirect")
                await p.addInitScript(() => {
                    const request = window.fetch.bind(window);
                    window.fetch = async (...args) => {
                        const response = await request(...args);
                        if (response.headers.get("x-test-redirect") === "/settings") {
                            Object.defineProperties(response, {
                                redirected: { value: true },
                                url: { value: location.origin + "/settings" },
                            });
                        }
                        return response;
                    };
                });
            guest = true;
            for (const code of [401, 403, 429, 200])
                await check("otp" + code, async () => {
                    await go("automations");
                    if (!(await dialog.isVisible())) await click("Create Automation");
                    if (code === 401) await shot("login-dialog");
                    await dialog.getByRole("button", { name: "Continue with Email" }).click();
                    await dialog.getByPlaceholder("Email").fill("demo@example.invalid");
                    await click("Send sign in code");
                    await pause();
                    one("POST /auth/magic");
                    status = code;
                    await dialog.locator("input").last().fill("123456");
                    await pause(1800);
                    one("GET /auth/magic");
                    if (code === 200) {
                        await p.waitForURL("**/settings", { timeout: 15000 });
                        return;
                    }
                    assert(
                        (await dialog.innerText()).includes(
                            {
                                401: "Invalid OTP",
                                403: "OTP expired",
                                429: "Too many failed attempts",
                            }[code],
                        ),
                    );
                });
            await check("slash", async () => {
                await go("share/chat/demo/");
                assert(
                    await t("Sensitivity analysis").isVisible(),
                    "Trailing slash missing public conversation",
                );
            });
            await check("share", async () => {
                for (const state of [0, 1, 2]) {
                    guest = state === 0;
                    owner = state === 2;
                    await go("share/chat/demo");
                    await t("Sensitivity analysis").waitFor();
                    assert.equal(await p.getByTitle("Unshare conversation").count(), Number(owner));
                    assert(!events.some((x) => /content\/file\?|chat\/history/.test(x)));
                    if (!state) {
                        await shot("shared-chat");
                        await p.emulateMedia({ media: "print" });
                        await shot("print-preview");
                        await p.emulateMedia({ media: "screen" });
                    }
                }
                await p.getByTitle("Unshare conversation").click();
                await pause();
                one("DELETE /api/chat/share?public_conversation_slug=demo");
                assert(revoked);
                await p.reload({ timeout: 20000 });
                await pause(1500);
                assert(!(await t("Sensitivity analysis").isVisible()));
            });
        }
        if (mode === "extra") {
            await check("subscription", async () => {
                await go("settings");
                await click("Resubscribe");
                await pause();
                one("PATCH /api/subscription?operation=resubscribe");
                await click("Unsubscribe");
                await pause();
                one("PATCH /api/subscription?operation=cancel");
            });
            await check("export", async () => {
                await go("settings");
                const download = p.waitForEvent("download");
                await click("Export Chats");
                await download;
                one("GET /api/chat/export?offset=0&limit=10");
                one("GET /api/chat/export?offset=10&limit=10");
            });
            await check("notion", async () => {
                await go("settings");
                await p.locator("#notion input").fill("sample");
                await click("Set API Key");
                await pause();
                one("POST /api/content/notion");
                await p.locator("#notion").getByText("Disconnect", { exact: true }).click();
                await pause();
                one("DELETE /api/content/source/notion");
            });
            await check("delete-account", async () => {
                await go("settings");
                await p.getByRole("button", { name: "Delete Account" }).click();
                await p
                    .getByRole("alertdialog")
                    .getByRole("button", { name: "Delete Account" })
                    .click();
                await pause(2000);
                one("DELETE /api/self");
            });
            await check("mobile-form", async () => {
                await p.setViewportSize({ width: 375, height: 812 });
                await go("automations");
                await click("Create Automation");
                const save = dialog.getByText("Save", { exact: true });
                await save.scrollIntoViewIfNeeded();
                await shot("mobile-form");
                console.log(
                    "drawer",
                    await dialog.evaluate((el) => [
                        el.clientWidth,
                        el.scrollWidth,
                        el.clientHeight,
                        el.scrollHeight,
                        el.contains(document.activeElement),
                    ]),
                );
                assert(
                    await save.evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight),
                );
                await esc();
            });
            await check("model-error", async () => {
                await p.setViewportSize({ width: 1440, height: 900 });
                await go("settings");
                status = 403;
                await click("chat 1");
                await click("chat 2");
                await pause();
                one("POST /api/model/chat?id=2");
                assert(!(await t("chat 2").isVisible()), "Denied model remains selected");
            });
            await check("model-disabled", async () => {
                user.is_active = false;
                user.chat_model_options[1].tier = "standard";
                await go("settings");
                await click("chat 1");
                assert(await p.getByRole("menuitemradio").last().isDisabled());
                await esc();
            });
        }
        if (mode === "copy") {
            const input = p.locator("#message"),
                load = go;
            await p.addInitScript(() =>
                Object.defineProperty(navigator, "clipboard", {
                    value: { writeText: (s) => (window.copied = s) },
                }),
            );

            const code = '  $value = "Copy"  \n',
                block = "```python\n" + code + "```";
            sample[1].message = block;
            const copy = async (expected) => {
                const buttons = p.locator("pre button");
                await pause(700);
                assert.equal(await buttons.count(), expected.length);
                for (let i = 0; i < expected.length; i++) {
                    await p.evaluate(() => (window.copied = null));
                    await buttons.nth(i).click();
                    await pause(200);
                    assert.equal(await p.evaluate(() => window.copied), expected[i]);
                }
                console.log("exact", expected.length);
            };
            await load("chat?conversationId=1");
            await copy([code]);
            sample[1].message = block + "\n\n" + block;
            await p.reload({ timeout: 20000 });
            await pause(1600);
            await copy([code, code]);
            await p.evaluate(() => document.documentElement.classList.add("dark"));
            await copy([code, code]);
            await input.fill("code sample");
            await input.press("Enter");
            await pause(2000);
            await copy([code, code, "print(123)\n"]);
            sample[1].message = block;
            guest = true;
            await load("share/chat/demo");
            await copy([code]);
        }

        if (mode === "layout" || mode === "share-layout") {
            await p.emulateMedia({ reducedMotion: "reduce" });
            for (const [route, label] of [
                ["", "home"],
                ["chat?conversationId=1", "chat"],
                ["settings", "settings"],
                ["automations", "automations"],
                ["search", "library"],
                ["agents", "agents"],
                ["share/chat/demo", "shared-chat"],
            ]) {
                if (mode === "share-layout" && label !== "shared-chat") continue;
                await p.setViewportSize({ width: 1440, height: 900 });
                await go(route);
                for (const [width, height] of [
                    [1440, 900],
                    [1920, 1080],
                    [1280, 800],
                    [1024, 768],
                    [769, 1024],
                    [768, 1024],
                    [767, 1024],
                    [390, 844],
                    [375, 812],
                ]) {
                    await p.setViewportSize({ width, height });
                    await pause();
                    for (const dark of [false, true]) {
                        await p.evaluate(
                            (d) => document.documentElement.classList.toggle("dark", d),
                            dark,
                        );
                        await pause(180);
                        const metrics = await p.evaluate(() => {
                            const main = document.querySelector("main"),
                                input =
                                    document.querySelector("#message") ||
                                    document.querySelector(
                                        "main input:not([type=hidden],[type=file])",
                                    ),
                                form = document.querySelector("main form"),
                                dialog = document.querySelector("[role=dialog]");
                            return [
                                document.documentElement.scrollWidth - innerWidth,
                                main?.clientWidth,
                                input?.clientWidth,
                                form?.clientWidth,
                                dialog?.clientWidth,
                                document.querySelectorAll(
                                    "main button:not([title],[aria-label]):empty",
                                ).length,
                            ];
                        });
                        console.log(label, width, dark, JSON.stringify(metrics));
                        if (label === "shared-chat")
                            console.log(
                                "header top",
                                await p
                                    .locator("header")
                                    .first()
                                    .evaluate((e) => e.getBoundingClientRect().top),
                            );
                        if (metrics[0] > 0 || !metrics[1]) process.exitCode = 1;
                        if (width === 1440 && ["chat", "home"].includes(label))
                            await shot(label + (dark ? "-dark" : "-light"));
                        if (width === 375 && !dark) await shot(label + "-mobile");
                    }
                }
            }
        }
        if (mode === "guest") {
            await go("home");
            await shot("guest-blocked");
            console.log("guest", await p.title());
        }
    } finally {
        await b.close();
    }
})();
