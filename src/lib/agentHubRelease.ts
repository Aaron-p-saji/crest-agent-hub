/** Public distribution metadata only. No remote commands, no silent installation. */
export const AGENT_HUB_RELEASES = "https://github.com/Aaron-p-saji/crest-agent-hub/releases";
export const AGENT_HUB_LATEST = "https://api.github.com/repos/Aaron-p-saji/crest-agent-hub/releases/latest";

function parts(value: unknown): number[] | null {
  if (typeof value !== "string" || !/^v?\d{1,5}\.\d{1,5}\.\d{1,9}$/.test(value)) return null;
  return value.replace(/^v/, "").split(".").map(Number);
}
export function newerRelease(current: string, remote: unknown): string | null {
  const a = parts(current), b = parts(remote);
  if (!a || !b) return null;
  for (let i = 0; i < 3; i++) {
    if (b[i] > a[i]) return b.join(".");
    if (b[i] < a[i]) return null;
  }
  return null;
}
export function releaseVersion(current: string, data: unknown): string | null {
  if (!data || typeof data !== "object") return null;
  const r = data as {tag_name?: unknown; draft?: boolean; prerelease?: boolean; assets?: {name?: string}[]};
  if (r.draft !== false || r.prerelease !== false || !Array.isArray(r.assets)) return null;
  const version = newerRelease(current, r.tag_name);
  if (!version || !r.assets.some(a => a?.name === `Crest-Agent-Hub-${version}-x64-setup.exe`)) return null;
  return version;
}
