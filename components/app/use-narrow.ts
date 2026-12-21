import { useSyncExternalStore } from "react";

// True on a phone sized window, where the panel sits under the map instead of beside it.
// The same width as the .panel rule in app/globals.css.
const QUERY = "(max-width: 760px)";

export function useNarrow() {
  return useSyncExternalStore(
    (changed) => {
      const m = matchMedia(QUERY);
      m.addEventListener("change", changed);
      return () => m.removeEventListener("change", changed);
    },
    () => matchMedia(QUERY).matches,
    () => false,
  );
}
