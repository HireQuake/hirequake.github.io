import { useEffect, useRef, useState } from "react";
import { num } from "./i18n.js";

const TIME = 450;

/** A number that runs to its new value instead of jumping. */
export default function CountUp({ value, calm }) {
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    const start = from.current;
    // A hidden tab gets no animation frames and would keep the old number.
    if (calm || document.hidden || start === value) { from.current = value; setShown(value); return undefined; }
    const began = performance.now();
    let frame = 0;
    const step = (t) => {
      const part = Math.min(1, Math.max(0, (t - began) / TIME));
      from.current = part === 1 ? value : Math.round(start + (value - start) * (1 - (1 - part) ** 3));
      setShown(from.current);
      if (part < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, calm]);
  return num(shown);
}
