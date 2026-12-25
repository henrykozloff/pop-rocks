import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import type { CaseName, Site, Stage } from "../api";
import { GRID, NIGHT, STORE, SUN } from "../colors";
import { count, isAll, isDark, mw as mwText, percent } from "../format";
import {
  arms,
  boxes,
  carts,
  curtain,
  Flow,
  floor,
  meter,
  reaching,
  roof,
  shared,
  slab,
  walls,
  type Box,
  type Lane,
} from "./holo";
import { painted, stretches, strips, type Road } from "./streets";
import { calm, clamp, dispose, Flight, frame, mix, Pins, pose, poseOf, type Pose, type Rect } from "./view";

// One factory on its real piece of land, drawn as light: the wires and substations that are really
// there, the plan poprocks/layout.py made, and the hour by hour power poprocks/energy.py worked out.
// Where the grid can't feed it, nothing on the floor lights up. A building that already stands is drawn on its true
// outline, and its floor is lit only as far from the power room as its electrical service reaches.
// One unit is a meter: x runs east, z runs south, y is up, and the building stands in the middle.

// Is a point inside a wall given as x, z, x, z
const within = (p: THREE.Vector3, wall: number[]) => {
  let inside = false;
  for (let i = 0, j = wall.length - 2; i < wall.length; j = i, i += 2)
    if (wall[i + 1] > p.z !== wall[j + 1] > p.z)
      if (p.x < ((wall[j] - wall[i]) * (p.z - wall[i + 1])) / (wall[j + 1] - wall[i + 1]) + wall[i]) inside = !inside;
  return inside;
};

// The time on the clock, and what is switched on. `bigger` is the service that would run the whole floor
export type Moment = { month: number; hour: number; solar: boolean; battery: boolean; bigger: boolean };
export const caseOf = (m: Pick<Moment, "solar" | "battery" | "bigger">): CaseName => {
  const name = m.solar && m.battery ? "both" : m.solar ? "solar" : m.battery ? "battery" : "grid";
  return m.bigger ? `big ${name}` : name;
};

const LINE = "#9fd9c0"; // the drawing itself, a step quieter than the power running through it
const DARK = "#54705f"; // the same drawing with no power
const KEEP = Math.sqrt(0.88); // what a battery keeps each way, from ROUND_TRIP in poprocks/energy.py
const LIFT = 30; // how far the roof floats above the walls at most, so you can see in
const ALL = 1e6; // a reach that covers any floor
const LENS = 28; // degrees up and down. A long lens keeps parallel walls parallel, the way a drawing does
const SWAY = 6; // degrees to each side the view drifts, so it never leaves the angle it was framed for
const RISE = 1.4; // hills drawn a little taller than they are

// What ESA WorldCover's codes look like at night
const COVER: Record<number, [string, number]> = {
  10: ["#1f9a63", 7],
  20: ["#3d8f66", 2],
  30: ["#2f7a56", 0],
  40: ["#4a9c74", 0],
  50: ["#b9cfc6", 4],
  60: ["#6f8f80", 0],
  80: ["#2f7fc9", -2],
  90: ["#2a8f8a", 0],
  95: ["#1f9a63", 4],
};

// How much of a floor lies closer to the power room than this, from the distance that covers each percent of it
const covered = (reach: number[] | undefined, far: number) =>
  reach?.length ? reach.filter((r) => r < far).length / reach.length : 1;

export const at = (day: number[], hour: number) => {
  const h = Math.floor(hour) % 24;
  return mix(day[h], day[(h + 1) % 24], hour - Math.floor(hour));
};

// What the camera can be sent to look at: the whole plant, what is around it, or one stage by its place on the floor
type Shot = "plant" | "around" | number;

export class BlueprintView {
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(LENS, 1, 2, 40000);
  controls: OrbitControls;
  flight: Flight;
  active = false;
  private root = new THREE.Group();
  private pins: Pins;
  private site: Site | null = null;
  private flows: { flow: Flow; mw: (m: Moment) => number }[] = [];
  private ticks: ((m: Moment, dt: number) => void)[] = [];
  private fat: LineMaterial[] = [];
  private turn = 0;
  private dead = false;
  private line = LINE;
  private aim: Shot | null = null; // what the view was last fitted to, until someone moves it
  private shot: Pose | null = null; // and from where. It sways around that spot
  private sway = 0;
  private plant = new THREE.Group();
  private over = -1; // the stage being pointed at
  private held = -1; // and the one the camera has moved in on
  private resized = false;
  private rest = 0; // the pause before the camera moves in on the plant
  private scan = 0;
  private drift = true;
  private moment: Moment = { month: 6, hour: 13, solar: true, battery: true, bigger: false };
  private ground: (x: number, z: number) => number = () => 0;
  private size = { w: 1, h: 1 };
  private lift = LIFT;
  private full = 1; // the megawatts the thickest line stands for. One scale for every line of power on the drawing
  private wide = 1; // and how thick that is
  private lit: { el: HTMLElement; share: number }[] = []; // the stage names, and how much of each one's floor is lit
  private under: ReturnType<typeof slab> | null = null; // the lit floor, and the cables that light it
  private drawn: number[] = []; // the megawatts every feed carries now, in the order the plan lists them
  private spots: { x: number; z: number; far: number }[] = []; // every machine, to mark where the power stops
  private wires: { line: LineSegments2; bright: number }[] = []; // what is around it, quiet until someone looks there
  // Painted flat on the ground. A street's name steps aside while a label is over it
  private words: {
    mesh: THREE.Mesh;
    turn: number;
    ux: number;
    uz: number;
    wide: number;
    tall: number;
    full: number;
    arrow?: LineMaterial;
  }[] = [];

  constructor(canvas: HTMLCanvasElement, overlay: HTMLElement) {
    this.scene.background = new THREE.Color(NIGHT);
    this.scene.add(this.root);
    this.controls = new OrbitControls(this.camera, canvas);
    Object.assign(this.controls, {
      enableDamping: true,
      dampingFactor: 0.08,
      minDistance: 80,
      maxDistance: 31000,
      maxPolarAngle: 1.5,
      enabled: false,
    });
    this.controls.addEventListener("start", () => {
      this.drift = false;
      this.aim = null;
      this.rest = 0;
      this.flight.stop();
    });
    // Pointing at a stage lights it and the cable that feeds it. A click moves in on it, and another moves back out
    let down = [0, 0];
    canvas.addEventListener("pointermove", (e) => {
      if (this.active && !e.buttons && e.pointerType === "mouse") this.point(this.stageAt(e, canvas));
    });
    canvas.addEventListener("pointerleave", () => this.active && this.point(-1));
    canvas.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
    canvas.addEventListener("pointerup", (e) => {
      if (this.active && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) this.visit(this.stageAt(e, canvas));
    });
    this.flight = new Flight(this);
    this.pins = new Pins(
      overlay.appendChild(Object.assign(document.createElement("div"), { className: "plan-tags", hidden: true })),
    );
  }

  set shown(on: boolean) {
    this.active = this.controls.enabled = on;
    this.pins.host.hidden = !on;
  }

  // ---------- drawing one site ----------

  open(site: Site, arriving: boolean) {
    const place = ({ spot, layout }: Site) => [spot.lon, spot.lat, layout.length, layout.width].join(),
      moved = !this.site || place(this.site) !== place(site),
      held = !moved && this.site!.kind === site.kind ? this.held : -1;
    this.close();
    this.held = held;
    this.site = site;
    this.dead = isDark(site);
    this.line = this.dead ? DARK : LINE;
    this.turn = site.spot.turn; // its power yard faces the substation that would feed it
    this.lift = clamp(Math.min(site.layout.length, site.layout.width) * 0.22, 12, LIFT);
    this.ground = this.readGround(site);
    const supply = this.supplyAt(site);
    this.full = Math.max(site.energy.peak_mw, site.energy.big_mw ?? 0, ...site.energy.solar.flat());
    this.wide = clamp(Math.max(site.layout.length, site.layout.width) * 0.0068, 0.8, 2.8);

    const plant = (this.plant = new THREE.Group());
    plant.rotation.y = (this.turn * Math.PI) / 180;
    this.root.add(plant);
    const grid = floor(3200, site.layout.bay, LINE);
    grid.rotation.z = (this.turn * Math.PI) / 180; // squared up with the walls
    this.root.add(grid);
    this.addGround(site);
    this.addWires(site);
    this.addBuilding(site, plant);
    this.addYard(site, plant);
    this.addRoof(site, plant);
    this.addFeeds(site, plant);
    if (site.building) this.addStreet(site, plant, supply);
    else if (supply) this.addSupply(site, plant, supply);
    else
      this.tag(
        "dark",
        "No supply here for",
        this.local(plant, site.layout.substation.x, 40, site.layout.substation.z),
        mwText(site.mw),
      );
    if (site.building) this.addFront(site, plant);
    this.addSun(site);
    this.addSizes(site, plant);
    this.addStreets(site);
    this.addNeighbors(site);
    for (const m of this.fat) m.resolution.set(this.size.w, this.size.h);

    shared.uFocus.value = -1;
    shared.uLow.value = shared.uHigh.value = -1;
    shared.uOwn.value = ALL;
    if (arriving) shared.uReach.value = 0;
    this.scan = calm() || !arriving ? 1 : 0;
    if (!arriving) {
      if (moved) this.look("plant"); // new amps leave the view where someone turned it to
    } else {
      this.drift = !calm();
      // A building is already in view from the map, so the camera only keeps going down
      if (site.building) {
        pose(this, { x: 0, z: 0, far: 1950, tilt: 50, turn: this.turn + 10 });
        return this.look("plant", 3);
      }
      // First the land and the wire it would need, then the plant
      pose(this, { x: 0, z: 0, far: 6700, tilt: 12, turn: this.turn - 30 });
      this.look("around", 2.4, () => (this.rest = 1.1));
    }
  }

