Wry 0.55.1 from the crates.io release, under MIT or Apache-2.0.
The WebView2 initialization loop in src/webview2/mod.rs guards main-frame-only
scripts because AddScriptToExecuteOnDocumentCreated also runs in iframes.
All-frame scripts are left unchanged. See tests/studio-gui.cjs STUDIO_CANVAS.
Remove the Cargo patch once the upstream implementation respects this scope.
