import * as THREE from "three";

// A camera that circles a point on the ground, and smooth flights between two such spots.

export type Pose = { x: number; z: number; far: number; tilt: number; turn: number }; // far = distance, angles in degrees

export const ease = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
export const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
export const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

type Rig = {
  camera: THREE.PerspectiveCamera;
  controls: { target: THREE.Vector3; enabled: boolean; update: () => unknown };
};

export function pose({ camera, controls }: Rig, p: Pose) {
  const tilt = (p.tilt * Math.PI) / 180,
    turn = (p.turn * Math.PI) / 180;
  controls.target.set(p.x, 0, p.z);
  camera.position.set(
    p.x + p.far * Math.sin(tilt) * Math.sin(turn),
    p.far * Math.cos(tilt),
    p.z + p.far * Math.sin(tilt) * Math.cos(turn),
  );
  camera.lookAt(controls.target);
}

export function poseOf({ camera, controls }: Rig): Pose {
  const d = camera.position.clone().sub(controls.target),
    far = d.length();
  return {
    x: controls.target.x,
    z: controls.target.z,
    far,
    tilt: (Math.acos(clamp(d.y / far, -1, 1)) * 180) / Math.PI,
    turn: (Math.atan2(d.x, d.z) * 180) / Math.PI,
  };
}

// The closest the camera can stand at one angle and still see every point, with the points in the middle of the free part
// of the screen. `wide` and `tall` are how much of the view that part takes: half its size over the length of the lens
export function frame(points: number[][], tilt: number, turn: number, wide: number, tall: number): Pose {
  const a = (tilt * Math.PI) / 180,
    b = (turn * Math.PI) / 180,
    out = [Math.sin(a) * Math.sin(b), Math.cos(a), Math.sin(a) * Math.cos(b)],
    right = [Math.cos(b), 0, -Math.sin(b)],
    up = [-Math.cos(a) * Math.sin(b), Math.sin(a), -Math.cos(a) * Math.cos(b)];
  const dot = (p: number[], q: number[]) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
  // Along one axis: the spot halfway between the two edges of the view, and how far back both edges clear the points
  const side = (axis: number[], k: number) => {
    const hi = Math.max(...points.map((p) => dot(p, axis) + k * dot(p, out))),
      lo = Math.min(...points.map((p) => dot(p, axis) - k * dot(p, out)));
    return [(hi + lo) / 2, (hi - lo) / (2 * k)];
  };
  const [x, backX] = side(right, wide),
    [y, backY] = side(up, tall),
    back = Math.max(backX, backY),
    eye = out.map((o, i) => o * back + right[i] * x + up[i] * y),
    far = eye[1] / out[1]; // straight on until it meets the ground
  return { x: eye[0] - out[0] * far, z: eye[2] - out[2] * far, far, tilt, turn };
}

export class Flight {
  private from: Pose | null = null;
  private to: Pose | null = null;
  private t = 0;
  private seconds = 1;
  private done: (() => void) | null = null;

  constructor(private rig: Rig) {}

  get going() {
    return this.to !== null;
  }

  go(to: Partial<Pose>, seconds: number, done?: () => void) {
    this.from = poseOf(this.rig);
    this.to = { ...this.from, ...to };
    // Turn the short way round
    this.from.turn = this.to.turn + ((((this.from.turn - this.to.turn) % 360) + 540) % 360) - 180;
    this.t = 0;
    this.seconds = calm() ? 0.001 : seconds;
    this.done = done ?? null;
    this.rig.controls.enabled = false;
  }

  stop() {
    this.to = null;
    this.done = null;
    this.rig.controls.enabled = true;
  }

  step(dt: number) {
    if (!this.from || !this.to) return false;
    this.t = Math.min(1, this.t + dt / this.seconds);
    const k = ease(this.t),
      a = this.from,
      b = this.to;
    // Distance changes by ratio, so a zoom from the whole country to one field feels even
    pose(this.rig, {
      x: mix(a.x, b.x, k),
      z: mix(a.z, b.z, k),
      far: a.far * (b.far / a.far) ** k,
      tilt: mix(a.tilt, b.tilt, k),
      turn: mix(a.turn, b.turn, k),
    });
    if (this.t === 1) {
      const done = this.done;
      this.stop();
      this.rig.controls.update();
      done?.();
    }
    return true;
  }
}

const FLOAT = 16; // pixels between a tag and its point, less the space tags keep between them. The rest is in the style

export type Rect = { x: number; y: number; w: number; h: number };
type Spot = Rect & { el: HTMLElement };
const meets = (a: Rect, b: Rect) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

// Text pinned to points in the scene. Plain HTML, so it stays sharp and can be read aloud.
// Ones added with `spread` slide up out of each other's way. `inside` keeps one from hanging over the edge.
export class Pins {
  private items = new Map<HTMLElement, THREE.Vector3>();
  private lift = new Map<HTMLElement, number>();
  private v = new THREE.Vector3();

  constructor(public host: HTMLElement) {}

  // Holds an element that is centered on its point inside the free part of the view. --shift is how far it moved,
  // so the dashed line under it can stay on the point
  inside: { el: HTMLElement; left: number } | null = null;

  add(el: HTMLElement, at: THREE.Vector3, spread = false) {
    this.items.set(el, at);
    if (spread) this.lift.set(el, 0);
    this.host.appendChild(el);
    return el;
  }

