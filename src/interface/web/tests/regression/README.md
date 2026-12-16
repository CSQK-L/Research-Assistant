# PR-6 production browser checks

Run from the web project with an existing Playwright installation and an **isolated** collected build. Tested with Bun 1.4.3, Linux Node 24.22.1 for Next, Windows Node 24.13.1, Playwright 1.62.1 and Edge 159.0.4402.55. No project dependency installation is required. The first argument is the copy of src/khoj containing interface/built, interface/web and static. Do not point at a live service. Use a new temporary screenshot directory.

```sh
export CHANNEL=msedge
# Only needed when require("playwright") cannot resolve an existing installation.
# export PLAYWRIGHT_PATH=/path/to/existing/node_modules/playwright
node tests/regression/identity.cjs "$ROOT"
node tests/regression/errors.cjs "$ROOT"
for mode in settings automations auth extra copy layout share-layout guest; do
  node tests/regression/workspace.cjs "$ROOT" "$mode" "$SHOTS"
  echo "$mode exit $?"
done
```

Under WSL use node.exe, pass Windows paths from wslpath -w and forward PLAYWRIGHT_PATH and CHANNEL through WSLENV when needed. Allow the Windows process to read the isolated copy and write screenshots. The scripts launch separate headless browsers, disable service workers and route HTTP and WebSockets. They serve synthetic data on workspace.invalid. The IP response is local. External requests are aborted. Do not add a fallback to a live server.

- identity checks parsed GET and DELETE targets and the final set of files. errors uses 999 as the local network-abort sentinel. The Slow preview case deliberately lets an earlier request finish late.
- settings checks models, memory and profile. extra exercises subscription, export, mock account deletion, Notion, the mobile form and denied options. automations keeps tasks in memory. auth exercises sign-in and public sharing. The mock 200 case supplies the final Response.redirected and Response.url properties. It does not issue a session. The optional redirect mode preserves the unsuccessful raw 302 probe separately.
- copy compares clipboard text, including whitespace. layout logs page, width, dark, then [horizontal overflow, main width, input width, form width, dialog width, empty button count]. Null means no match. share-layout isolates the public route. guest records the standalone offline template. Inspect pageerror and unmapped lines even on exit zero.
- A failing assertion sets a nonzero exit. Expected unresolved failures include the hidden task after DELETE 500, trailing slash share and refused model selection. Keep these assertions. HTTP observations and simulated state changes do not establish server authorization, persistence or delivery.
