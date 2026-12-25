import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Place } from "../api";

type Props = {
  label: string;
  hint: string;
  help: string;
  text: string;
  lost: string; // what to say when nothing matched
  placesOnly?: boolean; // leaves out buildings and owners
  more?: RegExp; // what says more than a place, like "150,000 sf in Reno", so the town alone isn't offered
  onText: (t: string) => void;
  onPick: (p: Place) => void;
  onPaste?: (text: string) => void; // something longer than an address
};

// A box that finds places and buildings while you type
export function Find({ label, hint, help, text, lost, placesOnly, more, onText, onPick, onPaste }: Props) {
  const [hits, setHits] = useState<Place[]>([]);
  const [at, setAt] = useState(0);
  const typing = useRef(false);
  const id = useId(),
    open = hits.length > 0;

  useEffect(() => {
    if (!text.trim() || !typing.current || more?.test(text)) return;
    let live = true;
    const wait = setTimeout(
      () =>
        api.search(text).then(
          (h) =>
            live &&
            typing.current &&
            (setHits(placesOnly ? h.filter((p) => p.kind !== "building" && !p.owner) : h), setAt(0)),
          () => {},
        ),
      120,
    );
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [text, placesOnly, more]);

  const pick = (p: Place) => {
    typing.current = false;
    setHits([]);
    onPick(p);
  };
  return (
    <div className="field where">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open ? `${id}-${at}` : undefined}
        aria-describedby={`${id}-help`}
        aria-invalid={!!lost}
        autoComplete="off"
        placeholder={hint}
        value={text}
        onChange={(e) => {
          typing.current = true;
          setHits([]); // the old ones belong to what was typed before
          onText(e.target.value);
        }}
        onPaste={(e) => {
          const got = e.clipboardData.getData("text").trim();
          if (!onPaste || (got.length < 80 && !got.includes("\n"))) return;
          e.preventDefault();
          onPaste(got);
        }}
        onKeyDown={(e) => {
          if (!open) return;
          if (e.key === "ArrowDown") setAt((at + 1) % hits.length);
          else if (e.key === "ArrowUp") setAt((at + hits.length - 1) % hits.length);
          else if (e.key === "Enter") {
            if (!at && hits.some((h) => h.maybe)) return setHits([]); // not quite what was typed, so the form asks
            pick(hits[at]);
          } else if (e.key === "Escape") setHits([]);
          else return;
          e.preventDefault();
          e.stopPropagation();
        }}
        onBlur={() => ((typing.current = false), setTimeout(() => setHits([]), 150))}
      />
      {open && (
        <ul id={`${id}-list`} role="listbox">
          {hits.map((h, i) => (
            <li
              key={`${h.kind}${h.label}${h.lon}`}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === at}
              onPointerDown={(e) => (e.preventDefault(), pick(h))}
            >
              <span>{h.label}</span>
              <span>{h.sub.replace(/ sq ft$/, "\u00a0sq\u00a0ft")}</span>
            </li>
          ))}
        </ul>
      )}
      <small id={`${id}-help`} className={lost ? "lost" : ""} role={lost ? "alert" : undefined}>
        {lost || help}
      </small>
    </div>
  );
}
