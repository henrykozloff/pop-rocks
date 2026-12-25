import * as THREE from "three";
import { MapControls } from "three/addons/controls/MapControls.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import type { Level } from "../api";
import { PINE, SUN } from "../colors";
import { project, unproject } from "../geo";
import { FloorLayer, type Hit } from "./floor";
import { StreetNames } from "./streets";
import { calm, clamp, Flight, frame, mix, Pins, pose, poseOf, type Pose } from "./view";

// The country as a field of dots, darker where the grid is stronger. On top of it stands one of two things: the
// country's industrial floor (floor.ts), or the open sites Pop Rocks knows, tall and green where the grid can feed
// the plant on the panel, flat and gray where it can't. Both move as the plan changes. Zooming in brings out the
// real wires, substations and power plants. The files come from scripts/build_map.py.
// One unit is a kilometer: x runs east, z runs south, y is up.

type Info = {
  units: number;
  cell_km: number;
  dots: number;
  lines: { kv: number; lines: number; points: number }[];
  subs: number;
  plants: number;
  states: { id: string; name: string; at: [number, number]; rings: number[][] }[];
  towns: [name: string, state: string, x: number, y: number, pop: number][];
};
type Layer = {
  material: THREE.Material & { opacity: number };
  object: THREE.Object3D;
  alpha: (across: number) => number;
  color?: string;
};
const PALE = new THREE.Color("#c9ded3");
type Point = { lon: number; lat: number };
export type Ring = Point & {
  id: number;
  name: string;
  score?: number;
  level: Level | "half" | "short";
};
// How close the view is: the whole country, near enough for a dot a building, then for wires, or right over the roofs
export type Near = "far" | "dots" | "close" | "roofs";
export type MapEvents = {
  onSite: (id: number) => void;
  onSpot: (lon: number, lat: number) => void;
  onBuilding: (at: { lon: number; lat: number }) => void;
  onClose: (close: Near) => void;
};

const HOME: Pose = { x: -40, z: 60, far: 6600, tilt: 47, turn: 0 };
const ROOFS = 13; // km across: from here down the buildings show their real outlines
const FOV = 30;

// 0 at `from`, 1 at `to`, whichever way round they are
const fade = (v: number, from: number, to: number) => clamp((v - from) / (to - from));

// A numbered spot on a picture of the map, in the colors the rings have on the page
export type Mark = Point & { no: number; level: Ring["level"]; place: string }; // "Ontario, CA"
const MARK = 12, // how wide one is, from its middle, in pixels
  TOWN = 40, // the least a picture shows, in km
  COAST = 2800, // and from here on it shows all of the country
  LOOK = {
    yes: { fill: "#0b6b45", line: "#ffffff", ink: "#ffffff" },
    half: { fill: "#ffffff", line: "#0b6b45", ink: "#0b6b45" },
    short: { fill: "#ffffff", line: "#9c4a08", ink: "#9c4a08" },
  };

const EDGE = "#9db8aa";
// What a screen reader says for the picture behind the panel
const MAP = "Map of the country. Arrow keys move it, plus and minus zoom, and Enter opens what is in the middle",
  BLUEPRINT = "Blueprint of the building with its power lines. The numbers in it are in the panel too";

const DOTS_VERTEX = /* glsl */ `
  attribute float score;
  attribute float level;
  uniform float uKm, uGrow, uDpr, uCell, uQuiet;
  varying vec3 vColor;
  varying float vAlpha;
  void main() {
    float s = score / 100.0;
    // Appears in a wave from the west coast on the way in
    float grown = smoothstep(0.0, 1.0, clamp(uGrow * 2.0 - (position.x + 2400.0) / 4800.0, 0.0, 1.0));
    // Fewer dots from far away, more as the spaces between them open up
    float px = uCell / uKm;
    float far = clamp(log2(7.0 / px), 0.0, 2.0);
    float shown = level > 3.5 ? 1.0 : level > 1.5 ? clamp(2.0 - far, 0.0, 1.0) : clamp(1.0 - far, 0.0, 1.0);
    gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0);
    gl_PointSize = min(px * exp2(far) * 0.42, 5.0) * uDpr * (0.8 + 0.3 * s);
    vColor = mix(vec3(0.86, 0.89, 0.875), vec3(0.62, 0.72, 0.67), smoothstep(0.1, 0.95, s));
    vAlpha = shown * grown * uQuiet;
    if (shown < 0.01) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  }
`;

// The sites. `was` and `now` are api.Check's digits, and every site hops from one to the other in its own moment
const SITES_VERTEX = /* glsl */ `
  attribute float was, now, luck, tip;
  uniform float uKm, uLift, uGrow, uDpr, uMix, uStem;
  varying vec4 vLook;
  float tall(float l) { return l > 3.5 ? 1.0 : l > 2.5 ? 0.4 : 0.0; }
  float wide(float l) { return l > 3.5 ? 5.4 : l > 2.5 ? 4.6 : l > 0.5 ? 3.0 : 0.0; }
  vec4 look(float l) {
    return l > 3.5 ? vec4(0.03, 0.62, 0.37, 1.0) : l > 2.5 ? vec4(0.42, 0.83, 0.64, 1.0) : l > 1.5 ? vec4(0.50, 0.58, 0.54, 0.75) : vec4(0.62, 0.70, 0.66, l > 0.5 ? 0.45 : 0.0);
  }
  void main() {
    float grown = smoothstep(0.0, 1.0, clamp(uGrow * 2.0 - (position.x + 2400.0) / 4800.0, 0.0, 1.0));
    float t = clamp(uMix * 1.7 - luck * 0.7, 0.0, 1.0), k = t * t * (3.0 - 2.0 * t);
    float pop = abs(was - now) > 0.5 ? sin(3.14159 * t) : 0.0;
    vec3 p = position;
    p.y = uLift * grown * mix(tall(was), tall(now), k) * (0.75 + 0.5 * luck) * tip;
    gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
    gl_PointSize = mix(wide(was), wide(now), k) * (1.0 + 0.7 * pop) * clamp(pow(2.0 / uKm, 0.3), 0.9, 1.9) * uDpr;
    vLook = mix(look(was), look(now), k) * vec4(1.0, 1.0, 1.0, grown * mix(1.0, 0.32 * tip, uStem));
  }
`;