  close() {
    this.rest = 0;
    dispose(this.root);
    this.root.clear();
    this.pins.clear();
    this.flows = [];
    this.ticks = [];
    this.fat = [];
    this.lit = [];
    this.under = null;
    this.drawn = [];
    this.spots = [];
    this.words = [];
    this.wires = [];
    this.point(-1);
    this.held = -1;
    shared.uSpan.value.z = 0;
    this.site = null;
  }

  look(what: Shot, seconds = 1.6, then?: () => void) {
    if (!this.site) return;
    this.rest = 0;
    this.aim = what;
    this.held = typeof what === "number" ? what : -1;
    this.drift = !calm();
    this.sway = 0;
    this.shot = this.stand(what);
    this.flight.go(this.shot, seconds, then);
  }

  // Where the camera stands to see it
  private stand(what: Shot): Pose {
    const { layout, building } = this.site!,
      { length: L, width: W, height: H, substation: yard, battery, stages } = layout,
      { w, h } = this.size,
      lens = h / Math.tan((this.camera.fov * Math.PI) / 360), // the length of the lens, twice, in pixels
      wide = Math.max(w - this.left - 112, 240) / lens,
      tall = Math.max(h - this.below - 148, 180) / lens, // room for the tags on top
      turn = this.turn + 34,
      seen: number[][] = [];
    if (what === "around") {
      // The blocks around it, and the substation that matters when it is close enough to fit
      const s = this.supplyAt(this.site!),
        out = building ? 700 : 2000;
      for (let a = 0; a < 2 * Math.PI; a += 0.4) seen.push([Math.cos(a) * out, 0, Math.sin(a) * out]);
      if (s && Math.hypot(s.x, s.z) < (building ? 8000 : out * 2.6)) seen.push([s.x, 60, s.z]);
      return frame(seen, 50, turn, wide, tall);
    }
    if (typeof what === "number") {
      // One stage, with the cable that feeds it at its back and its name in front
      const { x0, x1, at, clear } = stages[what],
        depth = at.map((p) => p[1]);
      for (const x of [x0, x1])
        for (const z of [Math.min(...depth) - 8, Math.max(...depth) + 8, (clear ?? W / 2) + 16])
          seen.push([x, 0, z], [x, H, z]);
      return frame(this.swing(seen), 52, turn, wide, tall);
    }
    const top = H + (this.dead ? 0 : this.lift),
      back = Math.min(-W / 2, yard.z - yard.d / 2),
      north = Math.min(back, -W / 2 - 34);
    // The names of the stages stand 14 meters in front
    for (const x of [-L / 2, L / 2]) {
      for (const z of [-W / 2, W / 2 + 14]) seen.push([x, 0, z], [x, top, z]);
      seen.push([x, 0, north]);
    }
    for (const x of [yard.x - yard.w / 2, battery.x + battery.w / 2]) seen.push([x, 0, back], [x, 10, back]);
    return frame(this.swing(seen), 56, turn, wide, tall);
  }

  // Points around the plant, turned the way it is turned
  private swing(points: number[][]) {
    const a = (this.site!.spot.turn * Math.PI) / 180,
      c = Math.cos(a),
      s = Math.sin(a);
    return points.map(([x, y, z]) => [x * c + z * s, y, z * c - x * s]);
  }

  // ---------- pointing at a stage ----------

