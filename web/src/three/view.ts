import * as THREE from "three";

// A camera that circles a point on the ground, and smooth flights between two such spots.

export type Pose = { x: number; z: number; far: number; tilt: number; turn: number }; // far = distance, angles in degrees

export const ease = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
export const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
export const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

type Rig = { camera: THREE.PerspectiveCamera; controls: { target: THREE.Vector3; enabled: boolean; update: () => unknown } };

export function pose({ camera, controls }: Rig, p: Pose) {
  const tilt = (p.tilt * Math.PI) / 180, turn = (p.turn * Math.PI) / 180;
  controls.target.set(p.x, 0, p.z);
  camera.position.set(p.x + p.far * Math.sin(tilt) * Math.sin(turn), p.far * Math.cos(tilt), p.z + p.far * Math.sin(tilt) * Math.cos(turn));
  camera.lookAt(controls.target);
}

export function poseOf({ camera, controls }: Rig): Pose {
  const d = camera.position.clone().sub(controls.target), far = d.length();
  return { x: controls.target.x, z: controls.target.z, far, tilt: (Math.acos(clamp(d.y / far, -1, 1)) * 180) / Math.PI, turn: (Math.atan2(d.x, d.z) * 180) / Math.PI };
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
    const k = ease(this.t), a = this.from, b = this.to;
    // Distance changes by ratio, so a zoom from the whole country to one field feels even
    pose(this.rig, { x: mix(a.x, b.x, k), z: mix(a.z, b.z, k), far: a.far * (b.far / a.far) ** k, tilt: mix(a.tilt, b.tilt, k), turn: mix(a.turn, b.turn, k) });
    if (this.t === 1) {
      const done = this.done;
      this.stop();
      this.rig.controls.update();
      done?.();
    }
    return true;
  }
}

// Text pinned to points in the scene. Plain HTML, so it stays sharp and can be read aloud.
export class Pins {
  private items = new Map<HTMLElement, THREE.Vector3>();
  private v = new THREE.Vector3();

  constructor(public host: HTMLElement) {}

  add(el: HTMLElement, at: THREE.Vector3) {
    this.items.set(el, at);
    this.host.appendChild(el);
    return el;
  }

  remove(el: HTMLElement) {
    this.items.delete(el);
    el.remove();
  }

  clear() {
    for (const el of this.items.keys()) el.remove();
    this.items.clear();
  }

  place(camera: THREE.Camera, width: number, height: number) {
    for (const [el, at] of this.items) {
      this.v.copy(at).project(camera);
      const x = ((this.v.x + 1) / 2) * width, y = ((1 - this.v.y) / 2) * height;
      const off = this.v.z > 1 || x < -200 || y < -100 || x > width + 200 || y > height + 100;
      el.style.visibility = off ? "hidden" : "";
      if (!off) el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    }
  }
}

export function dispose(root: THREE.Object3D) {
  root.traverse((o) => {
    const mesh = o as THREE.Mesh;
    mesh.geometry?.dispose();
    for (const m of [mesh.material].flat()) m?.dispose();
  });
}
