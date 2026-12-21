import { cn } from "@/lib/utils";

// Small building blocks for the panel. Sections are set apart by space and a plain heading, never boxes.

export function Heading({ children, right }: { children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <div className="mb-1.5 flex items-baseline gap-3">
      <h2 className="min-w-0 flex-1 text-[14px] font-semibold">{children}</h2>
      {right && <span className="shrink-0 text-[11.5px] text-faint">{right}</span>}
    </div>
  );
}

// A section that opens and closes. Closed ones show their most useful number on the right.
export function Fold({ title, aside, open, children }: { title: string; aside?: React.ReactNode; open?: boolean; children: React.ReactNode }) {
  return (
    <details className="group border-t" open={open}>
      <summary className="flex cursor-pointer list-none items-baseline gap-3 py-3.5 text-[14px] font-semibold select-none hover:text-primary [&::-webkit-details-marker]:hidden">
        <span className="flex-1">{title}</span>
        {aside && <span className="num text-[12.5px] font-normal text-muted-foreground">{aside}</span>}
        <span className="text-[12px] font-normal text-primary print:hidden">
          <span className="group-open:hidden">Show</span>
          <span className="hidden group-open:inline">Hide</span>
        </span>
      </summary>
      <div className="pb-5">{children}</div>
    </details>
  );
}

// One fact: what it is on the left, the number on the right with its source and date under it.
export function Row({ label, sub, value, src }: { label: string; sub?: string; value: React.ReactNode; src?: string }) {
  return (
    <div className="flex items-start gap-4 py-[7px]">
      <div className="min-w-0 flex-1">
        <div className="text-[13px]">{label}</div>
        {sub && <div className="text-[11.5px] leading-snug text-muted-foreground">{sub}</div>}
      </div>
      <div className="shrink-0 text-right">
        <div className="num text-[14px] font-semibold">{value}</div>
        {src && <div className="text-[10.5px] text-faint">{src}</div>}
      </div>
    </div>
  );
}

export function Note({ children, className }: { children: React.ReactNode; className?: string }) {
  return <p className={cn("text-[11.5px] leading-snug text-muted-foreground", className)}>{children}</p>;
}

export function LinkOut({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:decoration-2">
      {children}
    </a>
  );
}

// A quiet button that reads as a word
export function TextButton({ onClick, children, strong, disabled }: { onClick: () => void; children: React.ReactNode; strong?: boolean; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={cn("text-[13px] underline-offset-4 hover:underline disabled:pointer-events-none disabled:opacity-40", strong ? "font-semibold text-primary" : "text-muted-foreground hover:text-foreground")}
    >
      {children}
    </button>
  );
}
