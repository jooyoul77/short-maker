export function runModeFromSearch(search) {
  if (!search || typeof search !== "string") return null;
  const params = new URLSearchParams(search);
  const run = params.get("run");
  if (!run) return null;
  const val = run.toLowerCase();
  if (val === "force") return "force";
  if (val === "reload") return "reload";
  if (val === "1" || val === "now") return "run";
  return null;
}
