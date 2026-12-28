# Crest Agent Hub (Windows preview)
A GPL-3.0 fork of Crest. This version retains the original tools and themes, adds local agent requests, and preserves the previous Claude session list under Connections.

## Install
Download the x64 NSIS setup executable from [the latest public release](https://github.com/Aaron-p-saji/crest-agent-hub/releases/latest). It installs only for the current Windows user in LocalAppData; no administrator privileges or PowerShell required. The Microsoft Edge WebView2 Runtime must already be installed; setup intentionally skips installing it. If it is absent, contact IT. The build workflow also uploads an installer artifact and SHA256SUMS. Python 3 must already be on PATH; Python is not bundled. No PowerShell is needed on your PC. The binary is unsigned; if company policy blocks it, request IT approval rather than bypass it.

Quit Fenn Agent Hub and remove its hooks using its Python uninstaller. In Crest, open Agents → Connections → Connect agents (notification-only). Restart agents. Enable inline responses only if desired; every decision requires a real click. The setup adds hooks to user settings and backs up the old JSON. Use Remove hooks before uninstalling Crest; hooks never block indefinitely if the bridge is offline. Hermes users must enable the installed crest-agent-hub plugin in Hermes, if supported by their version. For Antigravity in VS Code, install the optional Python dependency pywinauto using your approved Python package installation process, then keep the Antigravity panel visible.

Enable the floating taskbar in Crest Settings to use its Agents button; add Agents through taskbar settings if not already present. The notch shows working and waiting counts, opens on new requests/completions, and lists projects and agent surfaces. Counts are observed sessions, not merely open IDE processes. A short native approval has Allow once/Deny; long or complex requests have Go to agent and expandable details. Compact native input forms can be answered when the official hook supports it. Observed UI options are read-only. No decision is automatic.

## Capabilities
| Client | Evidence | Response |
|---|---|---|
| Claude Code and Claude VS Code (when user hooks run) | PermissionRequest, AskUserQuestion, work and Stop events | Explicit one-time decisions and compact inputs |
| Codex CLI, VS Code and desktop (only versions/sessions that load the user hooks) | PermissionRequest and lifecycle hooks | Explicit one-time decisions for supported requests; otherwise native UI |
| Antigravity standalone | Lifecycle hooks where available | Native UI |
| Antigravity VS Code | Read-only UI Automation when visible; advisory/question or approval UI evidence | Native UI only, no automation clicks |
| Claude desktop | No generic approval API; manual notification bridge only unless a Claude Code session exposes hooks | Native UI |
| Hermes | Official human-input request/resolved observer plugin when supported; Windows-local runtime required | Native UI, not auto-approval |
| ACP clients | Optional included ACP forwarding bridge | Depends on client and request schema |

Focus uses exact observed HWND+PID when possible, otherwise a unique matching project/agent window. Windows can deny activation; the helper prompts for an explicit user-clicked switch, or asks you to select manually. No keyboard injection. An in-chat permission-shaped question is not a real tool permission.

## Security and testing
Mailbox at %LOCALAPPDATA%/CrestAgentHub is restricted to current user, SYSTEM and administrators by an inheritable Windows DACL. No local network listener. Requests expire and inline responses are matched to request IDs. Same-user applications are inside this trust boundary. Text stays on the machine; do not share diagnostic files containing sensitive prompts. Agent Hub never automatically approves. Linux tests are simulated protocol/accessibility fixtures, not live agent or Windows validation. CI builds on Windows; integration smoke tests on actual clients are still required. Remove hooks before deleting the installation.

Sources: the original Crest repository and per-agent documented hooks. This is not an official agent-vendor integration.

## Public releases and updates
Every successful eligible main-branch build publishes a uniquely versioned release, installer, and SHA256SUMS. Each release links the exact corresponding GPL-3.0 source. The original public fork cannot be private, and binary recipients must have access to corresponding source. Crest checks the public latest-release API at startup and every four hours when automatic update checks are enabled. Clicking Install opens the official release page; the user downloads and installs the upgrade. No unsigned installer is automatically executed. Signing-based in-app installation requires a dedicated private signing key in GitHub Actions secrets and a matching public key; not configured in this build.
