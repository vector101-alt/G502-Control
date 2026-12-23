const ids = workspace.windowList().filter(w => w.normalWindow)
    .map(w => String(w.resourceClass || w.desktopFileName || w.resourceName || "")).filter(id => id);
callDBus("org.g502.Control", "/Focus", "org.g502.Focus", "Windows", JSON.stringify(ids));
