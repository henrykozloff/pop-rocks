import * as THREE from "three";

// The real streets, on the map up close and on the ground under the blueprint

export type Way = "freeway" | "main" | "street" | "small";
export type Road = { name: string; kind: Way; path: [number, number][] };
export const METERS: Record<Way, number> = { freeway: 30, main: 20, street: 13, small: 9 }; // how wide each is drawn
const ORDER: Way[] = ["freeway", "main", "street", "small"];

// Flat strips along the middle of each street. `unit` is how many scene units make a meter
export function strips(roads: Road[], y: number, unit: number) {
  const at: number[] = [];
  for (const { path, kind } of roads) {
    const half = (METERS[kind] / 2) * unit;
    for (let i = 1; i < path.length; i++) {
      const [ax, az] = path[i - 1],
        [bx, bz] = path[i],
        long = Math.hypot(bx - ax, bz - az);
      if (!long) continue;
      // Each piece runs a little past its ends, which closes the gaps at the corners
      const ux = ((bx - ax) / long) * half,
        uz = ((bz - az) / long) * half;
      const [px, pz, qx, qz] = [ax - ux * 0.5, az - uz * 0.5, bx + ux * 0.5, bz + uz * 0.5];
      const corners = [
        [px - uz, pz + ux],
        [px + uz, pz - ux],
        [qx + uz, qz - ux],
        [qx - uz, qz + ux],
      ];
      for (const k of [0, 1, 2, 0, 2, 3]) at.push(corners[k][0], y, corners[k][1]);
    }
  }
  return new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
}

// The straightest stretch of each street, where its name reads best
export type Stretch = { name: string; kind: Way; a: [number, number]; b: [number, number]; long: number };
export function stretches(roads: Road[]): Stretch[] {
  const out: Stretch[] = [];
  for (const { name, kind, path } of roads) {
    let best: Stretch | null = null,
      from = 0;
    for (let i = 1; i < path.length; i++) {
      const [a, b] = [path[from], path[i]],
        long = Math.hypot(b[0] - a[0], b[1] - a[1]);
      // Still straight if no corner on the way strays far from the line between the ends
      const bends = path
        .slice(from + 1, i)
        .some(([x, z]) => Math.abs((x - a[0]) * (b[1] - a[1]) - (z - a[1]) * (b[0] - a[0])) > 0.03 * long * long);
      if (bends) from = i - 1;
      else if (!best || long > best.long) best = { name, kind, a, b, long };
    }
    if (best) out.push(best);
  }
  return out.sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind) || b.long - a.long);
}

// Street names on the map, turned along the street and only where there is room for them
export class StreetNames {
  private list: (Stretch & { el: HTMLElement; w: number })[] = [];
  private v = new THREE.Vector3();

  constructor(private host: HTMLElement) {}

  set(roads: Road[]) {
    this.host.replaceChildren();
    this.list = stretches(roads).map((s) => {
      const el = Object.assign(document.createElement("span"), { textContent: s.name, className: s.kind });
      return { ...s, el, w: s.name.length * 6 + 8 };
    });
  }

  place(camera: THREE.Camera, w: number, h: number, left: number, on: boolean) {
    this.host.hidden = !on;
    if (!on) return;
    const spot = ([x, z]: [number, number]) => {
      this.v.set(x, 0, z).project(camera);
      return [((this.v.x + 1) / 2) * w, ((1 - this.v.y) / 2) * h];
    };
    const taken: [number, number, number][] = [],
      said = new Map<string, [number, number][]>();
    for (const s of this.list) {
      let show = false;
      if (taken.length < 30) {
        const [ax, ay] = spot(s.a),
          [bx, by] = spot(s.b),
          x = (ax + bx) / 2,
          y = (ay + by) / 2;
        const far = (list: [number, number][] = []) => list.every(([a, b]) => Math.hypot(a - x, b - y) > 420);
        show =
          Math.hypot(bx - ax, by - ay) > s.w * 1.15 &&
          x > left + s.w / 2 &&
          x < w - s.w / 2 &&
          y > 14 &&
          y < h - 14 &&
          far(said.get(s.name)) &&
          taken.every(([a, b, r]) => Math.hypot(a - x, b - y) > (r + s.w) / 2 + 4);
        if (show) {
          let turn = (Math.atan2(by - ay, bx - ax) * 180) / Math.PI;
          if (turn > 90) turn -= 180;
          if (turn <= -90) turn += 180;
          taken.push([x, y, s.w]);
          said.set(s.name, [...(said.get(s.name) ?? []), [x, y]]);
          s.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) rotate(${turn.toFixed(1)}deg) translate(-50%, -50%)`;
        }
      }
      if (show && !s.el.isConnected) this.host.appendChild(s.el);
      else if (!show && s.el.isConnected) s.el.remove();
    }
  }
}

// A street name painted flat on the ground, `tall` meters high. Its top points up the scene's own -z before it is turned
export function painted(name: string, tall: number, color: string, opacity: number) {
  const canvas = document.createElement("canvas"),
    pen = canvas.getContext("2d")!,
    font = "500 64px Geist, sans-serif";
  pen.font = font;
  canvas.width = Math.ceil(pen.measureText(name).width) + 16;
  canvas.height = 88;
  pen.font = font;
  pen.fillStyle = color;
  pen.textBaseline = "middle";
  pen.fillText(name, 8, 46);
  const map = new THREE.CanvasTexture(canvas);
  map.anisotropy = 8;
  map.colorSpace = THREE.SRGBColorSpace;
  const wide = (tall * canvas.width) / canvas.height,
    mesh = new THREE.Mesh(
      new THREE.PlaneGeometry(wide, tall).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ map, transparent: true, opacity, depthWrite: false }),
    );
  mesh.addEventListener("removed", () => map.dispose());
  return { mesh, wide };
}
