import { useEffect, useMemo, useRef, useState } from "react";
import { search } from "./dataset.js";
import { plural } from "./format.js";
import { t } from "./i18n.js";
import { placeName } from "./place.js";

const TYPE = { filters: t("Filter"), skill: t("Skill"), company: t("Company"), country: t("Country"), city: t("City"), job: t("Job") };

export default function SearchBox({ index, events, onPick }) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef(null);
  const found = useMemo(() => (query.trim().length > 1 ? search(index(), events, query) : []), [index, events, query]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "/" && !/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement?.tagName)) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const pick = (item) => {
    setQuery("");
    inputRef.current?.blur();
    onPick(item);
  };
  const onKeyDown = (e) => {
    if (e.key === "Escape") setQuery("");
    if (e.key === "Enter" && found[active]) pick(found[active]);
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (step && found.length) {
      e.preventDefault();
      setActive((active + step + found.length) % found.length);
    }
  };

  return (
    <div className="search">
      <input
        ref={inputRef}
        className="search-input"
        placeholder={t("Try: remote python germany")}
        aria-label={t("Search")}
        value={query}
        onFocus={() => setTimeout(index, 50)}
        onChange={(e) => { setQuery(e.target.value); setActive(0); }}
        onKeyDown={onKeyDown}
      />
      {query.trim().length > 1 && (
        <div className="search-list">
          {found.length === 0 && <div className="empty">{t("Nothing found for “{query}”.", { query: query.trim() })}</div>}
          {found.map((item, i) => (
            <button
              key={item.event?.id ?? `${item.type}:${item.key}`}
              className={`row ${i === active ? "row-on" : ""}`}
              onMouseEnter={() => setActive(i)}
              onClick={() => pick(item)}
            >
              <span className="row-text">
                <span className="row-title">{item.label}</span>
                <span className="row-sub">
                  {item.event
                    ? `${item.event.company} · ${placeName(item.event)}`
                    : [(item.jobs || item.type === "filters") && plural(item.jobs, "job"), item.layoffs && plural(item.layoffs, "layoff")]
                      .filter(Boolean).join(" · ")}
                </span>
              </span>
              <span className="row-type">{TYPE[item.type]}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
