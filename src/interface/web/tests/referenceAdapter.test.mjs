// Run with bun test tests/referenceAdapter.test.mjs
import { test, expect } from "bun:test";
import {
    constructAllReferences as adapt,
    responseKey,
    extractSnippet,
    canRenderInline,
} from "../app/common/referenceAdapter.ts";

const doc = { file: "Alpha.md", compiled: "# Alpha\nA" };
const docs = (...items) => adapt(items).notesReferenceCardData;
const page = { link: "https://example.org/a", query: "search", snippet: "A" };
const web = (group) => adapt(null, { q: group }).onlineReferenceCardData;
const asset = { filename: "report.txt", b64_data: "data" };
const code = {
    run: { code: "print(1)", results: { std_out: "1", std_err: "warning", output_files: [asset] } },
};
const run = adapt([], {}, code).codeReferenceCardData[0];
const mixed = () => adapt([doc], { q: { organic: [page] } }, code);

test("S01 document", () => expect(extractSnippet(docs(doc)[0])).toBe("A"));
test("S02 documents", () => expect(docs(doc, { file: "Beta" })).toHaveLength(2));
test("S03 same file", () =>
    expect(docs(doc, { ...doc, compiled: "B" }).map(extractSnippet)).toEqual(["A", "B"]));
test("S04 legacy", () =>
    expect(docs("Old.md\nBody")).toEqual([{ title: "Old.md", content: "Body" }]));
test("S05 organic", () =>
    expect(web({ organic: [{ ...page, title: "Study" }] })[0].title).toBe("Study"));
test("S06 webpages object", () => expect(web({ webpages: page })[0].query).toBe("search"));
test("S07 webpages array", () => expect(web({ webpages: [page, page] })).toHaveLength(2));
test("S08 domain fallback", () => expect(web({ webpages: page })[0].title).toBe("example.org"));
test("S09 no url", () => expect(web({ organic: [{ title: "Study" }] })[0].link).toBe(""));
test("S10 execution", () => expect(run.code).toBe("print(1)"));
test("S11 streams", () => expect([run.output, run.error]).toEqual(["1", "warning"]));
test("S12 asset identity", () => expect(run.output_files[0]).toBe(asset));
test("S13 empty", () => expect(Object.values(adapt(null, undefined, {})).flat()).toEqual([]));
test("S14 malformed", () => {
    expect(
        Object.values(adapt([null, 1], { q: { organic: 1 }, x: null }, { b: null })).flat(),
    ).toEqual([]);
    expect(
        canRenderInline({ run: { results: { output_files: [{ ...asset, filename: "[" }] } } }),
    ).toBe(false);
});
test("S15 protocols", () => {
    for (const link of [
        "javascript:alert(1)",
        "data:text/html,x",
        "file:///x",
        "https://",
        "//x",
        "https://a b",
        "http://a@b",
    ])
        expect(web({ webpages: { link } })[0].link).toBe("");
});
test("S16 basename", () => expect(docs({ file: "C:\\path\\dir/a.pdf" })[0].title).toBe("a.pdf"));
test("S17 counts", () =>
    expect(Object.values(mixed()).map((items) => items.length)).toEqual([1, 1, 1]));
test("S18 stable", () => expect(mixed()).toEqual(mixed()));
test("S19 frozen", () => {
    [doc, page, asset, code.run.results.output_files, code.run.results, code.run, code].forEach(
        Object.freeze,
    );
    expect(mixed().codeReferenceCardData[0]).toEqual(run);
});
test("S20 scope and turn", () =>
    expect(
        new Set(
            ["private:1", "shared:1"].flatMap((scope) =>
                ["a", "b"].map((id) => responseKey(scope, false, id, "date")),
            ),
        ).size,
    ).toBe(4));
test("group order", () =>
    expect(
        web({
            answerBox: { answer: "A" },
            knowledgeGraph: { description: "B" },
            webpages: page,
            organic: [page],
        }).map((x) => x.description),
    ).toEqual(["A", "B", "A", "A"]));
