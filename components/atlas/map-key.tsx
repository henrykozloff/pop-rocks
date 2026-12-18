"use client";

import { useEffect, useState } from "react";
import { PLANT_GROUPS, VOLTAGE_TIERS } from "@/lib/constants";

function Item({ mark, title, text }: { mark: React.ReactNode; title: string; text: string }) {
  return (
    <div className="flex gap-3">
      <div className="grid w-7 shrink-0 place-items-center pt-0.5">{mark}</div>
      <div className="min-w-0">
        <div className="text-[12.5px] font-semibold">{title}</div>
        <div className="text-[11.5px] leading-snug text-muted-foreground">{text}</div>
      </div>
    </div>
  );
}

// A plain-words legend that sits on the map.
export function MapKey({ collapse = false }: { collapse?: boolean }) {
  const [open, setOpen] = useState(false);
  // Fold the key away once a site report opens, so the map has room.
  useEffect(() => {
    if (collapse) setOpen(false);
  }, [collapse]);
  return (
    <div className={`pointer-events-auto overflow-hidden rounded-xl border bg-card/[0.86] shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl ${open ? "w-[290px]" : "w-[160px]"}`}>
      <button onClick={() => setOpen((v) => !v)} className="flex h-10 w-full items-center gap-2 px-3.5 text-left">
        <span className="flex-1 text-[12.5px] font-semibold">Map key</span>
        <span className="text-[11.5px] text-muted-foreground">{open ? "Hide" : "Show"}</span>
      </button>
      {open && (
        <div className="grid max-h-[46vh] gap-3.5 overflow-y-auto border-t px-3.5 pt-3 pb-3.5">
          <Item
            mark={<span className="size-5 rounded-full bg-[radial-gradient(circle,#ffecf4_0%,#ff3d7f_24%,#ffc21a_44%,#4b9cd3_66%,transparent_72%)]" />}
            title="Glow: power hotspots"
            text="Places where strong substations cluster. Brighter glow means more grid nearby for the site type you picked."
          />
          <div className="flex gap-3">
            <div className="grid w-7 shrink-0 gap-1.5 pt-1.5">
              {VOLTAGE_TIERS.map((t, i) => (
                <span key={t.id} className="block rounded-full" style={{ background: t.color, height: 4 - i }} />
              ))}
            </div>
            <div className="min-w-0">
              <div className="text-[12.5px] font-semibold">Lines: the transmission grid</div>
              <div className="text-[11.5px] leading-snug text-muted-foreground">
                The big wires that carry power between towns. Street-level distribution lines on poles are not in free national data.
              </div>
              <div className="mt-1 grid gap-1">
                {VOLTAGE_TIERS.map((t) => (
                  <div key={t.id} className="text-[11.5px] leading-snug text-muted-foreground">
                    <span className="font-semibold" style={{ color: t.color }}>
                      {t.name}
                    </span>{" "}
                    ({t.kv}). {t.meaning}.
                  </div>
                ))}
              </div>
            </div>
          </div>
          <Item
            mark={<span className="size-3 rounded-full border-2 border-[#ffc21a] bg-[#050912]" />}
            title="Rings: substations"
            text="Where a site would plug into the grid. Zoom in to see them. From OpenStreetMap, or estimated from where lines meet where it has none."
          />
          <div className="flex gap-3">
            <div className="flex w-7 shrink-0 items-start justify-center gap-0.5 pt-1.5">
              <span className="size-1.5 rounded-full bg-[#ff4f7b]" />
              <span className="size-1.5 rounded-full bg-[#ffc21a]" />
              <span className="size-1.5 rounded-full bg-[#4b9cd3]" />
            </div>
            <div className="min-w-0">
              <div className="text-[12.5px] font-semibold">Small dots: spare capacity</div>
              <div className="text-[11.5px] leading-snug text-muted-foreground">
                How much new load each local line can take, from the utility&apos;s own map. Pink is under 1 MW, gold 1 to 5 MW, blue over 5 MW. Only SCE, Con Edison, National Grid (upstate New York and Massachusetts) and Rhode Island Energy publish it so far.
              </div>
            </div>
          </div>
          <div className="flex gap-3">
            <div className="flex w-7 shrink-0 items-end justify-center gap-0.5 pt-1">
              <span className="size-1.5 rounded-full bg-[#ff7a1a]" />
              <span className="size-3 rounded-full bg-[#a98bff]" />
            </div>
            <div className="min-w-0">
              <div className="text-[12.5px] font-semibold">Dots: power plants</div>
              <div className="text-[11.5px] leading-snug text-muted-foreground">Bigger dot, more power made there. Rings are planned plants that are not running yet.</div>
              <div className="mt-1 grid grid-cols-2 gap-x-2 gap-y-0.5">
                {PLANT_GROUPS.map((g) => (
                  <span key={g.id} className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
                    <span className="size-2 shrink-0 rounded-full" style={{ background: g.color }} />
                    {g.name}
                  </span>
                ))}
              </div>
            </div>
          </div>
          <Item
            mark={<span className="size-3 border border-[#4b9cd3] bg-[#4b9cd3]/25" />}
            title="Blue patches: industrial zoning"
            text="Districts zoned for industry, from each city's own zoning map. Zoom in to a city to see them. The ten preset markets so far."
          />
          <Item
            mark={<span className="size-3 border border-[#22d3c0] bg-[#22d3c0]/25" />}
            title="Teal patches: flood zones"
            text="FEMA's 100 year flood zones. Darker teal is a floodway, where building is very restricted. Zoom in to one of the ten preset markets to see them."
          />
          <Item
            mark={<span className="h-0.5 w-6 bg-[#c2a27a]" />}
            title="Brown lines: freight rail"
            text="Main lines show first; spurs, sidings and yards appear as you zoom in. Sand dots are rail to truck terminals."
          />
          <Item
            mark={<span className="size-2 rounded-full border border-[#050912] bg-[#d99550]" />}
            title="Ochre dots: EPA brownfields"
            text="Old industrial land assessed or cleaned up with EPA grants. Turn them on in the layer list and zoom in."
          />
          <Item
            mark={<span className="size-2.5 rounded-full border border-[#050912] bg-[#cfd8e3]" />}
            title="Pale dots: industrial parcels"
            text="Industrial properties on the tax roll, sized by acreage. New Jersey and Allegheny County (Pittsburgh) only. Zoom in to a city."
          />
          <Item
            mark={<span className="h-0 w-6 border-t-2 border-dashed border-[#b09af0]" />}
            title="Dashed violet lines: gas pipelines"
            text="Interstate and intrastate natural gas pipelines from EIA. Turn them on in the layer list."
          />
          <Item
            mark={<span className="size-3.5 rounded-full border-2 border-[#050912] bg-primary ring-[1.5px] ring-primary" />}
            title="Blue pin: your site"
            text="Dashed lines point to its nearest substation and nearest big line."
          />
        </div>
      )}
    </div>
  );
}