type Label = { el: HTMLElement; state: string; x: number; z: number; w: number; pop: number; at: THREE.Vector3 };
// How far a number is from a line of text, in pixels
const gap = (s: { x: number; y: number }, from: number, to: number, y: number) =>
  Math.hypot(s.x - clamp(s.x, from, to), Math.max(0, Math.abs(s.y - y) - 8)) - MARK;

export class MapView {
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(FOV, 1, 10, 30000);
  controls: MapControls;
  flight: Flight;
  dirty = true;
  private layers: Layer[] = [];
  private uniforms = {
    uKm: { value: 5 },
    uLift: { value: 0 },
    uGrow: { value: 0 },
    uDpr: { value: 1 },
    uCell: { value: 8 },
    uMix: { value: 1 },
    uQuiet: { value: 1 }, // the field of dots steps back while columns stand on it
  };
  private sites: {
    ids: number[];
    at: Float32Array;
    was: Float32Array;
    now: Float32Array;
    luck: Float32Array;
    geos: THREE.BufferGeometry[];
  } | null = null;
  private markers: Pins;
  private names: Pins;
  private streets: StreetNames;
  private labels: Label[] = [];
  private info: Info | null = null;
  private stateLines = new Map<string, THREE.LineSegments>();
  private size = { w: 1, h: 1, left: 0 };
  private moved = false; // someone has already gone somewhere
  private aim: ((seconds: number) => void) | null = null; // what the view was last fitted to, to fit again after a resize
  private close: Near = "far";
  private tip: Pins;
  private stayed = 0; // seconds since the view last moved, so outlines are asked for once it settles
  floor: FloorLayer;
  private openSites: THREE.Object3D[] = [];
  private down: { x: number; y: number } | null = null; // where a click began
  private fingers = new Set<number>(); // two of them pinch, and a pinch is never a click
  private pointer: { x: number; y: number } | null = null; // where it rests over the map
  private land = { w: -2500, e: 2500, n: -1700, s: 1400 }; // the country's edges
  private rings = new Map<number, HTMLButtonElement>();

  constructor(
    private canvas: HTMLCanvasElement,
    overlay: HTMLElement,
    private events: MapEvents,
  ) {
    this.controls = new MapControls(this.camera, canvas);
    Object.assign(this.controls, {
      enableDamping: true,
      dampingFactor: 0.12,
      zoomToCursor: true,
      minDistance: 1.1,
      maxDistance: 13000,
      maxPolarAngle: 1.12,
      zoomSpeed: 1.4,
      screenSpacePanning: false,
    });
    this.controls.addEventListener("change", () => ((this.dirty = true), this.stayIn()));
    this.controls.addEventListener("start", () => {
      this.moved = true;
      this.aim = null;
      this.flight.stop();
    });
    this.flight = new Flight(this);
    const layer = (name: string) =>
      overlay.appendChild(Object.assign(document.createElement("div"), { className: name }));
    this.names = new Pins(layer("map-names"));
    this.markers = new Pins(layer("map-markers"));
    this.tip = new Pins(layer("map-tip"));
    this.floor = new FloorLayer(this.scene);
    this.streets = new StreetNames(layer("street-names"));
    this.floor.onStreets = (roads) => ((this.dirty = true), this.streets.set(roads));
    pose(this, HOME);
    canvas.addEventListener("pointerleave", () => this.hush());
    canvas.addEventListener("pointerdown", this.press);
    canvas.addEventListener("pointerup", this.release);
    canvas.addEventListener("pointercancel", (e) => (this.fingers.delete(e.pointerId), (this.down = null)));
    canvas.addEventListener("pointermove", (e) => {
      this.pointer = e.buttons ? null : { x: e.clientX, y: e.clientY };
      this.point();
    });
    canvas.addEventListener("keydown", this.key);
    // A ring shouldn't swallow the wheel
    overlay.addEventListener(
      "wheel",
      (e) => {
        if (!this.active) return;
        e.preventDefault();
        canvas.dispatchEvent(new WheelEvent("wheel", e));
      },
      { passive: false },
    );
    this.shown = true;
  }

