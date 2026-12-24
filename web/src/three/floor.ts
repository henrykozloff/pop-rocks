import * as THREE from "three";
import * as api from "../api";
import type { Outline, Skyline } from "../api";
import { count, percent } from "../format";
import { project, unproject } from "../geo";
import { strips, type Road } from "./streets";
import { calm, clamp, mix } from "./view";

// The country's industrial floor, in three steps on the way down: a column for every square of the map, then a dot
// for every building, then the buildings themselves on their real outlines. Green is floor that could run the
// automation picked in the panel on the power a building that size usually has. Pale is floor that couldn't.

const TALL = 1.9; // kilometers of column for a million square feet
const RAISE = 2.2; // buildings are drawn a little taller than they are
const LIT = new THREE.Color("#12a866"),
  PLAIN = new THREE.Color("#b4c3bb");

export type Hit = {
  at: THREE.Vector3;
  title: string;
  detail: string;
  go: { lon: number; lat: number } | null;
  x: number;
  z: number;
};

export class FloorLayer {
  root = new THREE.Group();
  dirty = true;
  private sky: Skyline | null = null;
  private columns: THREE.InstancedMesh | null = null;
  private dots: { at: Float32Array; geo: THREE.BufferGeometry; mesh: THREE.Points; n: number } | null = null;
  private share: Uint8Array | null = null;
  private town: { box: number[]; list: (Outline & { ring: number[] })[]; roads: Road[]; mesh: THREE.Group } | null =
    null;
  private asking = 0;
  private covered = false; // the outlines reach every edge of the view, so the dots can go
  onStreets: (roads: Road[]) => void = () => {};
  private kind = "";
  private u = {
    uMix: { value: 1 },
    uRise: { value: 0 },
    uPale: { value: 0 }, // 1 while rings are on the map, so they stand out
    uNear: { value: 0 },
    uKm: { value: 5 },
    uDpr: { value: 1 },
  };

  constructor(scene: THREE.Scene) {
    scene.add(this.root);
  }

  set shown(on: boolean) {
    this.root.visible = on;
    this.dirty = true;
  }
  set quiet(on: boolean) {
    this.u.uPale.value = on ? 1 : 0;
    this.dirty = true;
  }
  get shown() {
    return this.root.visible;
  }

  // Everything turns to what this automation could do
  async show(kind: string) {
    this.kind = kind;
    const [sky, share] = await Promise.all([api.skyline(kind), api.bytes(`api/lit.bin?kind=${kind}`)]);
    if (this.kind !== kind) return;
    this.setColumns(sky);
    if (!this.dots) this.addDots(await api.bytes("api/buildings.bin"));
    if (this.kind !== kind) return;
    this.share = new Uint8Array(share);
    this.setShares();
    if (this.town) this.drawTown(this.town.box, this.town.list, this.town.roads);
  }

  // ---------- the country: a column for every square ----------

