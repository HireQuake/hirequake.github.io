import { iconName, iconPath } from "./roles.js";

export function Glyph({ path, className = "glyph" }) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden="true">
      <path d={path} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** The same round icon the event has on the map. */
export default function EventIcon({ event }) {
  return (
    <span className={`event-icon ${event.kind === "layoff" ? "event-icon-red" : ""}`}>
      <Glyph path={iconPath(iconName(event))} />
    </span>
  );
}
