import * as THREE from "three";
import { MapControls } from "three/addons/controls/MapControls.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import type { Level, Pick } from "../api";
import { ELECTRIC, PINE, SUN } from "../colors";
import { project, unproject } from "../geo";
import { calm, clamp, Flight, Pins, pose, type Pose } from "./view";

// The country as a field of dots. Each dot stands as tall as the grid is strong there. Zooming in
// brings out the real wires, substations and power plants. Built by scripts/build_map.py.
// One unit is a kilometer: x runs east, z runs south, y is up.

type Info = {
  units: number; cell_km: number; dots: number; lines: { kv: number; lines: number; points: number }[]; subs: number; plants: number;
  states: { id: string; name: string; at: [number, number]; rings: number[][] }[];
  towns: [name: string, state: string, x: number, y: number, pop: number][];
};
type Layer = { material: THREE.Material & { opacity: number }; object: THREE.Object3D; alpha: (across: number) => number };
export type MapEvents = { onSite: (id: number) => void; onSpot: (lon: number, lat: number, near: string) => void; onClose: (close: boolean) => void };

const HOME: Pose = { x: -40, z: 60, far: 6600, tilt: 34, turn: 0 };
const FOV = 30;

// 0 at `from`, 1 at `to`, whichever way round they are
const fade = (v: number, from: number, to: number) => clamp((v - from) / (to - from));

const DOTS_VERTEX = /* glsl */ `
  attribute float score;
  attribute float level;
  uniform float uKm, uLift, uGrow, uDpr, uCell, uTip;
  varying vec3 vColor;
  varying float vAlpha;
  vec3 ramp(float s) {
    vec3 a = vec3(0.80, 0.875, 0.835), b = vec3(0.44, 0.80, 0.63), c = vec3(0.086, 0.769, 0.475), d = vec3(0.02, 0.42, 0.26);
    return s < 0.4 ? mix(a, b, s / 0.4) : s < 0.75 ? mix(b, c, (s - 0.4) / 0.35) : mix(c, d, (s - 0.75) / 0.25);
  }
  void main() {
    float s = score / 100.0;
    // Rises in a wave from the west coast on the way in
    float grown = smoothstep(0.0, 1.0, clamp(uGrow * 2.0 - (position.x + 2400.0) / 4800.0, 0.0, 1.0));
    // Fewer dots from far away, more as the spaces between them open up
    float px = uCell / uKm;
    float far = clamp(log2(7.0 / px), 0.0, 2.0);
    float shown = level > 3.5 ? 1.0 : level > 1.5 ? clamp(2.0 - far, 0.0, 1.0) : clamp(1.0 - far, 0.0, 1.0);
    vec3 p = position;
    p.y = pow(s, 1.9) * uLift * grown * uTip;
    gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
    gl_PointSize = min(px * exp2(far) * 0.46, 5.5) * uDpr * (0.8 + 0.45 * s);
    vColor = ramp(s);
    vAlpha = shown * mix(0.0, 1.0, grown);
    if (shown < 0.01) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  }
`;

export class MapView {
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(FOV, 1, 10, 30000);
  controls: MapControls;
  flight: Flight;
  dirty = true;
  private layers: Layer[] = [];
  private uniforms = { uKm: { value: 5 }, uLift: { value: 0 }, uGrow: { value: 0 }, uDpr: { value: 1 }, uCell: { value: 8 }, uTip: { value: 1 } };
  private markers: Pins;
  private names: Pins;
  private labels: { el: HTMLElement; x: number; z: number; w: number; pop: number; at: THREE.Vector3 }[] = [];
  private info: Info | null = null;
  private stateLines = new Map<string, THREE.LineSegments>();
  private size = { w: 1, h: 1, left: 0 };
  private moved = false; // someone has already gone somewhere
  private close = false; // near enough to see single substations
  private down: { x: number; y: number } | null = null;
  private picked = new Map<number, HTMLButtonElement>();

  constructor(private canvas: HTMLCanvasElement, overlay: HTMLElement, private events: MapEvents) {
    this.controls = new MapControls(this.camera, canvas);
    Object.assign(this.controls, { enableDamping: true, dampingFactor: 0.12, zoomToCursor: true, minDistance: 25, maxDistance: 8200, maxPolarAngle: 1.12, zoomSpeed: 1.4, screenSpacePanning: false });
    this.controls.addEventListener("change", () => (this.dirty = true));
    this.controls.addEventListener("start", () => {
      this.moved = true;
      this.flight.stop();
    });
    this.flight = new Flight(this);
    const layer = (name: string) => overlay.appendChild(Object.assign(document.createElement("div"), { className: name }));
    this.names = new Pins(layer("map-names"));
    this.markers = new Pins(layer("map-markers"));
    pose(this, HOME);
    canvas.addEventListener("pointerdown", this.press);
    canvas.addEventListener("pointerup", this.release);
  }

