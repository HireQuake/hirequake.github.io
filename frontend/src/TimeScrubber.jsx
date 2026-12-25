import { useEffect, useRef } from "react";
import { dateText, num, plural, t } from "./i18n.js";

/**
 * Replay: move the map's "now" and watch the jobs appear in the order they
 * were posted. Works on what is already loaded, without a request.
 */
const DAY = 86400000;

export default function TimeScrubber({
  range,          // [minMs, maxMs] across the loaded events
  value,          // current playhead in ms, or null when live
  onChange,
  playing,
  onTogglePlay,
  onExit,
  counts,         // { hiring, layoff } at the current playhead
}) {
  const [min, max] = range || [];
  const rafRef = useRef(null);
  const lastRef = useRef(0);

  // The playhead is mirrored into a ref so the animation effect doesn't have
  // to depend on it. Depending on `value` would mean the effect tears down
  // and recreates the rAF loop on every single frame it schedules -- it
  // happens to work, but the elapsed-time measurement then spans an effect
  // restart rather than a real frame, which is not something to rely on.
  const valueRef = useRef(value);
  valueRef.current = value;

  // Advance the playhead while playing. Steps by wall-clock elapsed time so
  // playback speed stays consistent regardless of frame rate.
  useEffect(() => {
    if (!playing || min == null || max == null) return;

    const span = max - min;
    const DURATION = 14000; // ms to replay the whole range
    lastRef.current = performance.now();

    const tick = (now) => {
      rafRef.current = requestAnimationFrame(tick);
      const dt = now - lastRef.current;
      // The whole map is laid out again for every step; ten a second look
      // smooth and leave time for dragging.
      if (dt < 100) return;
      lastRef.current = now;

      // A backgrounded tab resumes with a huge dt, which would teleport the
      // playhead. So it is capped.
      const step = (span * Math.min(dt, 300)) / DURATION;
      const current = valueRef.current == null ? min : valueRef.current;
      const next = current + step;
      // Loop rather than stop: an animation that halts reads as broken,
      // one that repeats reads as deliberate.
      onChange(next >= max ? min : next);
    };

    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [playing, min, max, onChange]);

  if (min == null || max == null || !(max > min)) return null;

  const current = value == null ? max : value;
  const pct = ((current - min) / (max - min)) * 100;
  const label = dateText(current, {
    year: "numeric", month: "short", day: "numeric",
  });
  const spanDays = Math.max(1, Math.round((max - min) / DAY));

  return (
    <div className="panel scrubber">
      <button
        className={`scrub-play ${playing ? "is-playing" : ""}`}
        onClick={onTogglePlay}
        aria-label={playing ? t("Pause replay") : t("Play replay")}
      >
        {playing ? "❚❚" : "▶"}
      </button>

      <div className="scrub-main">
        <div className="scrub-head">
          <span className="scrub-date">{label}</span>
          <span className="scrub-counts">
            <span className="scrub-count scrub-hiring">{num(counts.hiring)}</span>
            <span className="scrub-count scrub-layoff">{num(counts.layoff)}</span>
          </span>
        </div>

        <div className="scrub-track">
          <div className="scrub-fill" style={{ width: `${pct}%` }} />
          <input
            type="range"
            min={min}
            max={max}
            step={Math.max(1, Math.round((max - min) / 600))}
            value={current}
            onChange={(e) => onChange(Number(e.target.value))}
            aria-label={t("Time position")}
          />
        </div>

        <div className="scrub-foot">
          <span>{dateText(min, { month: "short", year: "numeric" })}</span>
          <span className="scrub-span">{t("{days}, by posting date · open jobs only", { days: plural(spanDays, "day") })}</span>
          <span>{dateText(max, { month: "short", year: "numeric" })}</span>
        </div>
      </div>

      <button className="scrub-exit" onClick={onExit} aria-label={t("Back to live")}>
        {t("Live")}
      </button>
    </div>
  );
}