  private setColumns(sky: Skyline) {
    const n = sky.floor.length,
      now = Float32Array.from(sky.lit, (v, i) => (sky.floor[i] ? v / sky.floor[i] : 0));
    this.sky = sky;
    if (!this.columns) {
      const box = new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0);
      const mesh = new THREE.InstancedMesh(
        box,
        new THREE.ShaderMaterial({
          uniforms: { ...this.u, uLit: { value: LIT }, uPlain: { value: PLAIN } },
          vertexShader: /* glsl */ `
          attribute float was, now, tall; uniform float uMix, uRise; varying float vUp, vShare, vTall; varying vec3 vN;
          void main() {
            vShare = mix(was, now, smoothstep(0.0, 1.0, uMix));
            vUp = position.y; vN = normal; vTall = tall * uRise;
            vec4 p = instanceMatrix * vec4(position, 1.0);
            p.y = position.y * tall * uRise;
            gl_Position = projectionMatrix * viewMatrix * p;
          }`,
          fragmentShader: /* glsl */ `
          uniform vec3 uLit, uPlain; uniform float uPale; varying float vUp, vShare, vTall; varying vec3 vN;
          void main() {
            if (vTall < 0.05) discard;
            float shade = vN.y > 0.5 ? 1.0 : vN.x > 0.5 ? 0.74 : vN.z > 0.5 ? 0.87 : 0.7;
            vec3 c = vN.y > 0.5 ? mix(uPlain, uLit, vShare) : vUp <= vShare ? uLit : uPlain; // the top is the whole answer
            gl_FragColor = vec4(mix(c * shade, vec3(0.78, 0.86, 0.82), uPale * 0.62), 1.0);
            #include <colorspace_fragment>
          }`,
        }),
        n,
      );
      const m = new THREE.Matrix4(),
        tall = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        // Squares with little in them are thin, so the busy ones stand out
        const wide = sky.cell_km * clamp(0.24 + 0.1 * Math.sqrt(sky.floor[i]), 0.24, 0.78);
        mesh.setMatrixAt(i, m.makeScale(wide, 1, wide).setPosition(sky.at[2 * i], 0, -sky.at[2 * i + 1]));
        tall[i] = sky.floor[i] * TALL;
      }
      box.setAttribute("tall", new THREE.InstancedBufferAttribute(tall, 1));
      box.setAttribute("was", new THREE.InstancedBufferAttribute(new Float32Array(n), 1));
      box.setAttribute("now", new THREE.InstancedBufferAttribute(now, 1));
      mesh.frustumCulled = false;
      mesh.renderOrder = 10;
      this.root.add((this.columns = mesh));
    } else {
      const { was, now: is } = this.columns.geometry.attributes as Record<string, THREE.BufferAttribute>;
      const t = this.u.uMix.value;
      for (let i = 0; i < n; i++) was.array[i] = mix(was.array[i], is.array[i], t);
      (is.array as Float32Array).set(now);
      was.needsUpdate = is.needsUpdate = true;
    }
    this.u.uMix.value = calm() ? 1 : 0;
    this.dirty = true;
  }

  // ---------- closer: a dot for every building ----------

  private addDots(buf: ArrayBuffer) {
    const raw = new Float32Array(buf),
      n = raw.length / 3,
      at = new Float32Array(n * 3),
      size = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      at.set([raw[3 * i], 0, -raw[3 * i + 1]], 3 * i);
      size[i] = raw[3 * i + 2];
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(at, 3));
    geo.setAttribute("size", new THREE.BufferAttribute(size, 1));
    geo.setAttribute("share", new THREE.BufferAttribute(new Float32Array(n), 1));
    const mesh = new THREE.Points(
      geo,
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        uniforms: { ...this.u, uLit: { value: LIT }, uPlain: { value: new THREE.Color("#8fa399") } },
        vertexShader: /* glsl */ `
        attribute float size, share; uniform float uNear, uKm, uDpr; varying float vShare, vPx;
        void main() {
          vShare = share;
          gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0);
          // As big as the building really is, but never too small to see
          float real = sqrt(size * 92.9) / 1000.0 / uKm;
          vPx = clamp(real, 3.0 + 0.9 * log2(size / 50.0 + 1.0), 26.0) * uDpr;
          gl_PointSize = vPx + 1.0;
          if (uNear < 0.01) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
        }`,
        // A little pie: green for the share of its floor that could run
        fragmentShader: /* glsl */ `
        uniform vec3 uLit, uPlain; uniform float uNear, uPale; varying float vShare, vPx;
        void main() {
          vec2 p = gl_PointCoord - 0.5;
          float d = length(p) * (vPx + 1.0), r = vPx * 0.5, turn = fract(atan(p.x, -p.y) / 6.28318);
          float on = vPx < 9.0 ? smoothstep(0.35, 0.75, vShare) : step(turn, vShare);
          vec3 c = mix(uPlain, uLit, on);
          gl_FragColor = vec4(c, (1.0 - smoothstep(r - 0.7, r + 0.3, d)) * uNear * (0.92 - 0.6 * uPale));
          if (gl_FragColor.a < 0.02) discard;
          #include <colorspace_fragment>
        }`,
      }),
    );
    mesh.frustumCulled = false;
    mesh.renderOrder = 9;
    this.root.add(mesh);
    this.dots = { at, geo, mesh, n };
  }

  private setShares() {
    if (!this.dots || !this.share || this.share.length !== this.dots.n) return;
    const a = this.dots.geo.getAttribute("share") as THREE.BufferAttribute;
    for (let i = 0; i < this.share.length; i++) a.array[i] = this.share[i] / 255;
    a.needsUpdate = true;
    this.dirty = true;
  }

  // ---------- down in it: the buildings themselves ----------

  // Asks for the outlines around a spot, given as degrees west, south, east and north
  async visit(box: [number, number, number, number]) {
    const [w, s, e, n] = box,
      t = this.town?.box;
    if (t && w >= t[0] && s >= t[1] && e <= t[2] && n <= t[3]) return;
    const mine = ++this.asking,
      dx = (e - w) * 0.35,
      dy = (n - s) * 0.35,
      wide = [w - dx, s - dy, e + dx, n + dy];
    const [list, streets] = await Promise.all([
      api.outlines(wide[0], wide[1], wide[2], wide[3]).catch(() => null),
      api.streets(wide[0], wide[1], wide[2], wide[3]).catch(() => []),
    ]);
    if (!list || mine !== this.asking) return;
    const roads = streets.map((s) => ({
      ...s,
      path: s.path.map(([lon, lat]): [number, number] => {
        const { x, y } = project(lon, lat);
        return [x, -y];
      }),
    }));
    this.drawTown(
      wide,
      list.map((b) => {
        const ring: number[] = [];
        for (let i = 0; i < b.at.length; i += 2) {
          const { x, y } = project(b.at[i], b.at[i + 1]);
          ring.push(x, -y);
        }
        return { ...b, ring };
      }),
      roads,
    );
    this.onStreets(roads);
  }

  private drawTown(box: number[], list: (Outline & { ring: number[] })[], roads: Road[]) {
    if (this.town) {
      this.root.remove(this.town.mesh);
      this.town.mesh.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose();
        (m.material as THREE.Material | undefined)?.dispose();
      });
    }
    const at: number[] = [],
      color: number[] = [],
      edge: number[] = [],
      c = new THREE.Color();
    const put = (x: number, y: number, z: number, k: number) => (
      at.push(x, y, z),
      color.push(c.r * k, c.g * k, c.b * k)
    );
    for (const b of list) {
      const n = b.ring.length / 2,
        up = ((b.height ?? 9.8) * RAISE) / 1000,
        pts = Array.from({ length: n }, (_, i) => new THREE.Vector2(b.ring[2 * i], b.ring[2 * i + 1]));
      c.copy(PLAIN).lerp(LIT, this.share ? this.share[b.id] / 255 : 0);
      for (const f of THREE.ShapeUtils.triangulateShape(pts, [])) for (const i of f) put(pts[i].x, up, pts[i].y, 1);
      pts.forEach((p, i) => {
        const q = pts[(i + 1) % n],
          k = Math.abs(q.y - p.y) > Math.abs(q.x - p.x) ? 0.72 : 0.84;
        for (const [v, y] of [
          [p, 0],
          [q, 0],
          [q, up],
          [p, 0],
          [q, up],
          [p, up],
        ] as [THREE.Vector2, number][])
          put(v.x, y, v.y, k);
        edge.push(p.x, up, p.y, q.x, up, q.y);
      });
    }
    const geo = new THREE.BufferGeometry(),
      lines = new THREE.BufferGeometry(),
      mesh = new THREE.Group();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
    geo.setAttribute("color", new THREE.Float32BufferAttribute(color, 3));
    lines.setAttribute("position", new THREE.Float32BufferAttribute(edge, 3));
    const solid = new THREE.Mesh(
        geo,
        new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, transparent: true }),
      ),
      rim = new THREE.LineSegments(
        lines,
        new THREE.LineBasicMaterial({ color: "#ffffff", transparent: true, opacity: 0.8 }),
      );
    const paving = new THREE.Mesh(
      strips(roads, 0, 0.001),
      new THREE.MeshBasicMaterial({ color: "#c4d6cc", side: THREE.DoubleSide, depthWrite: false }),
    );
    paving.renderOrder = 1;
    paving.frustumCulled = false;
    mesh.add(paving);
    solid.renderOrder = 11;
    rim.renderOrder = 12;
    solid.frustumCulled = rim.frustumCulled = false;
    mesh.add(solid, rim);
    this.root.add(mesh);
    this.town = { box, list, roads, mesh };
    this.dirty = true;
  }

  // ---------- pointing at it ----------

  // Where the buildings are, for a click that missed them: a busy square of the country, or just the next building
  closest(p: THREE.Vector3, across: number): { x: number; z: number } | null {
    const { sky, dots } = this;
    let best: { x: number; z: number } | null = null,
      least = Infinity;
    if (across > 860 && sky) {
      const far = sky.floor.map((_, i) => Math.hypot(sky.at[2 * i] - p.x, -sky.at[2 * i + 1] - p.z)),
        next = Math.max(150, Math.min(...far)); // a busy square wins, but only over others about as close
      far.forEach((km, i) => {
        const pull = km / Math.sqrt(sky.floor[i] + 0.1);
        if (km <= next && pull < least) [best, least] = [{ x: sky.at[2 * i], z: -sky.at[2 * i + 1] }, pull];
      });
    } else if (dots)
      for (let i = 0; i < dots.n; i++) {
        const [x, z] = [dots.at[3 * i], dots.at[3 * i + 2]],
          far = Math.hypot(x - p.x, z - p.z);
        if (far < least) [best, least] = [{ x, z }, far];
      }
    return best;
  }

  pick(ray: THREE.Ray, ground: THREE.Vector3 | null, across: number): Hit | null {
    if (!this.root.visible) return null;
    if (this.town && this.covered && ground && across < 16) {
      const b = this.under(ray, ground, 11 * this.u.uKm.value);
      if (!b) return null;
      const { x, y } = project(b.lon, b.lat);
      return {
        at: new THREE.Vector3(x, 0, -y),
        title: b.name,
        detail: `${count(b.sqft)} sq ft, ${this.says(b.id)}`,
        go: { lon: b.lon, lat: b.lat },
        x,
        z: -y,
      };
    }
    if (across < 260 && this.dots && ground) {
      let best = -1,
        close = 11 * this.u.uKm.value;
      for (let i = 0; i < this.dots.n; i++) {
        const dx = Math.abs(this.dots.at[3 * i] - ground.x);
        if (dx > close) continue;
        const d = Math.hypot(dx, this.dots.at[3 * i + 2] - ground.z);
        if (d < close) [best, close] = [i, d];
      }
      if (best < 0) return null;
      const x = this.dots.at[3 * best],
        z = this.dots.at[3 * best + 2],
        size = (this.dots.geo.getAttribute("size") as THREE.BufferAttribute).array[best];
      return {
        at: new THREE.Vector3(x, 0, z),
        title: `${count(size * 1000)} sq ft`,
        detail: this.says(best),
        go: across < 60 ? unproject(x, -z) : null, // further up the dots are too close together to mean one
        x,
        z,
      };
    }
    const sky = this.sky;
    if (across < 860 || !sky) return null;
    // The first column the ray runs into
    let best = -1,
      close = Infinity;
    const o = ray.origin,
      d = ray.direction,
      half = sky.cell_km * 0.39;
    for (let i = 0; i < sky.floor.length; i++) {
      const x = sky.at[2 * i],
        z = -sky.at[2 * i + 1],
        t0 = (x - half - o.x) / d.x,
        t1 = (x + half - o.x) / d.x,
        s0 = (z - half - o.z) / d.z,
        s1 = (z + half - o.z) / d.z,
        h0 = (sky.floor[i] * TALL * this.u.uRise.value - o.y) / d.y,
        h1 = -o.y / d.y;
      const enter = Math.max(Math.min(t0, t1), Math.min(s0, s1), h0),
        leave = Math.min(Math.max(t0, t1), Math.max(s0, s1), h1);
      if (enter <= leave && enter < close) [best, close] = [i, enter];
    }
    if (best < 0) return null;
    const x = sky.at[2 * best],
      z = -sky.at[2 * best + 1],
      n = sky.count[best];
    return {
      at: new THREE.Vector3(x, sky.floor[best] * TALL * this.u.uRise.value, z),
      title: `${count(n)} ${n === 1 ? "building" : "buildings"}, ${sky.floor[best] < 10 ? sky.floor[best].toFixed(1) : Math.round(sky.floor[best])} million sq ft`,
      detail: `${percent(sky.lit[best] / sky.floor[best])} of the floor could run`,
      go: null,
      x,
      z,
    };
  }

  // The building the ray runs into. It meets a roof before it meets the ground, and the first roof is the one in front.
  // With neither, the closest one the pointer nearly touches
  private under(ray: THREE.Ray, ground: THREE.Vector3, reach: number) {
    const { origin: o, direction: d } = ray,
      list = this.town!.list;
    let best: (typeof list)[number] | undefined,
      top = 0;
    for (const b of list) {
      const up = ((b.height ?? 9.8) * RAISE) / 1000,
        t = (up - o.y) / d.y;
      if (up > top && inside(b.ring, o.x + d.x * t, o.z + d.z * t)) [best, top] = [b, up];
    }
    best ??= list.find((b) => inside(b.ring, ground.x, ground.z));
    if (best) return best;
    for (const b of list) {
      const far = edge(b.ring, ground.x, ground.z);
      if (far < reach) [best, reach] = [b, far];
    }
    return best;
  }

  private says(id: number) {
    return this.share ? `${percent(this.share[id] / 255)} of the floor could run` : "";
  }

  // ---------- every frame ----------

  step(dt: number, across: number, km: number, dpr: number, view: number[] | null) {
    const u = this.u,
      t = this.town?.box;
    this.covered = !!t && !!view && view[0] >= t[0] && view[1] >= t[1] && view[2] <= t[2] && view[3] <= t[3];
    u.uKm.value = km;
    u.uDpr.value = dpr;
    u.uNear.value = clamp((860 - across) / 260) * (this.covered ? clamp((across - 9) / 6) : 1); // outlines take over
    // The columns grow in at the start, and sink away as the dots come out
    const want = clamp((across - 780) / 420),
      was = u.uRise.value;
    u.uRise.value = calm() ? want : mix(want, was, Math.exp(-dt * 3.2));
    u.uRise.value = Math.min(u.uRise.value, clamp((across - 250) / 700)); // or a fast dive would fly into one
    if (Math.abs(u.uRise.value - want) < 0.002) u.uRise.value = want;
    if (this.columns) this.columns.visible = u.uRise.value > 0.004;
    if (this.town) this.town.mesh.visible = across < 24;
    let busy = this.dirty || u.uRise.value !== was;
    if (u.uMix.value < 1) {
      u.uMix.value = Math.min(1, u.uMix.value + dt / 0.7);
      busy = true;
    }
    this.dirty = false;
    return busy && this.root.visible;
  }
}

function inside(ring: number[], x: number, z: number) {
  let on = false;
  for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
    const [ax, az, bx, bz] = [ring[i], ring[i + 1], ring[j], ring[j + 1]];
    if (az > z !== bz > z && x < ((bx - ax) * (z - az)) / (bz - az) + ax) on = !on;
  }
  return on;
}

// How far a point is from the nearest wall
function edge(ring: number[], x: number, z: number) {
  let far = Infinity;
  for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
    const [ax, az, bx, bz] = [ring[i], ring[i + 1], ring[j], ring[j + 1]],
      long = (bx - ax) ** 2 + (bz - az) ** 2,
      t = long ? clamp(((x - ax) * (bx - ax) + (z - az) * (bz - az)) / long) : 0;
    far = Math.min(far, Math.hypot(ax + t * (bx - ax) - x, az + t * (bz - az) - z));
  }
  return far;
}