  async load() {
    const bin = async (name: string) => (await fetch(`map/${name}`)).arrayBuffer();
    const [info, dots, lines, points] = await Promise.all([fetch("map/map.json").then((r) => r.json() as Promise<Info>), bin("dots.bin"), bin("lines.bin"), bin("points.bin")]);
    this.info = info;
    this.addLand(info);
    this.addDots(info, dots);
    this.addLines(info, lines);
    this.addPoints(info, points);
    this.addNames(info);
    this.uniforms.uGrow.value = calm() ? 1 : 0;
    if (!this.moved) pose(this, { ...HOME, far: this.fit(4500, 3000) });
    this.dirty = true;
  }

  // ---------- building the scene ----------

  private addLand(info: Info) {
    const fill = new THREE.MeshBasicMaterial({ color: "#ffffff", transparent: true, opacity: 0.72, depthWrite: false });
    for (const s of info.states) {
      const edge: number[] = [];
      for (const ring of s.rings) {
        const shape = new THREE.Shape();
        for (let i = 0; i < ring.length; i += 2) {
          if (i) shape.lineTo(ring[i], ring[i + 1]);
          else shape.moveTo(ring[0], ring[1]);
          if (i) edge.push(ring[i - 2], 0, -ring[i - 1], ring[i], 0, -ring[i + 1]);
        }
        const land = new THREE.Mesh(new THREE.ShapeGeometry(shape), fill);
        land.rotation.x = -Math.PI / 2;
        land.renderOrder = 0;
        this.scene.add(land);
      }
      const line = new THREE.LineSegments(
        new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(edge, 3)),
        new THREE.LineBasicMaterial({ color: "#bfd2c7", transparent: true, opacity: 0.8, depthWrite: false }),
      );
      line.renderOrder = 1;
      this.stateLines.set(s.id, line);
      this.scene.add(line);
    }
  }

  private addDots(info: Info, buf: ArrayBuffer) {
    const n = info.dots, xy = new Int16Array(buf, 0, n * 2), score = new Uint8Array(buf, n * 4, n), level = new Uint8Array(buf, n * 5, n);
    const at = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      at[3 * i] = xy[2 * i] / info.units;
      at[3 * i + 2] = -xy[2 * i + 1] / info.units;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(at, 3));
    geo.setAttribute("score", new THREE.BufferAttribute(score, 1));
    geo.setAttribute("level", new THREE.BufferAttribute(level, 1));
    const round = /* glsl */ `
      varying vec3 vColor; varying float vAlpha;
      void main() {
        float d = length(gl_PointCoord - 0.5);
        float a = vAlpha * (1.0 - smoothstep(0.40, 0.5, d));
        if (a < 0.02) discard;
        gl_FragColor = vec4(vColor, a);
      }`;
    const dots = new THREE.Points(geo, new THREE.ShaderMaterial({ uniforms: this.uniforms, vertexShader: DOTS_VERTEX, fragmentShader: round, transparent: true, depthWrite: false }));
    dots.renderOrder = 5;
    dots.frustumCulled = false;

    // A faint stem under each tall dot, so height reads even from straight above
    const tall: number[] = [];
    for (let i = 0; i < n; i++) if (score[i] >= 55) tall.push(i);
    const sAt = new Float32Array(tall.length * 6), sScore = new Uint8Array(tall.length * 2), sLevel = new Uint8Array(tall.length * 2), tip = new Float32Array(tall.length * 2);
    tall.forEach((i, k) => {
      for (const e of [0, 1]) {
        sAt.set(at.subarray(3 * i, 3 * i + 3), 6 * k + 3 * e);
        sScore[2 * k + e] = score[i];
        sLevel[2 * k + e] = level[i];
        tip[2 * k + e] = e;
      }
    });
    const sGeo = new THREE.BufferGeometry();
    sGeo.setAttribute("position", new THREE.BufferAttribute(sAt, 3));
    sGeo.setAttribute("score", new THREE.BufferAttribute(sScore, 1));
    sGeo.setAttribute("level", new THREE.BufferAttribute(sLevel, 1));
    sGeo.setAttribute("tip", new THREE.BufferAttribute(tip, 1));
    const stems = new THREE.LineSegments(sGeo, new THREE.ShaderMaterial({
      uniforms: this.uniforms, transparent: true, depthWrite: false,
      vertexShader: DOTS_VERTEX.replace("attribute float level;", "attribute float level; attribute float tip;").replace("* uTip", "* tip").replace("vAlpha = shown", "vAlpha = 0.34 * tip * shown"),
      fragmentShader: /* glsl */ `varying vec3 vColor; varying float vAlpha; void main() { gl_FragColor = vec4(vColor, vAlpha); }`,
    }));
    stems.renderOrder = 4;
    stems.frustumCulled = false;
    this.scene.add(stems, dots);
  }

  private addLines(info: Info, buf: ArrayBuffer) {
    const total = info.lines.reduce((n, l) => n + l.points, 0), rows = info.lines.reduce((n, l) => n + l.lines, 0);
    const xy = new Int16Array(buf, 0, total * 2), sizes = new Uint16Array(buf, total * 4, rows);
    // Weak wires only matter close in. The backbone is always there. `across` is how many km the view spans
    const look: Record<number, { color: string; width: number; alpha: (across: number) => number }> = {
      0: { color: "#7fa694", width: 1, alpha: (a) => 0.8 * fade(a, 420, 180) },
      100: { color: "#4f9a79", width: 1, alpha: (a) => 0.75 * fade(a, 1500, 600) },
      220: { color: "#1c8a5a", width: 1.3, alpha: (a) => 0.85 * fade(a, 3200, 1400) },
      345: { color: "#0f7a4c", width: 1.5, alpha: (a) => 0.3 + 0.6 * fade(a, 4500, 1500) },
      500: { color: "#075c39", width: 2, alpha: (a) => 0.42 + 0.5 * fade(a, 4500, 1500) },
    };
    let p = 0, r = 0;
    for (const l of info.lines) {
      const seg = new Float32Array((l.points - l.lines) * 6);
      let k = 0;
      for (let i = 0; i < l.lines; i++) {
        const n = sizes[r++];
        for (let j = 0; j < n; j++, p++)
          if (j) {
            seg.set([xy[2 * p - 2] / info.units, 0, -xy[2 * p - 1] / info.units, xy[2 * p] / info.units, 0, -xy[2 * p + 1] / info.units], k);
            k += 6;
          }
      }
      const style = look[l.kv];
      if (l.kv >= 220) {
        const geo = new LineSegmentsGeometry().setPositions(seg);
        const material = new LineMaterial({ color: style.color, linewidth: style.width, transparent: true, depthWrite: false });
        this.addLayer(new LineSegments2(geo, material), material, style.alpha, 3);
      } else {
        const material = new THREE.LineBasicMaterial({ color: style.color, transparent: true, depthWrite: false });
        this.addLayer(new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(seg, 3)), material), material, style.alpha, 2);
      }
    }
  }

  private addLayer(object: THREE.Object3D, material: Layer["material"], alpha: Layer["alpha"], order: number) {
    object.renderOrder = order;
    object.frustumCulled = false;
    this.scene.add(object);
    this.layers.push({ object, material, alpha });
  }

  private addPoints(info: Info, buf: ArrayBuffer) {
    const set = (offset: number, n: number, color: string, ring: number, size: (v: number) => number, alpha: Layer["alpha"], order: number) => {
      const xy = new Int16Array(buf, offset, n * 2), v = new Uint16Array(buf, offset + n * 4, n);
      const at = new Float32Array(n * 3), px = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        at[3 * i] = xy[2 * i] / info.units;
        at[3 * i + 2] = -xy[2 * i + 1] / info.units;
        px[i] = size(v[i]);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(at, 3));
      geo.setAttribute("px", new THREE.BufferAttribute(px, 1));
      const material = new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, depthTest: false,
        uniforms: { ...this.uniforms, uColor: { value: new THREE.Color(color) }, uAlpha: { value: 0 }, uRing: { value: ring } },
        vertexShader: /* glsl */ `attribute float px; uniform float uDpr, uKm; varying float vPx;
          void main() { gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); vPx = px * clamp(1.0 / pow(uKm, 0.35), 0.75, 1.7) * uDpr; gl_PointSize = vPx + 2.0; }`,
        fragmentShader: /* glsl */ `uniform vec3 uColor; uniform float uAlpha, uRing; varying float vPx;
          void main() {
            float d = length(gl_PointCoord - 0.5) * (vPx + 2.0), r = vPx * 0.5;
            float disc = 1.0 - smoothstep(r - 1.0, r, d);
            float inner = 1.0 - smoothstep(r * uRing - 1.0, r * uRing, d);
            gl_FragColor = vec4(mix(uColor, vec3(1.0), inner * step(0.01, uRing)), disc * uAlpha);
            #include <colorspace_fragment>
          }`,
      });
      Object.defineProperty(material, "opacity", { set: (a: number) => (material.uniforms.uAlpha.value = a), get: () => material.uniforms.uAlpha.value });
      this.addLayer(new THREE.Points(geo, material), material, alpha, order);
    };
    // Substations are rings that grow with voltage. Power plants are amber, and grow with what they make
    set(0, info.subs, "#0b6b45", 0.55, (kv) => (kv >= 345 ? 8.5 : kv >= 220 ? 7 : kv >= 100 ? 5.5 : 4), (a) => fade(a, 420, 200), 7);
    set(info.subs * 6, info.plants, SUN, 0, (mw) => Math.min(3 + Math.sqrt(mw) / 5, 13), (a) => 0.85 * fade(a, 1500, 700), 6);
  }

  private addNames(info: Info) {
    const add = (text: string, cls: string, x: number, y: number, pop: number, w: number) => {
      const el = Object.assign(document.createElement("span"), { className: cls, textContent: text });
      this.labels.push({ el, x, z: -y, w, pop, at: new THREE.Vector3(x, 0, -y) });
    };
    for (const [name, , x, y, pop] of info.towns) add(name, "town", x, y, pop, name.length * 6 + 14);
  }

  // Biggest towns first, skipping any that would sit on top of one already placed
  private layNames() {
    if (!this.info) return;
    const across = this.across(), least = 700_000 * clamp(across / 4500, 0.02, 1.4), taken: [number, number, number][] = [];
    const v = new THREE.Vector3(), show = new Set<HTMLElement>();
    for (const l of this.labels) {
      if (l.pop < least || show.size > 44) break;
      v.copy(l.at).project(this.camera);
      const x = ((v.x + 1) / 2) * this.size.w, y = ((1 - v.y) / 2) * this.size.h;
      if (v.z > 1 || x < this.size.left + 8 || x > this.size.w || y < 0 || y > this.size.h) continue;
      if (taken.some(([a, b, w]) => Math.abs(a - x) < (w + l.w) / 2 + 6 && Math.abs(b - y) < 20)) continue;
      taken.push([x, y, l.w]);
      show.add(l.el);
      if (!l.el.isConnected) this.names.add(l.el, l.at);
    }
    for (const l of this.labels) if (l.el.isConnected && !show.has(l.el)) this.names.remove(l.el);
  }

  // ---------- what the app asks of it ----------

  setPicks(picks: Pick[]) {
    this.markers.clear();
    this.picked.clear();
    // Drawn last to first, so the best site sits on top
    [...picks].reverse().forEach((s) => {
      const { x, y } = project(s.lon, s.lat);
      const el = document.createElement("button");
      el.className = `marker ${s.level}`;
      el.setAttribute("aria-label", `Open ${s.name}, score ${s.score}`);
      el.append(document.createElement("i"), Object.assign(document.createElement("b"), { textContent: s.name }));
      el.addEventListener("click", () => this.events.onSite(s.id));
      this.picked.set(s.id, el);
      this.markers.add(el, new THREE.Vector3(x, 0, -y));
    });
    this.dirty = true;
  }

  light(id: number | null) {
    for (const [k, el] of this.picked) el.classList.toggle("lit", k === id);
  }

  showState(id: string | null) {
    for (const [k, line] of this.stateLines) (line.material as THREE.LineBasicMaterial).color.set(k === id ? PINE : "#bfd2c7");
    this.dirty = true;
  }

  // Pins one more element to the map: the card that follows a click
  follow(el: HTMLElement | null, spot?: { lon: number; lat: number }) {
    this.stray?.clear();
    this.stray = null;
    if (!el || !spot) return;
    const { x, y } = project(spot.lon, spot.lat);
    this.stray = new Pins(this.markers.host);
    this.stray.add(el, new THREE.Vector3(x, 0, -y));
    this.dirty = true;
  }
  private stray: Pins | null = null;

  home(seconds = 1.6) {
    this.showState(null);
    this.flight.go({ ...HOME, far: this.fit(4500, 3000) }, seconds);
  }

  // Frames everything in the list, or a circle around one spot
  frame(points: { lon: number; lat: number }[], least = 260, seconds = 1.6) {
    if (!points.length) return this.home(seconds);
    this.moved = true;
    const xy = points.map((p) => project(p.lon, p.lat)), xs = xy.map((p) => p.x), ys = xy.map((p) => p.y);
    const w = Math.max(...xs) - Math.min(...xs), h = Math.max(...ys) - Math.min(...ys);
    this.flight.go({ x: (Math.max(...xs) + Math.min(...xs)) / 2, z: -(Math.max(...ys) + Math.min(...ys)) / 2, far: this.fit(Math.max(w * 1.3, least), Math.max(h * 1.5, least)), tilt: 38, turn: 0 }, seconds);
  }

  dive(lon: number, lat: number, done: () => void) {
    this.moved = true;
    const { x, y } = project(lon, lat);
    this.flight.go({ x, z: -y, far: 45, tilt: 52, turn: 18 }, 1.7, done);
  }

  private fit(w: number, h: number) {
    const free = (this.size.w - this.size.left) / this.size.h, half = Math.tan((FOV * Math.PI) / 360);
    return clamp(Math.max(w / free, h * 0.92) / 2 / half, 60, 8000);
  }

  // How many km the view spans, side to side
  private across() {
    return this.uniforms.uKm.value * (this.size.w - this.size.left);
  }

  // ---------- clicks ----------

  private press = (e: PointerEvent) => (this.down = { x: e.clientX, y: e.clientY });

  private release = (e: PointerEvent) => {
    if (!this.active || !this.down || e.button !== 0 || Math.hypot(e.clientX - this.down.x, e.clientY - this.down.y) > 5) return;
    const r = this.canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), this.camera);
    const hit = ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
    if (!hit || !this.info) return;
    const { lon, lat } = unproject(hit.x, -hit.z);
    let best = this.info.towns[0], close = Infinity;
    for (const t of this.info.towns) {
      const d = Math.hypot(t[2] - hit.x, t[3] + hit.z);
      if (d < close) [best, close] = [t, d];
    }
    const mi = Math.round(close / 1.609);
    this.events.onSpot(lon, lat, mi < 2 ? `${best[0]}, ${best[1]}` : `${mi} mi from ${best[0]}, ${best[1]}`);
  };

  // ---------- every frame ----------

  active = true;

  set shown(on: boolean) {
    this.active = on;
    this.controls.enabled = on;
    this.names.host.hidden = this.markers.host.hidden = !on;
    this.dirty = true;
  }

  resize(w: number, h: number, left: number, dpr: number) {
    this.size = { w, h, left };
    this.camera.aspect = w / h;
    // The panel covers the left side, so the middle of the view moves right by half of it
    this.camera.setViewOffset(w, h, -left / 2, 0, w, h);
    this.uniforms.uDpr.value = dpr;
    for (const l of this.layers) if (l.material instanceof LineMaterial) l.material.resolution.set(w, h);
    this.dirty = true;
  }

  // Returns true when there is something new to draw
  step(dt: number) {
    if (!this.active) return false;
    const flying = this.flight.step(dt);
    if (!flying) this.controls.update();
    const growing = this.info !== null && this.uniforms.uGrow.value < 1;
    if (growing) this.uniforms.uGrow.value = Math.min(1, this.uniforms.uGrow.value + dt / 2.2);
    if (!flying && !growing && !this.dirty) return false;
    this.dirty = false;

    const far = this.camera.position.distanceTo(this.controls.target);
    this.camera.near = far / 60;
    this.camera.far = far * 8;
    this.camera.updateProjectionMatrix();
    this.uniforms.uKm.value = (2 * far * Math.tan((FOV * Math.PI) / 360)) / this.size.h;
    const across = this.across();
    this.uniforms.uLift.value = this.uniforms.uKm.value * (12 + 66 * fade(across, 150, 2500));
    for (const l of this.layers) {
      const a = l.alpha(across);
      l.material.opacity = a;
      l.object.visible = a > 0.01;
    }
    this.layNames();
    this.camera.updateMatrixWorld();
    for (const p of [this.names, this.markers, this.stray]) p?.place(this.camera, this.size.w, this.size.h);
    if (across < 700 !== this.close) this.events.onClose((this.close = across < 700));
    return true;
  }
}

export const LEVEL_COLOR: Record<Level, string> = { yes: ELECTRIC, maybe: "#e0a02a", no: "#c8644a" };