  // Which stage is on the floor under the pointer, or -1
  private stageAt(e: PointerEvent, canvas: HTMLElement) {
    if (!this.site || this.dead || this.out > 0.3) return -1;
    const { left, top, width, height } = canvas.getBoundingClientRect(),
      ray = new THREE.Raycaster();
    ray.setFromCamera(
      new THREE.Vector2(((e.clientX - left) / width) * 2 - 1, 1 - ((e.clientY - top) / height) * 2),
      this.camera,
    );
    const p = ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3()),
      { stages, outline, length: L, width: W } = this.site.layout;
    if (!p) return -1;
    this.plant.worldToLocal(p);
    const wall = outline?.flat() ?? [-L / 2, -W / 2, L / 2, -W / 2, L / 2, W / 2, -L / 2, W / 2];
    return within(p, wall) ? stages.findIndex((s) => p.x >= s.x0 && p.x < s.x1) : -1;
  }

  private point(stage: number) {
    this.over = stage;
    this.controls.domElement!.style.cursor = stage >= 0 ? "pointer" : "";
  }

  // Moves in on a stage, or back out to the whole plant. Says whether it moved
  visit(stage: number) {
    const to = stage === this.held ? -1 : stage;
    if (!this.active || (to < 0 && this.held < 0)) return false;
    this.look(to < 0 ? "plant" : to, 1.2);
    return true;
  }

  private get inHand() {
    return this.over >= 0 ? this.over : this.held;
  }

  // Everything but the stage in hand steps back, and the lit stretch of floor slides from one to the next
  private hand(dt: number) {
    const span = shared.uSpan.value,
      pick = this.inHand,
      to = this.site!.layout.stages[pick],
      k = calm() ? 1 : 1 - Math.exp(-dt * 9);
    if (to) {
      const jump = span.z < 0.02 ? 1 : k; // the first one doesn't slide in from somewhere else
      span.x = mix(span.x, to.x0, jump);
      span.y = mix(span.y, to.x1, jump);
    }
    span.z = mix(span.z, to ? 1 : 0, k);
    this.pins.host.classList.toggle("held", !!to);
    this.lit.forEach(({ el, share }, i) => {
      if (el.classList.toggle("picked", i === pick))
        el.querySelector("small")!.textContent =
          share > 0.995
            ? "All of it has power"
            : share < 0.005
              ? "None of it has power"
              : `${percent(share)} of it has power`;
    });
  }

  focus(system: string | null) {
    shared.uFocus.value = system && this.site ? this.site.energy.systems.indexOf(system) : -1;
  }

  set(m: Moment) {
    this.moment = m;
  }

  private supplyAt(site: Site) {
    const s = site.supply;
    if (!s) return null;
    const m = 111_320;
    const { lon, lat } = site.spot;
    return { x: (s.lon - lon) * m * Math.cos((lat * Math.PI) / 180), z: (lat - s.lat) * m };
  }

  private tag(kind: string, title: string, at: THREE.Vector3, detail = "") {
    const el = document.createElement(kind === "stage" ? "button" : "div");
    el.className = `tag ${kind}`;
    const value = document.createElement("b");
    value.textContent = detail;
    el.append(Object.assign(document.createElement("span"), { textContent: title }), value);
    this.pins.add(el, at, kind !== "stage");
    return value;
  }

  private readGround(site: Site) {
    const g = site.around.ground;
    if (!g) return () => 0;
    const half = g.size / 2,
      n = g.rows,
      clear = Math.max(site.layout.length, site.layout.width) * 0.85;
    // The picture is centered on the site's own spot, and the building may stand a little off it
    const { x: dx, z: dz } = site.spot;
    const height = (x: number, z: number) => {
      const c = clamp((x + dx + half) / g.size) * (n - 1),
        r = clamp((z + dz + half) / g.size) * (n - 1);
      const c0 = Math.min(Math.floor(c), n - 2),
        r0 = Math.min(Math.floor(r), n - 2),
        h = (i: number, j: number) => g.height[j * n + i];
      return mix(mix(h(c0, r0), h(c0 + 1, r0), c - c0), mix(h(c0, r0 + 1), h(c0 + 1, r0 + 1), c - c0), r - r0);
    };
    const level = height(0, 0);
    // The pad itself is graded flat
    return (x: number, z: number) => (height(x, z) - level) * RISE * clamp((Math.hypot(x, z) - clear) / clear);
  }

  private addGround(site: Site) {
    const g = site.around.ground;
    if (!g) return;
    const code = Uint8Array.from(atob(g.cover), (c) => c.charCodeAt(0)),
      step = g.size / g.cells,
      half = g.size / 2;
    const { length, width } = site.layout,
      pad = Math.max(length, width) / 2 + 60;
    const at: number[] = [],
      color: number[] = [],
      c = new THREE.Color();
    for (let r = 0; r < g.cells; r++)
      for (let k = 0; k < g.cells; k++) {
        const x = (k + 0.5) * step - half - site.spot.x,
          z = (r + 0.5) * step - half - site.spot.z;
        const look = COVER[code[r * g.cells + k]];
        if (!look || (Math.abs(x) < pad && Math.abs(z) < pad)) continue;
        c.set(look[0]);
        at.push(x, this.ground(x, z) + look[1], z);
        color.push(c.r, c.g, c.b);
      }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
    geo.setAttribute("tint", new THREE.Float32BufferAttribute(color, 3));
    const u = { uPx: { value: 1 }, uNear: { value: 0 } };
    const dots = new THREE.Points(
      geo,
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: u,
        vertexShader: /* glsl */ `attribute vec3 tint; uniform float uPx, uNear; varying vec3 vTint; varying float vA;
        void main() {
          vec4 v = viewMatrix * vec4(position, 1.0);
          gl_Position = projectionMatrix * v;
          float px = uPx * 9.0 / -v.z;
          gl_PointSize = clamp(px, 1.6, 9.0);
          float r = length(position.xz);
          vA = clamp(px / 1.6, 0.25, 1.0) * (1.0 - smoothstep(1700.0, 2560.0, r)) * smoothstep(uNear - 500.0, uNear, 3400.0 - r);
          vTint = tint;
        }`,
        fragmentShader: /* glsl */ `varying vec3 vTint; varying float vA;
        void main() { float d = length(gl_PointCoord - 0.5); gl_FragColor = vec4(vTint * vA * 0.75 * (1.0 - smoothstep(0.3, 0.5, d)), 1.0); }`,
      }),
    );
    dots.frustumCulled = false;
    this.root.add(dots);
    this.ticks.push(() => {
      u.uPx.value = (this.size.h * this.dpr) / 2 / Math.tan((this.camera.fov * Math.PI) / 360);
      u.uNear.value = mix(4000, 0, clamp(this.scan * 2)); // spreads outward from the plant as it arrives
    });
  }

  // Lines that stay the same width on screen
  private strokes(
    seg: number[],
    color: string,
    width: number,
    opacity: number,
    dashed = false,
    parent: THREE.Object3D = this.root,
  ) {
    if (!seg.length) return;
    const material = new LineMaterial({
      color,
      linewidth: width,
      transparent: true,
      opacity,
      depthWrite: false,
      dashed,
      dashSize: 26,
      gapSize: 18,
      blending: THREE.AdditiveBlending,
    });
    const line = new LineSegments2(new LineSegmentsGeometry().setPositions(seg), material);
    if (dashed) line.computeLineDistances();
    line.frustumCulled = false;
    this.fat.push(material);
    parent.add(line);
    return line;
  }

  private drape(path: [number, number][], y: number, step = 160) {
    const out: number[] = [];
    for (let i = 1; i < path.length; i++) {
      const [ax, az] = path[i - 1],
        [bx, bz] = path[i],
        n = Math.max(1, Math.ceil(Math.hypot(bx - ax, bz - az) / step));
      for (let k = 0; k < n; k++)
        for (const t of [k / n, (k + 1) / n]) {
          const x = mix(ax, bx, t),
            z = mix(az, bz, t);
          out.push(x, this.ground(x, z) + y, z);
        }
    }
    return out;
  }

  // The real streets around a building, with the closest names painted on the ground
  private addStreets(site: Site) {
    const roads = site.around.streets ?? [];
    if (!roads.length) return;
    // Cut into short pieces, so they can fade out with distance
    const short: Road[] = roads.map((r) => ({
      ...r,
      path: r.path.flatMap(([x, z], i): [number, number][] => {
        if (!i) return [[x, z]];
        const [px, pz] = r.path[i - 1],
          n = Math.ceil(Math.hypot(x - px, z - pz) / 90);
        return Array.from({ length: n }, (_, k) => [mix(px, x, (k + 1) / n), mix(pz, z, (k + 1) / n)]);
      }),
    }));
    const geo = strips(short, 0.02, 1),
      at = geo.getAttribute("position"),
      color = new Float32Array(at.count * 3),
      night = new THREE.Color(NIGHT),
      c = new THREE.Color();
    for (let i = 0; i < at.count; i++)
      c.set("#12382b")
        .lerp(night, clamp((Math.hypot(at.getX(i), at.getZ(i)) - 250) / 950))
        .toArray(color, 3 * i);
    geo.setAttribute("color", new THREE.BufferAttribute(color, 3));
    const paving = new THREE.Mesh(
      geo,
      new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, depthWrite: false }),
    );
    paving.renderOrder = -2;
    paving.frustumCulled = false;
    this.root.add(paving);

    const size = Math.max(site.layout.length, site.layout.width),
      tall = clamp(size * 0.045, 9, 24),
      named = new Map<string, { far: number; x: number; z: number; ux: number; uz: number }>();
    for (const { name, a, b, long } of stretches(roads)) {
      const room = (name.length * tall * 0.42) / long;
      if (room > 0.95) continue;
      // The spot on it closest to the building that still leaves room for the whole name
      const [ux, uz] = [(b[0] - a[0]) / long, (b[1] - a[1]) / long],
        near = clamp(-(a[0] * ux + a[1] * uz) / long, room / 2, 1 - room / 2),
        spot = (k: number) => [a[0] + ux * long * k, a[1] + uz * long * k],
        // Slides along the street until it is clear of the building's own feet
        k =
          [0, 1, -1, 2, -2, 3, -3]
            .map((step) => near + (step * room) / 2)
            .find((k) => k >= room / 2 && k <= 1 - room / 2 && this.clear(spot(k), ux, uz, room * long, tall)) ?? near,
        [x, z] = spot(k),
        far = Math.hypot(x, z);
      if (far < size / 2 + 520 && far < (named.get(name)?.far ?? Infinity)) named.set(name, { far, x, z, ux, uz });
    }
    for (const [name, { x, z, ux, uz }] of [...named].sort((a, b) => a[1].far - b[1].far).slice(0, 9))
      this.paint(name, tall, x, z, ux, uz, "#b9e6d2", 0.62);
  }

  // Whether words this wide and tall would miss the ones already on the ground
  private clear([x, z]: number[], ux: number, uz: number, wide: number, tall: number) {
    const along = [-0.5, -0.25, 0, 0.25, 0.5];
    return this.words.every(({ mesh, ...w }) =>
      along.every((i) =>
        along.every(
          (j) =>
            Math.hypot(
              x + ux * wide * i - mesh.position.x - w.ux * w.wide * j,
              z + uz * wide * i - mesh.position.z - w.uz * w.wide * j,
            ) >
            (tall + w.tall) * 0.6,
        ),
      ),
    );
  }

  // Words painted flat on the ground, along (ux, uz). Whichever way someone walks around the building, they read the
  // right way up
  private paint(
    text: string,
    tall: number,
    x: number,
    z: number,
    ux: number,
    uz: number,
    color: string,
    alpha: number,
  ) {
    const { mesh, wide } = painted(text, tall, color, alpha);
    mesh.position.set(x, 0.05, z);
    mesh.renderOrder = -1;
    this.root.add(mesh);
    this.words.push({ mesh, turn: Math.atan2(-uz, ux), ux, uz, wide, tall, full: alpha });
    return wide;
  }

  // The size of the building the way a drawing gives it: a line along each side, a tick at both ends, and the feet
  private addSizes(site: Site, plant: THREE.Group) {
    const { length: L, width: W, outline, stages } = site.layout,
      xs = outline?.map((p) => p[0]) ?? [-L / 2, L / 2],
      zs = outline?.map((p) => p[1]) ?? [-W / 2, W / 2],
      [x0, x1, z0, z1] = [Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs)],
      size = Math.max(L, W),
      off = Math.max(18, size * 0.07),
      front = Math.max(z1, ...stages.map((s) => s.clear ?? 0)) + Math.max(48, size * 0.17);
    const sides: [number, number, number, number][] = [
      [x0, front, x1, front],
      [x1 + off, z0, x1 + off, z1],
    ];
    for (const [ax, az, bx, bz] of sides) {
      const a = this.local(plant, ax, 0.3, az),
        b = this.local(plant, bx, 0.3, bz),
        long = a.distanceTo(b),
        [ux, uz] = [(b.x - a.x) / long, (b.z - a.z) / long],
        tall = clamp(size * 0.036, 6, 20),
        half =
          this.paint(
            `${count(Math.round((long * 3.28084) / 5) * 5)} ft`,
            tall,
            (a.x + b.x) / 2,
            (a.z + b.z) / 2,
            ux,
            uz,
            "#d8ffe9",
            0.8,
          ) / 2;
      const seg: number[] = [],
        tick = tall * 0.45;
      for (const [p, way] of [
        [a, 1],
        [b, -1],
      ] as [THREE.Vector3, number][]) {
        const stop = Math.max(0, long / 2 - half - tall * 0.3) * way;
        seg.push(p.x, 0.3, p.z, p.x + ux * stop, 0.3, p.z + uz * stop);
        seg.push(p.x - uz * tick, 0.3, p.z + ux * tick, p.x + uz * tick, 0.3, p.z - ux * tick);
      }
      this.strokes(seg, "#9fd9c0", 1, 0.5);
    }
    // North, behind the building and clear of its power yard, where the opening view always reaches
    const n = clamp(size * 0.045, 10, 26),
      [x, z] = this.north(site, plant);
    const arrow = this.strokes(
      [
        x,
        0.3,
        z + n,
        x,
        0.3,
        z - n,
        x,
        0.3,
        z - n,
        x - n * 0.3,
        0.3,
        z - n * 0.5,
        x,
        0.3,
        z - n,
        x + n * 0.3,
        0.3,
        z - n * 0.5,
      ],
      "#9fd9c0",
      1.2,
      0.6,
    )!;
    this.paint("N", n * 0.8, x, z - n * 1.6, 1, 0, "#d8ffe9", 0.8);
    this.words.at(-1)!.arrow = arrow.material;
  }

  private north({ layout }: Site, plant: THREE.Group): [number, number] {
    const { substation: yard, battery } = layout,
      half = layout.length / 2,
      room = half - (battery.x + battery.w / 2) > yard.x - yard.w / 2 + half ? 1 : -1; // the end with more room beside the yard
    const at = this.local(plant, half * 0.86 * room, 0, Math.min(-layout.width / 2 - 34, yard.z));
    return [at.x, at.z];
  }

  // Where the power runs out, said right at the line the light stops on
  private addFront(site: Site, plant: THREE.Group) {
    const at = this.local(plant, 0, site.layout.height, 0),
      value = this.tag("front", "Power reaches this far", at),
      el = value.parentElement!;
    let stood = -1;
    this.ticks.push((m) => {
      const { share } = site.energy.cases[caseOf(m)],
        want = this.reach(share),
        there = want < ALL && want > 0 && this.scan >= 1 && Math.abs(shared.uReach.value - want) < 2;
      el.classList.toggle("gone", !there);
      const text = `${percent(share)} of the floor`;
      if (value.textContent !== text) value.textContent = text;
      if (!there || stood === want) return;
      stood = want;
      // The machine closest to the line along the back wall, so the sign floats behind the lit floor and not over it
      let best = Infinity;
      for (const s of this.spots) {
        const off = Math.abs(s.far - want) * 4 + s.z * 1.5 - s.x * 0.2;
        if (off < best) ((best = off), at.copy(this.local(plant, s.x, site.layout.height, s.z)));
      }
    });
  }

  // What is really there: transmission lines on their towers, substations, freeways and rail
  private addWires(site: Site) {
    const { lines, subs, highways, rail } = site.around;
    // Roads and rail end short of the building, so nothing scribbles over it
    const keep = site.building ? Math.hypot(site.layout.length, site.layout.width) * 0.5 + 30 : 0,
      clear = (flat: number[]) => {
        const out: number[] = [];
        for (let i = 0; i < flat.length; i += 6)
          if (
            Math.hypot((flat[i] + flat[i + 3]) / 2 - site.spot.x, (flat[i + 2] + flat[i + 5]) / 2 - site.spot.z) > keep
          )
            out.push(...flat.slice(i, i + 6));
        return out;
      };
    const towers: number[] = [];
    for (const [low, high, y, w, o] of [
      [-1, 100, 18, 1, 0.3],
      [100, 220, 26, 1.3, 0.5],
      [220, 345, 34, 1.6, 0.65],
      [345, 9999, 42, 2, 0.8],
    ]) {
      const mine = lines.filter((l) => l.kv >= low && l.kv < high),
        line = this.strokes(
          mine.flatMap((l) => this.drape(l.path, y)),
          "#63d6a4",
          w,
          o,
        );
      if (line) this.wires.push({ line, bright: o });
      for (const l of mine) {
        let left = 0;
        for (let i = 1; i < l.path.length; i++) {
          const [ax, az] = l.path[i - 1],
            [bx, bz] = l.path[i],
            d = Math.hypot(bx - ax, bz - az);
          for (; left < d; left += 280) {
            const x = mix(ax, bx, left / d),
              z = mix(az, bz, left / d),
              g = this.ground(x, z),
              nx = (-(bz - az) / d) * y * 0.22,
              nz = ((bx - ax) / d) * y * 0.22;
            towers.push(x, g, z, x, g + y, z, x - nx, g + y * 0.9, z - nz, x + nx, g + y * 0.9, z + nz);
          }
          left -= d;
        }
      }
    }
    this.strokes(towers, "#3f9c78", 1, 0.4);
    this.strokes(clear(highways.flatMap((p) => this.drape(p, 2, 24))), "#d6e6de", 2.4, 0.22);
    this.strokes(clear(rail.flatMap((p) => this.drape(p, 2, 24))), "#d6e6de", 1.2, 0.3);
    this.root.add(
      boxes(
        subs.flatMap(({ at: [x, z], kv }): Box[] => {
          const s = kv >= 220 ? 1.5 : 1,
            y = this.ground(x, z);
          return [
            { x, y, z, w: 90 * s, h: 5, d: 64 * s },
            { x: x - 18 * s, y, z, w: 16, h: 16 * s, d: 12 },
            { x: x + 18 * s, y, z, w: 16, h: 16 * s, d: 12 },
          ];
        }),
        "#63d6a4",
        { fill: 0.05, edge: 0.8 },
      ),
    );
  }

  private addBuilding(site: Site, plant: THREE.Group) {
    const { length: L, width: W, height: H, bay, stages, docks, outline, substation: from } = site.layout;
    const index = (s: string) => site.energy.systems.indexOf(s);
    const frame: number[] = []; // columns every other bay, and walls between stages
    if (outline) {
      const edge: number[] = [];
      outline.forEach(([x, z], i) => {
        const [a, b] = outline[(i + 1) % outline.length];
        edge.push(x, 0, z, a, 0, b, x, H, z, a, H, b, x, 0, z, x, H, z);
        const long = Math.hypot(a - x, b - z),
          n = Math.floor(long / (bay * 2));
        for (let k = 1; k < n; k++) {
          const px = mix(x, a, k / n),
            pz = mix(z, b, k / n);
          frame.push(px, 0, pz, px, H, pz);
        }
      });
      const edgeOfLight = curtain(outline, from, H, GRID);
      this.under = slab(outline, from, bay, H - 1.2, GRID);
      plant.add(this.under.mesh, walls(outline, H, this.line, from), edgeOfLight.mesh);
      this.ticks.push(edgeOfLight.cut);
      const shell = this.strokes(edge, this.line, 1.5, 0.8, false, plant)!;
      reaching(shell.material, from);
      this.ticks.push(() => (shell.visible = this.scan > 0.35));
      for (const s of stages)
        for (const [a, b] of s.wall ?? []) frame.push(s.x0, 0.2, a, s.x0, 0.2, b, s.x0, H, a, s.x0, H, b);
    } else {
      plant.add(boxes([{ x: 0, y: 0, z: 0, w: L, h: H, d: W }], this.line, { fill: 0.018, edge: 0.62, px: 1.4 }));
      for (let x = -L / 2; x <= L / 2 + 1; x += bay * 2) for (const z of [-W / 2, W / 2]) frame.push(x, 0, z, x, H, z);
      for (const s of stages.slice(1)) frame.push(s.x0, 0.2, -W / 2, s.x0, 0.2, W / 2, s.x0, H, -W / 2, s.x0, H, W / 2);
    }
    const lines = new THREE.LineSegments(
      new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(frame, 3)),
      new THREE.LineBasicMaterial({
        color: this.line,
        transparent: true,
        opacity: 0.22,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    plant.add(lines);
    this.ticks.push(() => (lines.visible = this.scan > 0.5));

    const away = (x: number, z: number) => (outline ? Math.hypot(x - from.x, z - from.z) : -ALL),
      lanes: Lane[] = [];
    for (const s of stages) {
      const [w, h, d] = s.size,
        sys = index(s.system),
        spots = s.at.map(([x, z]) => ({ x, z, far: away(x, z) }));
      plant.add(
        boxes(
          spots.map((p) => ({ ...p, y: 0, w, h: s.thing === "robots" ? 0.5 : h, d, system: sys })),
          this.line,
          { fill: s.thing === "robots" ? 0.03 : 0.07, edge: s.thing === "racks" ? 0.34 : 0.55, px: 0.9 },
        ),
      );
      if (s.thing === "robots" && !this.dead) plant.add(arms(spots.slice(0, 170), sys, GRID));
      this.spots.push(...spots);
      const mid = (s.x0 + s.x1) / 2,
        wall = s.front ?? W / 2,
        end = (s.clear ?? wall) + 14;
      const name = this.tag("stage", s.name, this.local(plant, mid, 0, end));
      this.strokes([mid, 0, wall, mid, 0, end - 3], "#c5ebda", 1, 0.35, false, plant);
      const el = name.parentElement!,
        i = this.lit.push({ el, share: 1 }) - 1;
      if (!this.dead) {
        el.append(document.createElement("small"));
        el.addEventListener("pointerenter", () => this.point(i));
        el.addEventListener("pointerleave", () => this.point(-1));
        el.addEventListener("click", () => this.visit(i));
      }
      lanes.push(...this.aisles(s, away));
    }
    if (!this.dead) plant.add(carts(lanes, "#d8ffe9"));
    const trucks = [...docks.in, ...docks.out]
      .filter((_, i) => i % 3 !== 1)
      .map(([x, z]) => ({ x, y: 0.8, z, w: 14, h: 3.2, d: 2.8 }));
    if (!this.dead && trucks.length) plant.add(boxes(trucks, LINE, { fill: 0.05, edge: 0.5 }));
  }

  // The open lanes between rows of machines, where the carts drive
  private aisles({ at, size }: Stage, away: (x: number, z: number) => number): Lane[] {
    const rows = new Map<number, number[]>();
    for (const [x, z] of at) rows.set(x, [...(rows.get(x) ?? []), z]);
    const xs = [...rows.keys()].sort((a, b) => a - b),
      out: Lane[] = [];
    for (let i = 1; i < xs.length; i++) {
      const x = (xs[i - 1] + xs[i]) / 2,
        z = [...rows.get(xs[i - 1])!, ...rows.get(xs[i])!],
        z0 = Math.min(...z) - size[2] / 2,
        z1 = Math.max(...z) + size[2] / 2;
      if (xs[i] - xs[i - 1] - size[0] > 1.4 && z1 - z0 > 12)
        out.push({ x, z0, z1, far0: away(x, z0), far1: away(x, z1) });
    }
    return out.filter((_, i) => i % Math.ceil(out.length / 9) === 0);
  }

  // How far from the power room the power goes: as far as it takes to cover this share of the floor
  private reach(share: number) {
    const far = this.site?.layout.reach;
    if (!far || isAll(share)) return ALL;
    return share < 0.005 ? 0 : mix(far[Math.floor(share * 100)], far[Math.ceil(share * 100)], (share * 100) % 1);
  }

  // The big buildings really standing next door, as bare outlines
  private addNeighbors(site: Site) {
    const seg: number[] = [],
      tint: number[] = [];
    // When a tenant takes one end, the rest of the building comes first on the list and stands out more
    for (const [k, { height, at }] of (site.around.buildings ?? []).entries()) {
      const n = at.length / 2;
      let x = 0,
        z = 0;
      for (let i = 0; i < n; i++) ((x += at[2 * i] / n), (z += at[2 * i + 1] / n));
      const dim =
        (k === 0 && site.building?.space ? 0.75 : 0.34) * (1 - clamp((Math.hypot(x, z) - 250) / 1100, 0, 0.8));
      for (let i = 0; i < n; i++) {
        const j = (i + 1) % n,
          [ax, az, bx, bz] = [at[2 * i], at[2 * i + 1], at[2 * j], at[2 * j + 1]];
        seg.push(ax, 0, az, bx, 0, bz, ax, height, az, bx, height, bz, ax, 0, az, ax, height, az);
        for (const v of [0.45, 0.45, 1, 1, 0.45, 1]) tint.push(v * dim * 0.62, v * dim * 0.85, v * dim * 0.75);
      }
    }
    if (!seg.length) return;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(seg, 3));
    geo.setAttribute("color", new THREE.Float32BufferAttribute(tint, 3));
    this.root.add(
      new THREE.LineSegments(
        geo,
        new THREE.LineBasicMaterial({
          vertexColors: true,
          transparent: true,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      ),
    );
  }

  private local(plant: THREE.Group, x: number, y: number, z: number) {
    plant.updateMatrixWorld();
    return new THREE.Vector3(x, y, z).applyMatrix4(plant.matrixWorld);
  }

  private addYard(site: Site, plant: THREE.Group) {
    const { substation: s, battery: b, chillers: c, hvac, height: H } = site.layout,
      { energy } = site,
      index = (n: string) => energy.systems.indexOf(n);
    const gear: Box[] = [],
      today = energy.big_mw ? clamp(Math.ceil(energy.cap_mw! / 2.5), 1, s.pads) : s.pads;
    if (s.pads && today) {
      // The transformers it has today on pads along the wall, and the switchgear they feed
      for (let i = 0; i < today; i++) {
        const x = s.x - s.w / 2 + 6 + i * 8;
        gear.push({ x, y: 0, z: s.z, w: 7, h: 0.4, d: 7 }, { x, y: 0.4, z: s.z, w: 4, h: 3, d: 4 });
      }
      gear.push({ x: s.x, y: 0, z: s.z + s.d / 2 + 1.5, w: s.w - 2, h: 2.4, d: 1.6 });
    } else {
      gear.push({ x: s.x, y: 0, z: s.z, w: s.w, h: 3, d: s.d });
      for (const dx of [-12, 0, 12])
        gear.push(
          { x: s.x + dx, y: 0, z: s.z - 3, w: 6, h: 6.5, d: 7 },
          { x: s.x + dx, y: 6.5, z: s.z - 3, w: 0.8, h: 5, d: 0.8 },
        );
    }
    plant.add(boxes(gear, this.dead ? DARK : GRID, { fill: 0.06, edge: 0.9 }));
    if (c)
      plant.add(
        boxes(
          [-10.5, -3.5, 3.5, 10.5].map((dx) => ({
            x: c.x + dx,
            y: 0,
            z: c.z,
            w: 5.5,
            h: 4.5,
            d: c.d - 4,
            system: index("cold"),
          })),
          this.line,
          { fill: 0.05, edge: 0.7 },
        ),
      );
    plant.add(
      boxes(
        hvac.map(([x, z]) => ({ x, y: H, z, w: 9, h: 3, d: 5, system: index("air") })),
        this.line,
        { fill: 0.05, edge: 0.6 },
      ),
    );

    if (this.dead) return;
    if (s.pads && today && energy.big_mw) this.addGrown(site, plant, today, s.pads);

    // The battery: containers that fill and drain through the day
    const cans: Box[] = [];
    const lines = b.cans ? 2 : 3;
    for (let i = 0; i < (b.cans ?? 15); i++)
      cans.push({
        x: b.x - b.w / 2 + 4 + Math.floor(i / lines) * 8,
        y: 0,
        z: b.z + ((i % lines) - (lines - 1) / 2) * 7,
        w: 6.2,
        h: 3.2,
        d: 4.6,
      });
    const shell = boxes(cans, STORE, { fill: 0.03, edge: 0.8 }),
      charge = boxes(
        cans.map((k) => ({ ...k, w: 5.6, d: 4 })),
        STORE,
        { fill: 0.55, edge: 0.3 },
      );
    plant.add(shell, charge);
    const value = this.tag("store", "Battery", this.local(plant, b.x, 6, b.z)),
      el = value.parentElement!;
    const levels = new Map<CaseName, number[][]>();
    this.ticks.push((m) => {
      shell.visible = charge.visible = m.battery;
      el.hidden = !m.battery;
      if (!m.battery) return;
      const name = caseOf(m),
        flow = at(energy.cases[name].battery[m.month], m.hour);
      if (!levels.has(name)) levels.set(name, this.levels(site, name));
      (charge.material as THREE.ShaderMaterial).uniforms.uLevel.value = at(levels.get(name)![m.month], m.hour);
      value.textContent =
        Math.abs(flow) < site.mw * 0.002 ? "Resting" : flow > 0 ? `Giving ${mwText(flow)}` : `Taking ${mwText(-flow)}`;
    });
    this.addFlow(
      plant,
      [
        [b.x, 3, b.z],
        [s.x, 3, s.z],
      ],
      STORE,
      (m) => (m.battery ? at(energy.cases[caseOf(m)].battery[m.month], m.hour) : 0),
      { gap: 26 },
    );
  }

  // The new service: the transformers it adds to today's when it is switched on, or a bigger one in place of the last
  private addGrown(site: Site, plant: THREE.Group, today: number, pads: number) {
    const { substation: s } = site.layout,
      first = Math.min(today, pads - 1),
      size = today < pads ? 4.2 : 6;
    const spots = Array.from({ length: pads - first }, (_, i) => s.x - s.w / 2 + 6 + (first + i) * 8);
    const gear = boxes(
      spots.flatMap((x) => [
        { x, y: 0, z: s.z, w: 7, h: 0.4, d: 7 },
        { x, y: 0.4, z: s.z, w: size, h: size * 0.8, d: size },
      ]),
      GRID,
      { fill: 0.5, edge: 1 },
    );
    plant.add(gear);
    this.ticks.push((m) => void (gear.visible = m.bigger)); // the note at the meter says how big it is
  }

  // How full the battery is at the start of each hour, from 0 to 1, for every month
  private levels(site: Site, name: CaseName) {
    return site.energy.cases[name].battery.map((day) => {
      let level = 0;
      const all = day.map((f) => {
        const now = level;
        level -= f > 0 ? f / KEEP : f * KEEP;
        return now;
      });
      const low = Math.min(...all),
        full = Math.max(site.energy.battery_mwh, Math.max(...all) - low, 0.001);
      return all.map((v) => clamp((v - low) / full, 0.02, 1));
    });
  }

  private addRoof(site: Site, plant: THREE.Group) {
    if (this.dead) return;
    const { length: L, width: W, height: H, solar, wires, outline } = site.layout,
      { energy } = site,
      peak = Math.max(...energy.solar.flat(), 0.01);
    const top = roof(L, W, solar.share, SUN, outline),
      y = H + this.lift;
    top.mesh.position.y = y;
    plant.add(top.mesh);
    const posts: number[] = [];
    const corners = outline ?? [-L / 2, L / 2].flatMap((x) => [-W / 2, W / 2].map((z): [number, number] => [x, z]));
    for (const [x, z] of corners.length > 16 ? [] : corners) posts.push(x, H, z, x, y, z);
    const guide = new THREE.LineSegments(
      new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(posts, 3)),
      new THREE.LineDashedMaterial({
        color: SUN,
        dashSize: 3,
        gapSize: 3,
        transparent: true,
        opacity: 0.35,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    guide.computeLineDistances();
    plant.add(guide);
    const rim = outline
      ? this.strokes(
          outline.flatMap(([x, z], i) => {
            const [a, b] = outline[(i + 1) % outline.length];
            return [x, y, z, a, y, b];
          }),
          SUN,
          1.3,
          0.6,
          false,
          plant,
        )!
      : null;
    const value = this.tag("sun", "Roof solar", this.local(plant, -L * 0.42, y + 6, W * 0.2)),
      el = value.parentElement!;
    // The panels show themselves for a moment, then dim so the lit floor under them stays readable
    let glow = 1;
    this.ticks.push((m, dt) => {
      glow = m.solar ? Math.max(0.42, glow - dt * 0.22) : 1;
      const now = at(energy.solar[m.month], m.hour);
      top.mesh.visible = guide.visible = m.solar;
      if (rim) rim.visible = m.solar;
      el.hidden = !m.solar;
      top.set(now / peak, glow);
      value.textContent = now < site.mw * 0.002 ? "Dark" : `Making ${mwText(now)}`;
    });
    // It comes down beside the wire from the yard and lands on the same run
    const [x, bus, z] = wires[0].path.at(-1)!,
      down = this.addFlow(
        plant,
        [
          [x, y, z],
          [x, bus, z],
        ],
        SUN,
        (m) => (m.solar ? at(energy.solar[m.month], m.hour) : 0),
        { gap: 14 },
      );
    this.ticks.push((m) => (down.mesh.visible = m.solar));
  }

  // Drawn the way the wiring is: one run in from the yard, one along the wall and a branch to each part of the floor.
  // Every line carries what is past it, so how thick it is says how many megawatts are in it
  private addFeeds(site: Site, plant: THREE.Group) {
    if (this.dead) return;
    const { energy, layout } = site,
      { stages, feeds, wires, hvac, chillers } = layout,
      gap = site.building ? 18 : 34;
    wires.forEach(({ path, feeds: past }, i) => {
      const its = past.map((k) => ({ k, system: energy.systems.indexOf(feeds[k].system) })),
        picked = () => its.some((f) => f.system === shared.uFocus.value),
        branch = site.building && past.every((k) => stages.some((s) => s.name === feeds[k].to));
      const line: Flow = this.addFlow(
        plant,
        path,
        GRID,
        (m) => {
          // With one system picked out in the panel, a shared line thins to that system's part of it
          const mw = its.reduce((n, f) => n + (!picked() || f.system === shared.uFocus.value ? this.drawn[f.k] : 0), 0),
            sun = !i && m.solar && !picked() ? at(energy.solar[m.month], m.hour) : 0; // the roof joins after the first run
          line.system(picked() ? shared.uFocus.value : -2);
          const mine = its.some((f) => feeds[f.k].to === stages[this.inHand]?.name);
          line.dim(mine ? 1 : 1 - 0.7 * shared.uSpan.value.z);
          if (!i) line.color(mw < sun ? SUN : GRID);
          return mw - sun;
        },
        { gap, from: branch ? layout.substation : null }, // the lights along the wall are on wherever the floor is dark
      );
    });
    // The floor is lit by the cables over it, each run by what it carries now
    const { under } = this;
    stages.slice(0, under ? under.runs.length : 0).forEach((s, i) => {
      const its = feeds.flatMap((f, k) => (f.to === s.name ? [k] : []));
      if (!its.length) return;
      const [a, b] = wires
        .filter((w) => w.feeds.includes(its[0]))
        .at(-1)!
        .path.slice(-2);
      under!.runs[i].set(a[0], a[2], b[0], b[2]);
      this.ticks.push(() => {
        under!.load[i] = Math.sqrt(clamp(its.reduce((n, k) => n + this.drawn[k], 0) / (site.mw * 0.45)));
      });
    });
    // Every label adds up the feeds it speaks for
    const says = (value: Element, mine: (to: string) => boolean, off = () => false) => {
      const its = feeds.flatMap((f, i) => (mine(f.to) ? [i] : [])),
        tag = value.closest<HTMLElement>(".overhead");
      this.ticks.push(() => {
        const draw = its.reduce((n, i) => n + this.drawn[i], 0),
          text = off() ? "Not reached" : mwText(draw);
        if (tag) tag.hidden = draw < 0.0005; // a floor full of dry rooms has its air counted in them
        if (value.textContent !== text) value.textContent = text;
      });
    };
    stages.forEach((s, i) => {
      const name = this.lit[i];
      says(
        name.el.querySelector("b")!,
        (to) => to === s.name,
        () => name.share < 0.01,
      );
    });
    if (chillers && feeds.some((f) => f.to === "Chillers"))
      says(this.tag("overhead", "Chillers", this.local(plant, chillers.x, 6, chillers.z)), (to) => to === "Chillers");
    // What the building itself takes hangs over one of the units on the roof, near the far left corner
    const overhead = (to: string) => to !== "Chillers" && !stages.some((s) => s.name === to);
    if (!feeds.some((f) => overhead(f.to))) return;
    const { length: L, width: W, height: H } = layout,
      off = ([x, z]: [number, number]) => Math.hypot(x + L * 0.3, z + W * 0.3),
      [x, z] = [...hvac].sort((a, b) => off(a) - off(b))[0] ?? [-L * 0.3, -W * 0.5];
    says(this.tag("overhead", "Air and lights", this.local(plant, x, H + 3, z)), overhead);
  }

  // What every feed carries this hour. Together they carry what the building uses, split by how much of the floor each
  // one feeds is lit. The dark part is still a plain warehouse, and its air and lights are on
  private draws(site: Site, m: Moment): number[] {
    const { load, systems, cases } = site.energy,
      { stages, feeds } = site.layout,
      { share, load: uses } = cases[caseOf(m)],
      all = at(uses[m.month], m.hour),
      hour = Math.floor(m.hour) % 24,
      full = load[m.month][hour].map((v, k) => mix(v, load[m.month][(hour + 1) % 24][k], m.hour % 1)),
      stage = feeds.map((f) => stages.findIndex((s) => s.name === f.to)),
      plain = Math.max(0, all - share * full.reduce((a, b) => a + b, 0)) / stage.filter((i) => i < 0).length;
    const parts = feeds.map((f, i) => {
      const its = full[systems.indexOf(f.system)] * f.share;
      return stage[i] < 0 ? its * share + plain : its * this.lit[stage[i]].share;
    });
    const sum = parts.reduce((a, b) => a + b, 0) || 1;
    return parts.map((p) => (p * all) / sum);
  }

  // How a building that already stands is fed: off the street. Those lines aren't on any public map, so the last
  // stretch is drawn as a dash, and only the substation at the far end of it is real
  private addStreet(site: Site, plant: THREE.Group, s: { x: number; z: number } | null) {
    const { substation: yard } = site.layout,
      end = this.local(plant, yard.x, 4, yard.z),
      out = this.local(plant, yard.x, 4, yard.z - 90);
    // It leaves the back of the building, then heads for the substation
    const far = s ? Math.hypot(s.x - out.x, s.z - out.z) : 0,
      bend = s && far > 60 ? this.wayOut(site, plant, out, s) : out;
    out.y = 9;
    const flow = new Flow([bend, out, end], GRID, this.full, { wide: this.wide, gap: 26 });
    this.root.add(flow.mesh);
    const now = (m: Moment) => at(site.energy.cases[caseOf(m)].grid[m.month], m.hour);
    this.flows.push({ flow, mw: now });
    if (s) {
      const y = this.ground(s.x, s.z);
      this.strokes([bend.x, 9, bend.z, s.x, y + 12, s.z], GRID, 1.2, 0.35, true);
      this.root.add(boxes([{ x: s.x, y, z: s.z, w: 90, h: 7, d: 66 }], GRID, { fill: 0.03, edge: 1, px: 1.4 }));
      this.tag(
        "place far-only",
        site.supply!.text,
        new THREE.Vector3(s.x, y + 24, s.z),
        `${site.supply!.mi.toFixed(1)} mi ${site.supply!.way}`,
      );
    }
    // The meter stands on it just outside, and says how much of the service is in use
    const round = clamp(site.layout.width * 0.09, 6, 13),
      dial = meter(round),
      z = yard.z - yard.d / 2 - round - 7;
    dial.mesh.position.set(yard.x, 5, z);
    plant.add(dial.mesh);
    const value = this.tag("grid", "From the street", this.local(plant, yard.x, 6, z)),
      title = value.previousSibling as HTMLElement,
      used = value.parentElement!.appendChild(document.createElement("small")),
      made = this.madeFrom(site, value),
      { cap_mw, big_mw } = site.energy,
      { amps, grown } = site.service!;
    this.ticks.push((m) => {
      const v = now(m),
        back = v < -site.mw * 0.002,
        part = v / (m.bigger ? big_mw! : cap_mw!);
      title.textContent = back ? "Back to the street" : "From the street";
      value.textContent = mwText(Math.abs(v));
      used.textContent = `${percent(Math.abs(part))} of what ${m.bigger ? grown : count(amps) + " amps"} can carry`;
      made.hidden = back || this.tight;
      flow.color(back ? SUN : GRID);
      dial.set(clamp(part, -1, 1), back ? SUN : GRID);
    });
  }

  // A small window has room for the numbers only
  private get tight() {
    return this.size.w - this.left < 760 || this.size.h - this.below < 560;
  }

  // What this part of the grid makes its power from, under what comes in
  private madeFrom(site: Site, value: HTMLElement) {
    const line = document.createElement("small");
    line.textContent = `The grid here is ${site.mix.says}`;
    return value.parentElement!.appendChild(line);
  }

  // Straight for the substation if nothing stands in the way, or else the smallest turn that misses the neighbors
  private wayOut(site: Site, plant: THREE.Group, from: THREE.Vector3, to: { x: number; z: number }) {
    const walls = (site.around.buildings ?? []).map((b) => b.at),
      own = site.layout.outline?.map(([x, z]) => this.local(plant, x, 0, z)).flatMap((p) => [p.x, p.z]),
      all = own ? [...walls, own] : walls,
      ahead = Math.atan2(to.z - from.z, to.x - from.x);
    const go = (a: number, d: number) => new THREE.Vector3(from.x + Math.cos(a) * d, 9, from.z + Math.sin(a) * d);
    for (const off of [0, 15, -15, 30, -30, 45, -45, 60, -60, 80, -80, 100, -100]) {
      const a = ahead + (off * Math.PI) / 180;
      if (![15, 30, 45, 60, 75, 90].some((d) => all.some((w) => within(go(a, d), w)))) return go(a, 75);
    }
    return go(ahead, 60);
  }

  // The wire that would have to be built, from the substation that is really there to the plant's own yard
  private addSupply(site: Site, plant: THREE.Group, s: { x: number; z: number }) {
    const { substation: yard } = site.layout,
      end = this.local(plant, yard.x, 9, yard.z),
      path: THREE.Vector3[] = [];
    const far = Math.hypot(s.x - end.x, s.z - end.z),
      n = Math.max(6, Math.ceil(far / 120));
    for (let i = 0; i <= n; i++) {
      const x = mix(s.x, end.x, i / n),
        z = mix(s.z, end.z, i / n);
      path.push(new THREE.Vector3(x, Math.max(this.ground(x, z) + 14, i === n ? end.y : 0), z));
    }
    const y = this.ground(s.x, s.z);
    this.tag(
      "place",
      site.supply!.text,
      new THREE.Vector3(s.x, y + 34, s.z),
      `${site.supply!.mi.toFixed(1)} mi ${site.supply!.way}`,
    );
    this.root.add(
      boxes([{ x: s.x, y, z: s.z, w: 130, h: 8, d: 96 }], this.dead ? DARK : GRID, { fill: 0.03, edge: 1, px: 1.4 }),
    );
    if (this.dead) {
      this.tag("dark", "Too weak or too far for", new THREE.Vector3(end.x, 40, end.z), mwText(site.mw));
      return;
    }
    const flow = new Flow(path, GRID, this.full, { wide: this.wide, gap: 90 });
    this.root.add(flow.mesh);
    const now = (m: Moment) => at(site.energy.cases[caseOf(m)].grid[m.month], m.hour);
    this.flows.push({ flow, mw: now });
    const wire = `, ${site.supply!.mi.toFixed(1)} mi of new line`;
    const near = Math.min(0.5, 210 / Math.max(far, 1)),
      value = this.tag("grid", "From the grid", new THREE.Vector3(mix(end.x, s.x, near), 30, mix(end.z, s.z, near))),
      title = value.previousSibling as HTMLElement,
      made = this.madeFrom(site, value);
    this.ticks.push((m) => {
      const v = now(m),
        back = v < -site.mw * 0.002;
      title.textContent = (back ? "Back to the grid" : "From the grid") + wire;
      value.textContent = mwText(Math.abs(v));
      made.hidden = back || this.tight;
      flow.color(back ? SUN : GRID);
    });
  }

  private addFlow(
    plant: THREE.Group,
    path: number[][],
    color: string,
    mw: (m: Moment) => number,
    { gap = 20, from = null as { x: number; z: number } | null } = {},
  ): Flow {
    const flow = new Flow(
      path.map(([x, y, z]) => new THREE.Vector3(x, y, z)),
      color,
      this.full,
      { wide: this.wide, gap, from },
    );
    plant.add(flow.mesh);
    this.flows.push({ flow, mw });
    return flow;
  }

  // The sun crosses from east to west over the plant, on the hours it is really up that month
  private addSun(site: Site) {
    const R = site.layout.length * 0.75 + (site.building ? 40 : 90),
      spot = (a: number) => new THREE.Vector3(Math.cos(a) * R, Math.sin(a) * R * 0.72 + 6, Math.sin(a) * R * 0.45);
    const arc: number[] = [];
    for (let i = 0; i < 60; i++)
      if (i % 2 === 0) arc.push(...spot((i / 60) * Math.PI).toArray(), ...spot(((i + 1) / 60) * Math.PI).toArray());
    const path = this.strokes(arc, SUN, 1.2, 0.3)!;
    const disc = new THREE.Sprite(
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: { uColor: { value: new THREE.Color(SUN) }, uWide: { value: R * 0.17 } },
        vertexShader: /* glsl */ `uniform float uWide; varying vec2 vUv; void main() { vUv = uv; vec4 c = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0); c.xy += position.xy * uWide; gl_Position = projectionMatrix * c; }`,
        fragmentShader: /* glsl */ `varying vec2 vUv; uniform vec3 uColor; void main() { float d = length(vUv - 0.5) * 2.0; gl_FragColor = vec4(uColor * (smoothstep(0.34, 0.28, d) * 1.6 + 0.35 * pow(max(0.0, 1.0 - d), 2.0)), 1.0); }`,
      }) as unknown as THREE.SpriteMaterial,
    );
    this.root.add(disc);
    this.ticks.push((m) => {
      const day = site.energy.solar[m.month],
        up = day.findIndex((v) => v > 0) - 0.5,
        down = 23 - [...day].reverse().findIndex((v) => v > 0) + 0.5,
        a = ((m.hour - up) / (down - up)) * Math.PI;
      path.visible = m.solar && this.scan > 0.8; // no panels, no sun to follow
      disc.visible = path.visible && a > 0 && a < Math.PI;
      if (disc.visible) disc.position.copy(spot(a));
    });
  }

  // ---------- every frame ----------

  private left = 0;
  private below = 0;
  private dpr = 1;
  private out = 0; // how far back the camera is, from 0 over the building to 1 looking at what is around it

  resize(w: number, h: number, left: number, below: number, dpr: number) {
    this.resized ||= w !== this.size.w || h !== this.size.h || left !== this.left || below !== this.below;
    this.size = { w, h };
    Object.assign(this, { left, below, dpr });
    this.camera.aspect = w / h;
    // The panel covers the left and the day chart the bottom, so the middle of the view moves up and right.
    // The 34 leaves room for the tags over the plant
    this.camera.setViewOffset(w, h, -left / 2, below ? below / 2 - 34 : 0, w, h);
    for (const m of this.fat) m.resolution.set(w, h);
  }

  // Sets up one still at its own size, from the opening angle with nothing picked, and gives back a way to undo it
  still(w: number, h: number, below: number, dpr: number) {
    const { size, left, below: under, dpr: was, resized } = this,
      seen = poseOf(this),
      span = shared.uSpan.value.z;
    this.resize(w, h, 0, below, dpr);
    if (this.site) this.power(60); // a picture taken while the light is still on its way shows where it ends up
    pose(this, this.stand("plant"));
    shared.uSpan.value.z = 0;
    for (const { el } of this.lit) el.classList.remove("picked");
    this.camera.updateProjectionMatrix();
    this.camera.updateMatrixWorld();
    for (const { mesh } of this.words) mesh.visible = true;
    this.pins.host.className = "plan-tags still"; // no fades half done
    for (let i = 0; i < 40; i++) this.pins.place(this.camera, w, h); // the tags settle
    this.makeRoom(1); // and the street names under them step aside
    return () => {
      this.resize(size.w, size.h, left, under, was);
      this.resized = resized;
      pose(this, seen);
      shared.uSpan.value.z = span;
      this.pins.host.className = "plan-tags"; // the next frame puts back the rest
    };
  }

  sign(pen: CanvasRenderingContext2D, caption?: Rect) {
    this.pins.draw(pen, caption);
  }

  // Power creeps out across the floor, or draws back, to where it reaches now
  private spread(dt: number) {
    const { stages, reach } = this.site!.layout,
      most = (reach?.at(-1) ?? 0) + 30,
      want = Math.min(this.reach(this.site!.energy.cases[caseOf(this.moment)].share), most),
      wait = this.scan < 0.55, // once the building stands
      now = Math.min(shared.uReach.value, most);
    const next = wait ? now : calm() ? want : want + (now - want) * Math.exp(-dt * 2.2);
    shared.uReach.value = !this.site!.building || next > most - 1 ? ALL : Math.abs(next - want) < 0.1 ? want : next;
    // A stage's name fades with the share of its floor that is lit
    this.lit.forEach((name, i) => {
      name.share = covered(stages[i].reach, shared.uReach.value);
      name.el.classList.toggle("off", !name.share);
      if (reach) name.el.style.opacity = (0.55 + 0.45 * name.share).toFixed(2);
    });
    this.range();
  }

  // While the amps are a guess, two dashed arcs on the floor say how far half and twice as many would go
  private range() {
    const { service, building } = this.site!,
      guess = building && service && !service.known && caseOf(this.moment) === "grid" && this.scan >= 1,
      at = (i: number) => {
        const r = guess && service.ifs[i] ? this.reach(service.ifs[i].share) : -1;
        return r > 0 && r < ALL ? r : -1;
      };
    [shared.uLow.value, shared.uHigh.value] = [at(0), at(1)];
    // What the roof, the battery or a new service adds to its own reach wears another color
    const m = this.moment;
    shared.uOwn.value = building && caseOf(m) !== "grid" ? this.reach(this.site!.energy.cases.grid.share) : ALL;
    shared.uAdd.value.set(m.bigger ? "#a8ffd6" : m.solar ? SUN : STORE);
  }

  private makeRoom(dt: number) {
    const { w, h } = this.size,
      v = new THREE.Vector3();
    for (const { mesh, ux, uz, wide, tall, full, arrow } of this.words) {
      let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
      for (const i of [-0.5, 0.5])
        for (const j of [-0.4, 0.4]) {
          const { x, z } = mesh.position;
          v.set(x + ux * wide * i - uz * tall * j, 0, z + uz * wide * i + ux * tall * j).project(this.camera);
          const [px, py] = [((v.x + 1) / 2) * w, ((1 - v.y) / 2) * h];
          [x0, y0, x1, y1] = [Math.min(x0, px), Math.min(y0, py), Math.max(x1, px), Math.max(y1, py)];
        }
      const hit = this.pins.taken.some((b) => x0 < b.x + b.w && b.x < x1 && y0 < b.y + b.h && b.y < y1),
        look = mesh.material as THREE.MeshBasicMaterial;
      if (arrow) arrow.opacity = look.opacity * 0.75;
      look.opacity += ((hit ? 0.06 : full) - look.opacity) * (calm() ? 1 : Math.min(1, dt * 5));
    }
  }

  // Raises the building, spreads the power over its floor and writes down what every line carries
  private power(dt: number) {
    const site = this.site!,
      tall = site.layout.height + this.lift + 60;
    this.scan = Math.min(1, this.scan + dt / 3.2);
    shared.uScan.value = this.scan < 1 ? this.scan ** 1.6 * tall : 1e6;
    this.spread(dt);
    if (!this.dead) this.drawn = this.draws(site, this.moment);
    for (const f of this.flows) f.flow.carry(f.mw(this.moment), calm() ? 0 : Math.min(dt, 1));
    for (const t of this.ticks) t(this.moment, dt);
  }

  step(dt: number) {
    if (!this.active || !this.site) return false;
    if (this.rest > 0 && (this.rest -= dt) <= 0) this.look("plant", 2.6);
    if (this.resized && !this.flight.going && this.rest <= 0) {
      this.resized = false;
      if (this.aim !== null) this.look(this.aim, 0.5);
    }
    if (!this.flight.step(dt)) {
      if (this.drift && this.shot && this.rest <= 0) {
        this.sway += dt * Math.min(1, this.sway + 0.05); // sets off slowly
        pose(this, { ...this.shot, turn: this.shot.turn + SWAY * Math.sin(this.sway * 0.12) });
      }
      this.controls.update(dt);
    }
    if (!calm()) shared.uTime.value += dt;
    this.hand(dt);
    this.power(dt);
    for (const { mesh, turn, ux, uz } of this.words) {
      const away = (mesh.position.x - this.camera.position.x) * uz - (mesh.position.z - this.camera.position.z) * ux;
      mesh.rotation.y = away >= 0 ? turn : turn + Math.PI;
    }
    const far = this.camera.position.distanceTo(this.controls.target),
      { length, width } = this.site.layout,
      out = (this.out = clamp((far / Math.max(length, width, 200) - 5.2) / 3.9)); // 0 over the building, 1 looking at what is around it
    for (const { mesh } of this.words) mesh.visible = out < 1;
    // From out there the line that feeds this building matters most, and the others only show where it is
    if (this.site.building)
      for (const { line, bright } of this.wires) line.material.opacity = bright * mix(1, 0.45, out);
    this.camera.near = Math.max(1, far / 120);
    this.camera.far = far * 6 + 12000;
    this.camera.updateProjectionMatrix();
    this.camera.updateMatrixWorld();
    this.pins.host.classList.toggle("tight", this.size.h - this.below < 420); // room for the names alone
    this.pins.place(this.camera, this.size.w, this.size.h, this.size.h - this.below);
    if (out < 1) this.makeRoom(dt);
    // Names crowd each other from far away
    this.pins.host.classList.toggle("early", this.scan < 0.7); // nothing on the floor is running yet
    this.pins.host.classList.toggle("far", far > Math.max(this.site.layout.length * 5.9, 910));
    return true;
  }
}