  spots() {
    return this.items.values();
  }

  remove(el: HTMLElement) {
    this.items.delete(el);
    this.lift.delete(el);
    el.remove();
  }

  clear() {
    for (const el of this.items.keys()) el.remove();
    this.items.clear();
    this.lift.clear();
  }

  taken: Spot[] = []; // where the text is on screen now

  // Nothing is drawn below `bottom`, where something else covers the view
  place(camera: THREE.Camera, width: number, height: number, bottom = height) {
    const taken = (this.taken = [] as Spot[]);
    // The ones that can't move go first, so the others make room for them
    const order = this.lift.size
      ? [...this.items].sort((a, b) => +this.lift.has(a[0]) - +this.lift.has(b[0]))
      : this.items;
    for (const [el, at] of order) {
      this.v.copy(at).project(camera);
      const x = ((this.v.x + 1) / 2) * width,
        y = ((1 - this.v.y) / 2) * height;
      const off = this.v.z > 1 || x < -200 || y < -100 || x > width + 200 || y > height + 100;
      el.style.visibility = off ? "hidden" : "";
      // One the page itself hides from this distance takes no room from the others
      if (off || (this.lift.size && getComputedStyle(el).visibility === "hidden")) continue;
      el.classList.toggle("flip", x > width - 280);
      const was = this.lift.get(el);
      if (was === undefined || el.hidden) {
        let shift = 0;
        if (this.inside?.el === el) {
          const half = (el.firstElementChild as HTMLElement | null)?.offsetWidth ?? 0;
          shift = clamp(x, this.inside.left + half / 2 + 8, width - half / 2 - 8) - x;
          el.style.setProperty("--shift", `${shift.toFixed(1)}px`);
        }
        // One that would cover another hangs a little lower instead
        const box = { el, x: x + el.offsetLeft, y: y + el.offsetTop, w: el.offsetWidth, h: el.offsetHeight };
        if (this.lift.size)
          for (let tries = 0; tries < taken.length; tries++) {
            const hit = taken.find((b) => meets(box, b));
            if (!hit) break;
            box.y = hit.y + hit.h + 1;
          }
        el.style.transform = `translate(${(x + shift).toFixed(1)}px, ${(box.y - el.offsetTop).toFixed(1)}px)`;
        if (this.lift.size && !el.hidden) {
          if (box.y + box.h > bottom) el.style.visibility = "hidden";
          else taken.push(box);
        }
        continue;
      }
      const w = el.offsetWidth + 6,
        h = el.offsetHeight + 6;
      // Stay readable at the edge while the spot itself is still in view
      // They float over their point, so one near the top comes down to stay in view
      const top = y > 0 ? 8 : -1e6,
        over = y - h - FLOAT;
      const box = { el, x: x > 0 && x < width ? Math.min(x, width - w - 6) : x, y: Math.max(over, top), w, h };
      // Right over its point, or else the closest free place above or below another tag
      const free = [box.y, ...taken.flatMap((b) => [b.y - h, b.y + b.h])]
        .filter((y) => y >= top && y + h <= bottom && !taken.some((b) => meets({ ...box, y }, b)))
        .sort((a, b) => Math.abs(a - over) - Math.abs(b - over));
      box.y = free[0] ?? box.y;
      if (box.y + h > bottom) el.style.visibility = "hidden";
      else taken.push(box);
      const now = mix(was, box.y - over, 0.25);
      this.lift.set(el, now);
      el.style.setProperty("--drop", `${Math.max(-30, -now).toFixed(1)}px`); // the dashed line back down to the point
      el.style.transform = `translate(${box.x.toFixed(1)}px, ${(y + now).toFixed(1)}px)`;
    }
  }

  // The same tags on a picture, in the look the page gives them. None go where the caption will stand
  draw(pen: CanvasRenderingContext2D, caption?: Rect) {
    pen.textBaseline = "middle";
    for (const { el, x, y, w, h } of this.taken) {
      if (caption && meets({ x, y, w, h }, caption)) continue;
      const look = getComputedStyle(el);
      if (look.display === "none" || look.visibility === "hidden" || +look.opacity < 0.1) continue;
      pen.globalAlpha = +look.opacity;
      pen.beginPath();
      pen.roundRect(x, y, el.offsetWidth, el.offsetHeight, parseFloat(look.borderRadius));
      pen.fillStyle = look.backgroundColor;
      pen.fill();
      pen.strokeStyle = look.borderTopColor;
      if (parseFloat(look.borderTopWidth)) pen.stroke();
      for (const part of [...el.children] as HTMLElement[]) {
        const text = getComputedStyle(part);
        if (!part.textContent || text.display === "none") continue;
        pen.font = `${text.fontWeight} ${text.fontSize} ${text.fontFamily}`;
        pen.fillStyle = text.color;
        pen.fillText(part.textContent, x + part.offsetLeft, y + part.offsetTop + part.offsetHeight / 2);
      }
    }
    pen.globalAlpha = 1;
  }
}

export function dispose(root: THREE.Object3D) {
  root.traverse((o) => {
    const mesh = o as THREE.Mesh;
    mesh.geometry?.dispose();
    if (o instanceof THREE.InstancedMesh) o.dispose();
    for (const m of [mesh.material].flat()) m?.dispose();
  });
}
