// Public conversations have no matching private workspace destination.
export function workspaceDestination(pathname: string) {
    const path = pathname.replace(/\/+$/, "") || "/";
    return path === "/chat" ? "/" : path;
}
