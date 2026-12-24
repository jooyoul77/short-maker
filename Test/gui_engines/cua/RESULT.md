# trycua/cua (Cua Driver 0.86.0, MIT) — Windows 11 smoke (2026-12-25)
- Install: GitHub release zip cua-driver-rs-0.86.0-windows-x86_64-cli.zip (sha256 verified), extracted into ./bin. No PATH/registry change, telemetry disabled. Prod untouched.
- Size: zip 21MB / extracted 55MB (cua-driver.exe 32MB + uia 21MB). Source clone was 616MB (deleted).
- Run: `cua-driver serve` daemon (named pipe) then `cua-driver call <tool> '<json>'` or `cua-driver mcp` (stdio).
- Smoke (Calculator, Korean UI, aumid Microsoft.WindowsCalculator_8wekyb3d8bbwe!App): 6 x 7 = 42 OK via UIA invoke.
  Four clicks in one run_steps: 0.35s (+0.11s read). Launch 0.7s.
- Background: cursor (0,84) unchanged, foreground window (Chrome) unchanged -> O.
- Notes: name "Calculator" fails on ko-KR; use aumid. Daemon must be started first.
- MCP: `cua-driver mcp-config` prints ready mcpServers JSON for Claude. Ollama: no native bridge; needs own tool-calling loop over `call`.