  async load() {
    const bin = async (name: string) => (await fetch(`map/${name}`)).arrayBuffer();
    const [info, dots, lines, points] = await Promise.all([
      fetch("map/map.json").then((r) => r.json() as Promise<Info>),
      bin("dots.bin"),
      bin("lines.bin"),
      bin("points.bin"),
    ]);
    this.info = info;
    const all = info.states.flatMap((s) => s.rings).flat(),
      xs = all.filter((_, i) => i % 2 === 0),
      zs = all.filter((_, i) => i % 2).map((y) => -y),
      least = (a: number[]) => a.reduce((x, y) => Math.min(x, y)),
      most = (a: number[]) => a.reduce((x, y) => Math.max(x, y));
    this.land = { w: least(xs), e: most(xs), n: least(zs), s: most(zs) };
    this.addLand(info);
    this.addDots(info, dots);
    this.addLines(info, lines);
    this.addPoints(info, points);
    this.addNames(info);
    this.uniforms.uGrow.value = calm() ? 1 : 0;
    if (!this.moved) {
      pose(this, { ...HOME, far: this.fit(4900, 3000) });
      this.aim = (s) => this.home(s);
    }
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
        new THREE.LineBasicMaterial({ color: EDGE, transparent: true, opacity: 0.8, depthWrite: false }),
      );
      line.renderOrder = 1;
      this.stateLines.set(s.id, line);
      this.scene.add(line);
    }
  }

  private addDots(info: Info, buf: ArrayBuffer) {
    const n = info.dots,
      xy = new Int16Array(buf, 0, n * 2),
      score = new Uint8Array(buf, n * 4, n),
      level = new Uint8Array(buf, n * 5, n);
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
    const dots = new THREE.Points(
      geo,
      new THREE.ShaderMaterial({
        uniforms: this.uniforms,
        vertexShader: DOTS_VERTEX,
        fragmentShader: round,
        transparent: true,
        depthWrite: false,
      }),
    );
    dots.renderOrder = 5;
    dots.frustumCulled = false;

    this.scene.add(dots);
  }

  // `at` is longitude, latitude, longitude, latitude...
  addSites(ids: number[], at: number[]) {
    const n = ids.length,
      xyz = new Float32Array(n * 3),
      was = new Float32Array(n),
      now = new Float32Array(n),
      luck = Float32Array.from({ length: n }, () => Math.random());
    for (let i = 0; i < n; i++) {
      const { x, y } = project(at[2 * i], at[2 * i + 1]);
      xyz.set([x, 0, -y], 3 * i);
    }
    const material = (stem: number, fragmentShader: string) =>
      new THREE.ShaderMaterial({
        uniforms: { ...this.uniforms, uStem: { value: stem } },
        vertexShader: SITES_VERTEX,
        fragmentShader,
        transparent: true,
        depthWrite: false,
      });
    const twice = (a: Float32Array, size = 1) =>
      Float32Array.from({ length: a.length * 2 }, (_, k) => a[Math.floor(k / size / 2) * size + (k % size)]);
    const geo = (stem: boolean) => {
      const g = new THREE.BufferGeometry(),
        set = (name: string, a: Float32Array, size = 1) =>
          g.setAttribute(name, new THREE.BufferAttribute(stem ? twice(a, size) : a, size));
      set("position", xyz, 3);
      set("was", was);
      set("now", now);
      set("luck", luck);
      g.setAttribute(
        "tip",
        new THREE.BufferAttribute(
          Float32Array.from({ length: stem ? 2 * n : n }, (_, k) => (stem ? k % 2 : 1)),
          1,
        ),
      );
      return g;
    };
    const geos = [geo(false), geo(true)];
    const dots = new THREE.Points(
      geos[0],
      material(
        0,
        /* glsl */ `varying vec4 vLook; void main() { float d = length(gl_PointCoord - 0.5); gl_FragColor = vec4(vLook.rgb, vLook.a * (1.0 - smoothstep(0.38, 0.5, d))); if (gl_FragColor.a < 0.02) discard; }`,
      ),
    );
    const stems = new THREE.LineSegments(
      geos[1],
      material(1, /* glsl */ `varying vec4 vLook; void main() { gl_FragColor = vLook; }`),
    );
    dots.renderOrder = 9;
    stems.renderOrder = 8;
    dots.frustumCulled = stems.frustumCulled = false;
    dots.visible = stems.visible = !this.floor.shown;
    this.openSites = [stems, dots];
    this.scene.add(stems, dots);
    this.sites = { ids, at: xyz, was, now, luck, geos };
  }

  // Buildings that already stand, or open land
  show(what: "floor" | "land") {
    this.floor.shown = what === "floor";
    for (const o of this.openSites) o.visible = what === "land";
    this.hush();
    this.dirty = true;
  }

  // What the grid says about each site for the plant on the panel. They hop to it from wherever they are now
  setLevels(levels: string) {
    const s = this.sites;
    if (!s || levels.length !== s.now.length) return;
    s.was.set(s.now);
    for (let i = 0; i < levels.length; i++) s.now[i] = levels.charCodeAt(i) - 48;
    for (const [k, g] of s.geos.entries())
      for (const name of ["was", "now"] as const) {
        const a = g.getAttribute(name) as THREE.BufferAttribute;
        if (k) for (let i = 0; i < levels.length; i++) (a.array as Float32Array).fill(s[name][i], 2 * i, 2 * i + 2);
        a.needsUpdate = true;
      }
    this.uniforms.uMix.value = calm() ? 1 : 0;
    this.dirty = true;
  }

  private addLines(info: Info, buf: ArrayBuffer) {
    const total = info.lines.reduce((n, l) => n + l.points, 0),
      rows = info.lines.reduce((n, l) => n + l.lines, 0);
    const xy = new Int16Array(buf, 0, total * 2),
      sizes = new Uint16Array(buf, total * 4, rows);
    // Weak wires only matter close in. The backbone is always there. `across` is how many km the view spans
    const look: Record<number, { color: string; width: number; alpha: (across: number) => number }> = {
      0: { color: "#7fa694", width: 1, alpha: (a) => 0.8 * fade(a, 420, 180) },
      100: { color: "#4f9a79", width: 1, alpha: (a) => 0.75 * fade(a, 1500, 600) },
      220: { color: "#1c8a5a", width: 1.3, alpha: (a) => 0.85 * fade(a, 3200, 1400) },
      345: { color: "#0f7a4c", width: 1.5, alpha: (a) => 0.3 + 0.6 * fade(a, 4500, 1500) },
      500: { color: "#075c39", width: 2, alpha: (a) => 0.42 + 0.5 * fade(a, 4500, 1500) },
    };
    let p = 0,
      r = 0;
    for (const l of info.lines) {
      const seg = new Float32Array((l.points - l.lines) * 6);
      let k = 0;
      for (let i = 0; i < l.lines; i++) {
        const n = sizes[r++];
        for (let j = 0; j < n; j++, p++)
          if (j) {
            seg.set(
              [
                xy[2 * p - 2] / info.units,
                0,
                -xy[2 * p - 1] / info.units,
                xy[2 * p] / info.units,
                0,
                -xy[2 * p + 1] / info.units,
              ],
              k,
            );
            k += 6;
          }
      }
      const style = look[l.kv];
      if (l.kv >= 220) {
        const geo = new LineSegmentsGeometry().setPositions(seg);
        const material = new LineMaterial({
          color: style.color,
          linewidth: style.width,
          transparent: true,
          depthWrite: false,
        });
        this.addLayer(new LineSegments2(geo, material), material, style.alpha, 3, style.color);
      } else {
        const material = new THREE.LineBasicMaterial({ color: style.color, transparent: true, depthWrite: false });
        this.addLayer(
          new THREE.LineSegments(
            new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(seg, 3)),
            material,
          ),
          material,
          style.alpha,
          2,
        );
      }
    }
  }

  private addLayer(
    object: THREE.Object3D,
    material: Layer["material"],
    alpha: Layer["alpha"],
    order: number,
    color?: string,
  ) {
    object.renderOrder = order;
    object.frustumCulled = false;
    this.scene.add(object);
    this.layers.push({ object, material, alpha, color });
  }

  private addPoints(info: Info, buf: ArrayBuffer) {
    const set = (
      offset: number,
      n: number,
      color: string,
      ring: number,
      size: (v: number) => number,
      alpha: Layer["alpha"],
      order: number,
    ) => {
      const xy = new Int16Array(buf, offset, n * 2),
        v = new Uint16Array(buf, offset + n * 4, n);
      const at = new Float32Array(n * 3),
        px = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        at[3 * i] = xy[2 * i] / info.units;
        at[3 * i + 2] = -xy[2 * i + 1] / info.units;
        px[i] = size(v[i]);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(at, 3));
      geo.setAttribute("px", new THREE.BufferAttribute(px, 1));
      const material = new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        depthTest: false,
        uniforms: {
          ...this.uniforms,
          uColor: { value: new THREE.Color(color) },
          uAlpha: { value: 0 },
          uRing: { value: ring },
        },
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
      Object.defineProperty(material, "opacity", {
        set: (a: number) => (material.uniforms.uAlpha.value = a),
        get: () => material.uniforms.uAlpha.value,
      });
      this.addLayer(new THREE.Points(geo, material), material, alpha, order);
    };
    // Substations are rings that grow with voltage. Power plants are amber, and grow with what they make
    set(
      0,
      info.subs,
      "#0b6b45",
      0.55,
      (kv) => (kv >= 345 ? 8.5 : kv >= 220 ? 7 : kv >= 100 ? 5.5 : 4),
      (a) => fade(a, 420, 200),
      7,
    );
    set(
      info.subs * 6,
      info.plants,
      SUN,
      0,
      (mw) => Math.min(3 + Math.sqrt(mw) / 5, 13),
      (a) => (this.floor.shown ? 0.85 * fade(a, 260, 130) : 0.85 * fade(a, 1500, 700)),
      6,
    );
  }

  private addNames(info: Info) {
    for (const [name, state, x, y, pop] of info.towns) {
      const el = Object.assign(document.createElement("span"), { className: "town", textContent: name });
      this.labels.push({ el, state, x, z: -y, w: name.length * 6 + 14, pop, at: new THREE.Vector3(x, 0, -y) });
    }
  }

  // How many people a town needs for its name to be on the map, which is fewer the closer the view is
  private least() {
    return 700_000 * clamp(this.across() / 4500, 0.02, 1.4);
  }

  // Biggest towns first, skipping any that would sit on top of one already placed
  private layNames() {
    if (!this.info) return;
    const across = this.across(),
      least = this.least(),
      taken: [number, number, number][] = [];
    const v = new THREE.Vector3(),
      show = new Set<HTMLElement>();
    const spot = (at: THREE.Vector3) => {
      v.copy(at).project(this.camera);
      return [((v.x + 1) / 2) * this.size.w, ((1 - v.y) / 2) * this.size.h];
    };
    for (const at of this.markers.spots()) taken.push([...(spot(at) as [number, number]), 34]);
    const put = (l: (typeof this.labels)[number]) => {
      show.add(l.el);
      if (!l.el.isConnected) this.names.add(l.el, l.at);
    };
    for (const l of this.labels) {
      if (l.pop < least || show.size >= (this.floor.shown && across > 40 ? 18 : 40)) break;
      const [x, y] = spot(l.at);
      if (v.z > 1 || x < this.size.left + 8 || x + l.w > this.size.w || y < 0 || y > this.size.h) continue;
      if (taken.some(([a, b, w]) => Math.abs(a - x) < (w + l.w) / 2 + 6 && Math.abs(b - y) < 20)) continue;
      taken.push([x, y, l.w]);
      put(l);
    }
    // Out in the country the next town is named however small it is, so nobody gets lost
    if (!show.size && this.labels.length) {
      const seen = this.labels.filter((l) => {
        const [x, y] = spot(l.at);
        return x > this.size.left + 8 && x + l.w < this.size.w && y > 0 && y < this.size.h;
      });
      if (seen.length) put(seen[0]);
    }
    for (const l of this.labels) if (l.el.isConnected && !show.has(l.el)) this.names.remove(l.el);
  }

  // ---------- what the app asks of it ----------

  setRings(list: Ring[]) {
    this.markers.clear();
    this.rings.clear();
    this.floor.quiet = list.length > 0;
    this.markers.host.classList.toggle("many", list.length > 6);
    // Drawn last to first, so the best site sits on top, and above it the ones that fall short
    const order = [...list].reverse();
    [...order.filter((s) => s.level !== "short"), ...order.filter((s) => s.level === "short")].forEach((s) => {
      const { x, y } = project(s.lon, s.lat);
      const el = document.createElement("button");
      el.className = `marker ${s.level}`;
      el.tabIndex = -1; // the list beside it has the same sites, in a better order for the keyboard
      el.setAttribute("aria-label", s.score ? `Open ${s.name}, score ${s.score}` : `Open ${s.name}`);
      el.append(document.createElement("i"), Object.assign(document.createElement("b"), { textContent: s.name }));
      el.addEventListener("click", () => this.events.onSite(s.id));
      this.rings.set(s.id, el);
      this.markers.add(el, new THREE.Vector3(x, 0, -y));
    });
    this.dirty = true;
  }

  light(id: number | null) {
    for (const [k, el] of this.rings) el.classList.toggle("lit", k === id);
  }

  showStates(ids: string[]) {
    for (const [k, line] of this.stateLines) {
      const on = ids.includes(k);
      (line.material as THREE.LineBasicMaterial).color.set(on ? PINE : EDGE);
      line.renderOrder = on ? 2 : 1; // or the state next door draws over the shared border
    }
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
    this.stray.inside = { el, left: this.size.left };
    this.dirty = true;
  }
  private stray: Pins | null = null;

  home(seconds = 1.6) {
    this.aim = (s) => this.home(s);
    this.flight.go({ ...HOME, far: this.fit(4900, 3000) }, seconds);
  }

  // Frames everything in the list, or a circle around one spot
  frame(points: Point[], least = 260, seconds = 1.6) {
    if (!points.length) return this.home(seconds);
    this.moved = true;
    this.aim = (s) => this.frame(points, least, s);
    this.flight.go(this.over(points, least), seconds);
  }

  // Where the camera stands to see all of them
  private over(points: Point[], least: number): Pose {
    const xy = points.map((p) => project(p.lon, p.lat)),
      xs = xy.map((p) => p.x),
      ys = xy.map((p) => p.y);
    const w = Math.max(...xs) - Math.min(...xs),
      h = Math.max(...ys) - Math.min(...ys);
    return {
      x: (Math.max(...xs) + Math.min(...xs)) / 2,
      // A little south of the middle, so nothing in the list ends up under the key in the corner
      z: -(Math.max(...ys) + Math.min(...ys)) / 2 + Math.max(h, least * 0.6) * 0.14,
      far: this.fit(Math.max(w * 1.45, least), Math.max(h * 1.7, least)),
      tilt: 38,
      turn: 0,
    };
  }

  dive(lon: number, lat: number, building: boolean, done: () => void) {
    this.moved = true;
    this.aim = null;
    this.hush();
    const { x, y } = project(lon, lat);
    if (building) this.floor.visit([lon - 0.05, lat - 0.035, lon + 0.05, lat + 0.035]);
    this.landing = true;
    this.flight.go({ x, z: -y, far: building ? 2.2 : 45, tilt: 52, turn: 18 }, building ? 2.2 : 1.7, done);
  }

  // Down to where single buildings show, over a town or a square of the map
  approach(at: { lon: number; lat: number } | { x: number; z: number }, wide = 26) {
    this.moved = true;
    this.hush();
    const { x, z } = "x" in at ? at : { x: project(at.lon, at.lat).x, z: -project(at.lon, at.lat).y };
    this.aim = null;
    this.flight.go({ x, z, far: Math.max(this.fit(wide, wide * 0.7, 2)), tilt: 36, turn: 0 }, 1.6);
    this.landing = false;
  }
  private landing = false; // on its way into a site, when clicks no longer count

  private fit(w: number, h: number, least = 60) {
    const free = (this.size.w - this.size.left) / this.size.h,
      half = Math.tan((FOV * Math.PI) / 360);
    return clamp(Math.max(w / free, h * 0.92) / 2 / half, least, 12500);
  }

  // How many km the view spans, side to side
  private across() {
    return this.uniforms.uKm.value * (this.size.w - this.size.left);
  }

  // ---------- clicks ----------

  private press = (e: PointerEvent) => {
    this.fingers.add(e.pointerId);
    this.down = this.fingers.size === 1 ? { x: e.clientX, y: e.clientY } : null;
  };

  private aimAt(p: { x: number; y: number }) {
    const r = this.canvas.getBoundingClientRect(),
      ray = new THREE.Raycaster();
    ray.setFromCamera(
      new THREE.Vector2(((p.x - r.left) / r.width) * 2 - 1, 1 - ((p.y - r.top) / r.height) * 2),
      this.camera,
    );
    return {
      ray: ray.ray,
      ground: ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3()),
    };
  }

  // The site under the pointer, once they are far enough apart to point at one. The good ones float over their spot
  // on a stem, so each is compared where the ray passes at its own height
  private siteAt({ origin: o, direction: d }: THREE.Ray) {
    const s = this.sites;
    if (!s || this.across() > 1200) return null;
    let best = -1,
      close = 8 * this.uniforms.uKm.value;
    for (let i = 0; i < s.ids.length; i++) {
      if (s.now[i] < 1) continue;
      const tall = s.now[i] > 3.5 ? 1 : s.now[i] > 2.5 ? 0.4 : 0, // the same as in SITES_VERTEX
        t = (this.uniforms.uLift.value * tall * (0.75 + 0.5 * s.luck[i]) - o.y) / d.y,
        far = Math.hypot(s.at[3 * i] - o.x - d.x * t, s.at[3 * i + 2] - o.z - d.z * t);
      if (far < close) [best, close] = [i, far];
    }
    return best < 0 ? null : s.ids[best];
  }

  // Shows what is under the pointer
  private point() {
    if (!this.active || !this.pointer || this.landing) return;
    const { ray, ground } = this.aimAt(this.pointer);
    if (this.floor.shown) {
      const hit = this.floor.pick(ray, ground, this.across());
      this.canvas.style.cursor = hit ? "pointer" : "";
      return this.say(hit);
    }
    this.canvas.style.cursor = this.siteAt(ray) ? "pointer" : "";
  }

  // Nothing is under it any more
  private hush() {
    this.pointer = null;
    this.canvas.style.cursor = "";
    this.say(null);
  }

  // A small label over whatever is under the pointer
  private said = "";
  private say(hit: Hit | null) {
    const text = hit ? `${hit.title}|${hit.detail}|${hit.x}` : "";
    if (text === this.said) return;
    this.said = text;
    this.tip.clear();
    if (hit) {
      const el = Object.assign(document.createElement("div"), { className: "tip" });
      const box = el.appendChild(document.createElement("div"));
      box.append(
        Object.assign(document.createElement("strong"), { textContent: hit.title }),
        Object.assign(document.createElement("span"), { textContent: hit.detail }),
      );
      this.tip.add(el, hit.at);
      this.tip.inside = { el, left: this.size.left };
    }
    this.dirty = true;
  }

  private release = (e: PointerEvent) => {
    this.fingers.delete(e.pointerId);
    const from = this.down;
    this.down = null;
    if (!from || e.button !== 0 || Math.hypot(e.clientX - from.x, e.clientY - from.y) > 5) return;
    this.choose({ x: e.clientX, y: e.clientY });
  };

  // Opens what is at a spot on the screen, or goes closer to it
  private choose(at: { x: number; y: number }) {
    if (!this.active || this.landing) return;
    const { ray, ground: p } = this.aimAt(at);
    if (!p) return;
    if (this.floor.shown) {
      const hit = this.floor.pick(ray, p, this.across());
      if (hit?.go) return this.events.onBuilding(hit.go);
      if (this.across() < ROOFS) return;
      // Too far up to tell buildings apart, so a click goes closer
      const to = hit ?? this.floor.closest(p, this.across()); // empty ground leads to the nearest buildings
      return this.approach(to ?? p, this.across() > 860 ? 90 : 9);
    }
    const site = this.siteAt(ray),
      { lon, lat } = unproject(p.x, -p.z);
    if (site) this.events.onSite(site);
    else this.events.onSpot(lon, lat);
  }

  // The same from the keyboard. Enter opens what is in the middle, and the label says what that is
  private key = (e: KeyboardEvent) => {
    if (!this.active || this.landing || e.ctrlKey || e.metaKey || e.altKey) return;
    const r = this.canvas.getBoundingClientRect(),
      middle = { x: r.left + (this.size.left + this.size.w) / 2, y: r.top + this.size.h / 2 };
    if (e.key === "Enter") return this.choose(middle);
    const at = poseOf(this),
      turn = (at.turn * Math.PI) / 180,
      go = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key],
      zoom = { "+": 0.6, "=": 0.6, "-": 1 / 0.6, _: 1 / 0.6 }[e.key];
    if (!go && !zoom) return;
    e.preventDefault();
    this.moved = true;
    this.aim = null;
    const step = this.across() * 0.2,
      [right, down] = go ?? [0, 0];
    this.flight.go(
      {
        x: clamp(at.x + (right * Math.cos(turn) + down * Math.sin(turn)) * step, this.land.w, this.land.e),
        z: clamp(at.z + (down * Math.cos(turn) - right * Math.sin(turn)) * step, this.land.n, this.land.s),
        far: clamp(at.far * (zoom ?? 1), this.controls.minDistance, this.fit(4900, 3000)),
      },
      0.25,
      () => ((this.pointer = middle), this.point()),
    );
  };

  // The view can't be dragged off the country
  private stayIn() {
    const { target } = this.controls,
      x = clamp(target.x, this.land.w, this.land.e) - target.x,
      z = clamp(target.z, this.land.n, this.land.s) - target.z;
    if (!x && !z) return;
    target.x += x;
    target.z += z;
    this.camera.position.x += x;
    this.camera.position.z += z;
  }

  // The corners of the view, in degrees
  private box(): [number, number, number, number] {
    const half = this.across() * 0.75,
      { x, z } = this.controls.target,
      a = unproject(x - half, -z - half),
      b = unproject(x + half, -z + half);
    return [Math.min(a.lon, b.lon), Math.min(a.lat, b.lat), Math.max(a.lon, b.lon), Math.max(a.lat, b.lat)];
  }

  // ---------- every frame ----------

  active = true;

  set shown(on: boolean) {
    this.active = on;
    this.controls.enabled = on;
    this.landing = false;
    this.names.host.hidden = this.markers.host.hidden = this.tip.host.hidden = !on;
    this.hush();
    this.canvas.tabIndex = on ? 0 : -1;
    this.canvas.setAttribute("role", on ? "application" : "img");
    this.canvas.setAttribute("aria-label", on ? MAP : BLUEPRINT);
    this.dirty = true;
  }

  resize(w: number, h: number, left: number, dpr: number) {
    const same = this.size.w === w && this.size.h === h && this.size.left === left;
    this.size = { w, h, left };
    this.camera.aspect = w / h;
    // The panel covers the left side, so the middle of the view moves right by half of it
    this.camera.setViewOffset(w, h, -left / 2, 0, w, h);
    this.uniforms.uDpr.value = dpr;
    for (const l of this.layers) if (l.material instanceof LineMaterial) l.material.resolution.set(w, h);
    if (!same) this.aim?.(0.5);
    this.dirty = true;
  }

  // ---------- one picture of it ----------

  // Sets up one still of these spots at its own size, and gives back a way to undo it
  still(points: Point[], w: number, h: number, dpr: number) {
    const { size, aim } = this,
      seen = poseOf(this),
      was = this.uniforms.uDpr.value,
      going = this.flight.going;
    this.flight.stop();
    this.aim = null;
    this.resize(w, h, 0, dpr);
    pose(this, this.fill(points, w, h));
    this.dirty = true;
    this.step(60, true); // whatever fades in is there
    // Without the substations and the power plants, which look like more of the marks to someone new to the map
    for (const l of this.layers) if (l.object instanceof THREE.Points) l.object.visible = false;
    return () => {
      this.resize(size.w, size.h, size.left, was);
      pose(this, seen);
      this.step(60, true);
      this.aim = aim;
      if (going) aim?.(0.5);
    };
  }

  // The closest the camera can stand with all of them on the picture, and some land around them
  private fill(points: Point[], w: number, h: number) {
    const xy = points.map((p) => project(p.lon, p.lat)),
      lens = Math.tan((FOV * Math.PI) / 360),
      middle = [0, 1].map((i) => {
        const all = xy.map((p) => (i ? -p.y : p.x));
        return (Math.max(...all) + Math.min(...all)) / 2;
      });
    const seen = xy.map((p) => [p.x, 0, -p.y]);
    for (const k of [-0.5, 0.5]) seen.push([middle[0] + k * TOWN, 0, middle[1] + (k * TOWN) / 2]);
    // Coast to coast looks better with all of the country on it
    const { land } = this;
    if (Math.max(...xy.map((p) => p.x)) - Math.min(...xy.map((p) => p.x)) > COAST)
      return frame(
        [land.w, land.e].flatMap((x) => [land.n, land.s].map((z) => [x, 0, z])),
        30,
        0,
        lens * (w / h) * 0.96,
        lens * 0.96,
      );
    return frame(seen, 30, 0, (lens * (w - 220)) / h, (lens * (h - 150)) / h);
  }

  // The names of the towns on it, and a number at every spot. Numbers that would cover each other move apart, with a
  // line back to where they belong. `joined` draws the way from each one to the next
  sign(pen: CanvasRenderingContext2D, marks: Mark[], joined: boolean) {
    const v = new THREE.Vector3(),
      { w, h } = this.size,
      rim = MARK + 4;
    const at = (x: number, z: number) => {
      v.set(x, 0, z).project(this.camera);
      return { x: ((v.x + 1) / 2) * w, y: ((1 - v.y) / 2) * h };
    };
    const spots = marks.map((m, i) => {
      const { x, y } = project(m.lon, m.lat),
        on = at(x, -y);
      // A little off its place, each to another side, or many on one spot would end up in a straight line
      return { ...m, on, x: on.x + Math.cos(i * 2.4) * Math.sqrt(i), y: on.y + Math.sin(i * 2.4) * Math.sqrt(i) };
    });
    for (let i = 0, moved = true; moved && i < 300; i++) {
      moved = false;
      spots.forEach((a, k) => {
        for (const b of spots.slice(k + 1)) {
          const far = Math.hypot(b.x - a.x, b.y - a.y),
            push = (2 * MARK + 2 - far) / 2;
          if (push < 0.1) continue;
          const turn = far > 0.01 ? Math.atan2(b.y - a.y, b.x - a.x) : k + 1;
          a.x -= Math.cos(turn) * push;
          a.y -= Math.sin(turn) * push;
          b.x += Math.cos(turn) * push;
          b.y += Math.sin(turn) * push;
          moved = true;
        }
      });
      for (const s of spots) ((s.x = clamp(s.x, rim, w - rim)), (s.y = clamp(s.y, rim, h - rim)));
    }
    if (joined) {
      pen.strokeStyle = PINE;
      pen.lineWidth = 1.6;
      pen.setLineDash([5, 4]);
      pen.beginPath();
      for (const { x, y } of spots) pen.lineTo(x, y);
      pen.stroke();
      pen.setLineDash([]);
    }
    this.nameTowns(pen, at, spots);
    pen.textAlign = "center";
    pen.font = "600 13px 'Geist Variable', sans-serif";
    pen.strokeStyle = pen.fillStyle = PINE;
    pen.lineWidth = 1.2;
    for (const { on, x, y } of spots) {
      if (Math.hypot(on.x - x, on.y - y) < MARK) continue;
      pen.beginPath();
      pen.moveTo(on.x, on.y);
      pen.lineTo(x, y);
      pen.stroke();
      pen.fillRect(on.x - 2, on.y - 2, 4, 4);
    }
    for (const { no, level, x, y } of spots) {
      const { fill, line, ink } = LOOK[level === "yes" || level === "half" ? level : "short"];
      pen.beginPath();
      pen.arc(x, y, MARK, 0, 7);
      pen.fillStyle = fill;
      pen.strokeStyle = line;
      pen.lineWidth = 2.5;
      pen.fill();
      pen.stroke();
      pen.fillStyle = ink;
      pen.fillText(String(no), x, y + 0.5);
    }
    pen.textAlign = "start";
  }

  // The towns the marks are in come first, beside their dot or at the edge of their numbers, and then the big ones around
  // them. A name never stands beside a number from another town, which would read as the town of that one
  private nameTowns(
    pen: CanvasRenderingContext2D,
    at: (x: number, z: number) => { x: number; y: number },
    spots: (Mark & { on: { x: number; y: number }; x: number; y: number })[],
  ) {
    const { w, h } = this.size,
      text = (l: Label) => l.el.textContent!;
    type Town = { name: string; state: string; x: number; y: number; dot: boolean; own: { x: number; y: number }[] };
    const towns = new Map<string, Town>();
    for (const s of spots) {
      const [name, state] = s.place.split(", "),
        here = project(s.lon, s.lat);
      if (!state) continue;
      const known = this.labels.find((l) => text(l) === name && Math.hypot(l.x - here.x, l.z + here.y) < 40);
      const town = towns.get(s.place) ?? {
        ...{ name, state, own: [], dot: !!known },
        ...(known ? at(known.x, known.z) : s.on),
      };
      town.own.push(s);
      towns.set(s.place, town);
    }
    // A big one whose dot is under somebody's number would only get in the way
    const least = this.least();
    const big = this.labels
      .filter((l) => l.pop >= least && !towns.has(`${text(l)}, ${l.state}`))
      .map((l): Town => ({ name: text(l), state: l.state, ...at(l.at.x, l.at.z), dot: true, own: [] }))
      .filter(({ x, y }) => x > 0 && x < w && y > 0 && y < h && !spots.some((s) => gap(s, x, x, y) < 8));
    const theirs = [...towns.values()],
      all = [...theirs, ...big];
    const boxes = spots.map((s) => [s.x - MARK - 3, s.y - MARK - 3, s.x + MARK + 3, s.y + MARK + 3]);
    for (const { x, y, dot } of theirs) if (dot) boxes.push([x - 3, y - 3, x + 3, y + 3]);
    pen.lineJoin = "round";
    pen.textBaseline = "middle";
    pen.font = "500 13px 'Geist Variable', sans-serif";
    let named = 0;
    for (const { name, state, x, y, dot, own } of all) {
      if (!own.length && named >= 24) break;
      const words = all.some((t) => t.name === name && t.state !== state) ? `${name}, ${state}` : name,
        long = pen.measureText(words).width;
      // To the right of a dot or a number, or the left, above or below
      const around = (x: number, y: number, off: number) => [
        { a: x + off, b: y },
        { a: x - off - long, b: y },
        { a: x - long / 2, b: y - off - 7 },
        { a: x - long / 2, b: y + off + 7 },
      ];
      const away = ({ a, b }: { a: number; b: number }) => gap({ x, y }, a, a + long, b);
      const edge = own.flatMap((s) => around(s.x, s.y, MARK + 5)).sort((p, q) => away(p) - away(q));
      const spot = [...around(x, y, 7), ...edge].find(({ a, b }) => {
        const near = Math.min(...own.map((s) => gap(s, a, a + long, b)), away({ a, b }) + MARK);
        return (
          a > 6 &&
          a + long < w - 6 &&
          b > 12 &&
          b < h - 12 &&
          !boxes.some(([l, t, r, u]) => a < r && a + long > l && b - 8 < u && b + 8 > t) &&
          !spots.some((s) => s.place !== `${name}, ${state}` && gap(s, a, a + long, b) < near + 5)
        );
      });
      if (!spot) continue;
      const { a, b } = spot;
      named++;
      boxes.push([a - 10, b - 9, a + long + 10, b + 9], [x - 3, y - 3, x + 3, y + 3]);
      pen.fillStyle = "#3d554a";
      if (dot) pen.fillRect(x - 1.5, y - 1.5, 3, 3);
      pen.strokeStyle = "rgb(255 255 255 / 0.92)";
      pen.lineWidth = 3.5;
      pen.strokeText(words, a, b);
      pen.fillStyle = "#20382e";
      pen.fillText(words, a, b);
    }
  }

  // Returns true when there is something new to draw. A `still` is over before anyone needs to hear how close it was
  step(dt: number, still = false) {
    if (!this.active) return false;
    const flying = this.flight.step(dt);
    if (!flying) this.controls.update();
    const growing = this.info !== null && this.uniforms.uGrow.value < 1;
    if (growing) this.uniforms.uGrow.value = Math.min(1, this.uniforms.uGrow.value + dt / 2.2);
    const hopping = this.uniforms.uMix.value < 1;
    if (hopping) this.uniforms.uMix.value = Math.min(1, this.uniforms.uMix.value + dt / 0.55);
    // How far a pixel reaches comes first, since the size of everything else goes by it
    const far = this.camera.position.distanceTo(this.controls.target);
    this.uniforms.uKm.value = (2 * far * Math.tan((FOV * Math.PI) / 360)) / this.size.h;
    const view = this.floor.shown && this.across() < 24 ? this.box() : null,
      rising = this.floor.step(dt, this.across(), this.uniforms.uKm.value, this.uniforms.uDpr.value, view);
    this.stayed = flying || this.dirty ? 0 : this.stayed + dt;
    // A little before they are needed, so the dots don't leave the map empty
    if (this.floor.shown && this.across() < ROOFS + 4 && this.stayed > 0.15 && this.stayed - dt <= 0.15)
      this.floor.visit(this.box());
    if (!flying && !growing && !hopping && !rising && !this.dirty) return false;
    this.dirty = false;

    this.camera.near = far / 60;
    this.camera.far = far * 8;
    this.camera.updateProjectionMatrix();
    const across = this.across();
    this.uniforms.uLift.value = this.uniforms.uKm.value * (6 + 26 * fade(across, 150, 2500));
    const quiet = this.floor.shown ? mix(1, 0.4, clamp((across - 700) / 900)) : 1;
    // The field of dots is gone once every dot on the map is a building
    this.uniforms.uQuiet.value = this.floor.shown ? 0.4 * clamp((across - 760) / 500) : 1;
    for (const l of this.layers) {
      const a = l.alpha(across) * quiet;
      l.object.visible = a > 0.01;
      // Wide lines are drawn piece by piece, and see-through pieces would show where they overlap. They pale instead
      if (l.material instanceof LineMaterial) l.material.color.set(l.color!).lerp(PALE, (1 - a) * 0.8);
      else l.material.opacity = a;
    }
    this.layNames();
    this.camera.updateMatrixWorld();
    for (const p of [this.names, this.markers, this.stray, this.tip]) p?.place(this.camera, this.size.w, this.size.h);
    this.streets.place(
      this.camera,
      this.size.w,
      this.size.h,
      this.size.left,
      this.floor.shown && !flying && across < ROOFS * 0.8,
    );
    const near: Near = across < ROOFS ? "roofs" : across < 420 ? "close" : across < 760 ? "dots" : "far";
    if (near !== this.close && !still) this.events.onClose((this.close = near));
    if (!flying && !still) this.point(); // the wheel moves the map under a pointer that stays where it is
    return true;
  }
}
