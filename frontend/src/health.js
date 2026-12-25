import { plural, relativeTime } from "./format.js";
import { t } from "./i18n.js";

// The rule "never show green when a source is dead" quietly regresses, so
// these are plain functions with their own test.

export function dotClass(health, meta) {
  if (health?.overall === "dead") return "freshness-bad";
  if (health?.overall === "degraded") return "freshness-warn";
  // No health data (older API, or the request failed): use what /meta knows
  // rather than claim that everything is fine.
  if (!health) return meta?.failing_sources?.length ? "freshness-bad" : "freshness-ok";
  return "freshness-ok";
}

export function healthLabel(health, meta) {
  const count = (status) => (health?.sources || []).filter((s) => s.status === status).length;
  const dead = count("dead");
  const down = t("{n} down", { n: plural(dead, "source") });
  const age = relativeTime(meta?.last_ingested_at);
  // One state's site being down does not make the jobs old. Say both.
  if (dead) return age ? `${t("updated {age}", { age })}, ${down}` : down;
  const degraded = count("degraded");
  if (degraded) return t("{n} lagging", { n: plural(degraded, "source") });
  return t("updated {age}", { age: age || "—" });
}

export function healthTitle(health) {
  return (health?.sources || [])
    .map((s) => {
      const age = s.hours_since_success == null
        ? "never succeeded"
        : `last ok ${Math.round(s.hours_since_success)}h ago`;
      return `${s.source}: ${s.status} (${age})`;
    })
    .join("\n");
}
