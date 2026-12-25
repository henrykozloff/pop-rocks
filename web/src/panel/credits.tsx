import text from "../../../CREDITS.md?raw";

const OSM = "https://www.openstreetmap.org/copyright";

// Asked for by the people who drew the map, wherever it is shown
export function MapCredit() {
  return (
    <p className="credit">
      Map data ©{" "}
      <a href={OSM} target="_blank" rel="noreferrer">
        OpenStreetMap contributors
      </a>
      , Overture Maps Foundation
    </p>
  );
}

// The whole of CREDITS.md, so there is only one list to keep right
export function Credits() {
  const parts = text.split("\n\n").slice(1); // the heading says the same as the fold
  return (
    <details className="sources credits">
      <summary>Credits</summary>
      {parts.map((p) =>
        p.startsWith("## ") ? (
          <h3 key={p}>{p.slice(3)}</h3>
        ) : p.startsWith("- ") ? (
          <ul key={p}>
            {p
              .trim()
              .split("\n")
              .map((line) => (
                <li key={line}>{words(line.slice(2))}</li>
              ))}
          </ul>
        ) : (
          <p key={p}>{words(p)}</p>
        ),
      )}
    </details>
  );
}

// The little Markdown that file has: **bold**, [links](to) and bare addresses
function words(p: string) {
  return p.split(/(\*\*.+?\*\*|\[.+?\]\(.+?\)|https:\/\/[^\s)]+[^\s).])/).map((bit, i) => {
    const link = bit.match(/^\[(.+)\]\((.+)\)$/),
      to = link?.[2] ?? bit;
    if (bit.startsWith("**")) return <strong key={i}>{bit.slice(2, -2)}</strong>;
    if (!to.startsWith("https://")) return link ? link[1] : bit;
    return (
      <a key={i} href={to} target="_blank" rel="noreferrer">
        {link?.[1] ?? bit}
      </a>
    );
  });
}
