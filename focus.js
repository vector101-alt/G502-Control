// Only app identifiers, never window titles. Loaded for the current session.
function appId(w) {
    return w ? String(w.resourceClass || w.desktopFileName || w.resourceName || "") : "";
}
function notify() {
    callDBus("org.g502.Control", "/Focus", "org.g502.Focus", "Changed", appId(workspace.activeWindow));
}
workspace.windowActivated.connect(notify);
notify();
