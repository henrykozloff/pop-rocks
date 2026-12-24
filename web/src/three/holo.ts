import * as THREE from "three";

// The pieces the blueprint is drawn with: see-through boxes with lit edges, tubes that carry power,
// and a floor of fine lines. All of them share one clock and one scan line that builds the drawing up.

export const shared = {
  uTime: { value: 0 },
  uScan: { value: 0 }, // meters: nothing above this height is drawn yet
  uFocus: { value: -1 }, // which system is picked out in the panel, or -1 for none
  uSpan: { value: new THREE.Vector3() }, // the stage in hand, from x to x, and how far the rest has stepped back
  uReach: { value: 1e6 }, // meters from the power room: the floor is lit this far and dark past it
  uLow: { value: -1 }, // where it would stop with half the amps, while the amps are only a guess
  uHigh: { value: -1 }, // and with twice as many
  uOwn: { value: 1e6 }, // where its own service stops. Past it the floor runs on whatever is switched on
  uAdd: { value: new THREE.Color("#ffc04d") }, // and wears that one's color, the same as the bar in the panel
};

const DIM = /* glsl */ `
  uniform float uFocus;
  uniform vec3 uSpan;
  float focus(float system) { return uFocus < -0.5 ? 1.0 : abs(system - uFocus) < 0.5 ? 1.6 : 0.16; }
  float hand(float x) { return mix(1.0, x > uSpan.x && x < uSpan.y ? 1.2 : 0.3, uSpan.z); }
`;
// Light is power. Past the reach the drawing is still all there, only in pencil: a flat gray green that never glows
const LIT = /* glsl */ `
  uniform float uReach, uOwn;
  uniform vec3 uAdd;
  const vec3 PENCIL = vec3(0.105, 0.155, 0.138);
  vec3 worn(vec3 c, float far) { return mix(c, uAdd * 0.8, 0.85 * smoothstep(uOwn - 1.0, uOwn + 1.0, far)); }
  float powered(float far) { return 1.0 - smoothstep(uReach - 1.0, uReach + 1.0, far); }
  float nearly(float far) { return exp(-abs(far - uReach) * 0.3) * step(0.5, uReach) * step(uReach, 1e5); }
`;

export type Box = { x: number; y: number; z: number; w: number; h: number; d: number; system?: number; far?: number };

// Many boxes in one draw. `fill` is how solid the faces look, `edge` how bright the lines are.
export function boxes(list: Box[], color: string, { fill = 0.05, edge = 0.9, px = 1.1 } = {}) {
  const geo = new THREE.BoxGeometry(1, 1, 1);
  const system = new Float32Array(list.length),
    size = new Float32Array(list.length * 3),
    far = new Float32Array(list.length),
    m = new THREE.Matrix4();
  const mesh = new THREE.InstancedMesh(
    geo,
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: {
        ...shared,
        uColor: { value: new THREE.Color(color) },
        uFill: { value: fill },
        uEdge: { value: edge },
        uPx: { value: px },
        uLevel: { value: 1 },
      },
      vertexShader: /* glsl */ `
      attribute float system, far; attribute vec3 size;
      varying vec3 vIn, vSize; varying float vY, vSystem, vFar, vRim, vX;
      void main() {
        vIn = position; vSize = size; vSystem = system; vFar = far; vX = (instanceMatrix * vec4(position, 1.0)).x;
        vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0);
        vY = w.y;
        // Glass is clearest looked at straight on and brightest from the side
        vRim = 1.0 - abs(dot(normalize(cameraPosition - w.xyz), normalize(mat3(modelMatrix) * normal)));
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform float uFill, uEdge, uPx, uScan, uLevel;
      varying vec3 vIn, vSize; varying float vY, vSystem, vFar, vRim, vX;
      ${DIM} ${LIT}
      void main() {
        if (vY > uScan || vIn.y + 0.5 > uLevel) discard;
        // How far this point is from each pair of faces. On a face one is zero, so the middle one is the edge
        vec3 d = (0.5 - abs(vIn)) * vSize;
        float e = max(min(d.x, d.y), min(max(d.x, d.y), d.z));
        float w = max(fwidth(e), 1e-4) * uPx;
        float line = 1.0 - smoothstep(w * 0.5, w * 1.5, e);
        // Small boxes far away are all edge, so they fade before they burn out
        float side = max(min(vSize.x, vSize.z), min(vSize.y, max(vSize.x, vSize.z)));
        line *= clamp(side / w / 26.0, 0.10, 1.0);
        float scan = exp(-(uScan - vY) * 0.35) * 1.5;
        // The far side of a box is only a hint, so its near side is what you read
        float near = gl_FrontFacing ? 1.0 : 0.22, on = powered(vFar);
        // Held in range, because a face seen edge on can hand back wild numbers and one of them would white out the bloom
        float rim = clamp(vRim, 0.0, 1.0), up = clamp(vIn.y + 0.5, 0.0, 1.0);
        float glass = uFill * (0.35 + 1.5 * rim * rim + 1.3 * exp(-up * 3.5));
        vec3 light = worn(uColor, vFar) * (line * uEdge * 1.25 + glass + scan * 0.35) * (1.0 + 0.9 * nearly(vFar));
        gl_FragColor = vec4(mix(PENCIL * (line + scan * 0.35), light, on) * near * focus(vSystem) * (vSystem < -0.5 ? 1.0 : hand(vX)), 1.0);
      }`,
    }),
    list.length,
  );
  list.forEach((b, i) => {
    mesh.setMatrixAt(i, m.makeScale(b.w, b.h, b.d).setPosition(b.x, b.y + b.h / 2, b.z));
    system[i] = b.system ?? -2;
    far[i] = b.far ?? -1e6; // things that aren't on the floor are always lit
    size.set([b.w, b.h, b.d], 3 * i);
  });
  geo.setAttribute("system", new THREE.InstancedBufferAttribute(system, 1));
  geo.setAttribute("far", new THREE.InstancedBufferAttribute(far, 1));
  geo.setAttribute("size", new THREE.InstancedBufferAttribute(size, 3));
  mesh.frustumCulled = false;
  return mesh;
}

// Robot arms: a base and two bones that keep working, each a little out of step with the next.
export function arms(at: { x: number; z: number; far: number }[], system: number, color: string) {
  const bones = [
    [0, 1.1, 1.6],
    [1, 0.45, 3],
    [2, 0.35, 2.6],
  ]; // which one, width, length
  const pos: number[] = [],
    bone: number[] = [];
  for (const [b, w, h] of bones) {
    const e = new THREE.EdgesGeometry(new THREE.BoxGeometry(w, h, w).translate(0, h / 2, 0)).getAttribute("position");
    for (let i = 0; i < e.count; i++) {
      pos.push(e.getX(i), e.getY(i), e.getZ(i));
      bone.push(b);
    }
  }
  const geo = new THREE.InstancedBufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute("bone", new THREE.Float32BufferAttribute(bone, 1));
  const off: number[] = [];
  at.forEach(({ x, z, far }, i) => off.push(x - 1.5, z, i * 1.7, far, x + 1.5, z, i * 1.7 + 2.4, far));
  geo.setAttribute("spot", new THREE.InstancedBufferAttribute(new Float32Array(off), 4));
  geo.instanceCount = at.length * 2;
  const lines = new THREE.LineSegments(
    geo,
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: { ...shared, uColor: { value: new THREE.Color(color) }, uSystem: { value: system } },
      vertexShader: /* glsl */ `
      attribute float bone; attribute vec4 spot; uniform float uTime; varying float vY, vNear, vFar, vX; ${LIT}
      mat2 turn(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }
      void main() {
        vFar = spot.w;
        float t = (spot.w < uReach ? uTime * 0.9 : 0.0) + spot.z; // an arm with no power hangs still
        float hold = smoothstep(-0.5, 0.5, sin(t)) * 2.0 - 1.0;      // moves, waits, moves back
        float a = 0.25 + 0.35 * hold, b = 1.3 - 0.5 * sin(t * 1.3), yaw = 1.3 * hold;
        vec3 p = position;
        if (bone > 1.5) { p.xy = turn(-b) * p.xy; p.y += 3.0; }
        if (bone > 0.5) { p.xy = turn(-a) * p.xy; p.y += 1.6; p.xz = turn(yaw) * p.xz; }
        p += vec3(spot.x, 0.0, spot.y);
        vX = p.x;
        vec4 w = modelMatrix * vec4(p, 1.0);
        vY = w.y;
        gl_Position = projectionMatrix * viewMatrix * w;
        vNear = clamp(130.0 / gl_Position.w, 0.10, 0.9);
      }`,
      fragmentShader: /* glsl */ `uniform vec3 uColor; uniform float uScan, uSystem; varying float vY, vNear, vFar, vX; ${DIM} ${LIT}
      void main() { if (vY > uScan) discard; gl_FragColor = vec4(mix(PENCIL * 0.6, worn(uColor, vFar) * vNear, powered(vFar)) * focus(uSystem) * hand(vX), 1.0); }`,
    }),
  );
  lines.frustumCulled = false;
  return lines;
}

// A tube that carries power. Pulses run along it: the more megawatts, the faster, thicker and brighter.
export class Flow {
  mesh: THREE.Mesh;
  private u = {
    uColor: { value: new THREE.Color() },
    uPower: { value: 0 },
    uPhase: { value: 0 },
    uSystem: { value: -2 },
    uWide: { value: 1 },
    uGap: { value: 40 },
    uDim: { value: 1 },
  };

  // `full` is the megawatts that would light it all the way up. A line's cross section grows with what is in it
  constructor(
    path: THREE.Vector3[],
    color: string,
    private full: number,
    { system = -2, wide = 1, gap = 40, from = null as { x: number; z: number } | null } = {},
  ) {
    const curve = new THREE.CurvePath<THREE.Vector3>();
    for (let i = 1; i < path.length; i++) curve.add(new THREE.LineCurve3(path[i - 1], path[i]));
    const length = curve.getLength(),
      steps = Math.max(8, Math.min(400, Math.round(length / 4)));
    const geo = new THREE.TubeGeometry(curve, steps, 1, 6);
    const along = new Float32Array(geo.getAttribute("uv").count);
    for (let i = 0; i < along.length; i++) along[i] = geo.getAttribute("uv").getX(i) * length;
    geo.setAttribute("along", new THREE.BufferAttribute(along, 1));
    // A cable to machines goes dark where the power runs out, like the floor under it
    const at = geo.getAttribute("position"),
      far = new Float32Array(at.count).fill(-1e6);
    if (from) for (let i = 0; i < far.length; i++) far[i] = Math.hypot(at.getX(i) - from.x, at.getZ(i) - from.z);
    geo.setAttribute("far", new THREE.BufferAttribute(far, 1));
    this.u.uColor.value.set(color);
    this.u.uSystem.value = system;
    this.u.uWide.value = wide;
    this.u.uGap.value = gap;
    this.mesh = new THREE.Mesh(
      geo,
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: { ...shared, ...this.u },
        vertexShader: /* glsl */ `
        attribute float along, far; uniform float uPower, uWide; ${LIT} varying float vAlong, vY, vFar;
        void main() {
          vAlong = along; vFar = far;
          // Never thinner than a line on screen, however far away
          vec4 mid = modelViewMatrix * vec4(position - normal, 1.0);
          float r = max(uWide * (0.16 + 0.55 * sqrt(abs(uPower))), -mid.z * 0.00086 * (0.6 + 0.9 * sqrt(abs(uPower))));
          r *= mix(1.0, 0.4, smoothstep(uReach - 4.0, uReach + 1.0, far)); // a dead stretch is only a thin line
          vec4 w = modelMatrix * vec4(position - normal + normal * r, 1.0);
          vY = w.y;
          gl_Position = projectionMatrix * viewMatrix * w;
        }`,
        fragmentShader: /* glsl */ `
        uniform vec3 uColor; uniform float uPower, uPhase, uSystem, uGap, uDim, uScan; varying float vAlong, vY, vFar; ${DIM} ${LIT}
        void main() {
          if (vY > uScan) discard;
          float p = fract(vAlong / uGap - uPhase);
          p = uPower < 0.0 ? 1.0 - p : p;
          float head = pow(p, 5.0);
          float on = smoothstep(0.0, 0.04, abs(uPower)) * powered(vFar);
          gl_FragColor = vec4(mix(PENCIL, worn(uColor, vFar) * (0.35 + 1.5 * head), on) * focus(uSystem) * uDim, 1.0);
        }`,
      }),
    );
    this.mesh.frustumCulled = false;
  }

  color(hex: string) {
    this.u.uColor.value.set(hex);
  }

  dim(k: number) {
    this.u.uDim.value = k;
  }

  system(k: number) {
    this.u.uSystem.value = k;
  }

  // Megawatts now. Below zero it runs the other way.
  carry(mw: number, dt: number) {
    const p = Math.max(-1, Math.min(1, mw / this.full));
    this.u.uPower.value = p;
    this.u.uPhase.value +=
      dt * Math.sign(p) * (0.25 + 1.5 * Math.abs(p)) * (40 / this.u.uGap.value) * (Math.abs(p) > 0.002 ? 1 : 0);
  }
}

// The meter, the way a wiring diagram draws one: a ring on the wire. All the way round is the most the service can
// carry, with a tick at every quarter, and the lit part is what passes through it now. Power going back out runs the
// other way round. The wire is hidden behind it, so the ring is always clean.
export function meter(radius: number) {
  const u = { uUsed: { value: 0 }, uColor: { value: new THREE.Color() } };
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(2.4, 2.4).rotateX(-Math.PI / 2),
    new THREE.ShaderMaterial({
      transparent: true,
      premultipliedAlpha: true, // so one draw can both hide the wire and glow
      depthWrite: false,
      side: THREE.DoubleSide,
      uniforms: { ...shared, ...u },
      vertexShader: /* glsl */ `varying vec2 vAt; varying float vY; void main() { vAt = vec2(position.x, -position.z); vec4 w = modelMatrix * vec4(position, 1.0); vY = w.y; gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform float uUsed, uScan; varying vec2 vAt; varying float vY; ${DIM}
      const float ROUND = 6.2831853;
      void main() {
        if (vY > uScan) discard;
        float r = length(vAt), w = fwidth(r), turn = fract(atan(vAt.x, vAt.y) / ROUND); // 0 toward the street
        float way = uUsed < 0.0 ? 1.0 - turn : turn, tw = w / max(r, 0.2) / ROUND;
        float used = 1.0 - smoothstep(abs(uUsed) - tw, abs(uUsed) + tw, way);
        used *= smoothstep(0.004, 0.004 + tw, way); // a gap at the start, so a full ring still shows where it began
        float track = smoothstep(0.62 - w, 0.62, r) * (1.0 - smoothstep(0.92, 0.92 + w, r));
        float rim = 1.0 - smoothstep(w * 0.4, w * 1.4, min(abs(r - 1.0), abs(r - 0.54)));
        float quarter = abs(fract(turn * 4.0 + 0.5) - 0.5) / 4.0 * ROUND * r;
        float tick = (1.0 - smoothstep(w * 0.5, w * 1.5, quarter)) * step(1.0, r) * step(r, 1.17);
        vec3 lit = uColor * track * (0.07 + 0.68 * used) + vec3(0.35, 0.69, 0.53) * max(rim * 0.75, tick * 0.8);
        gl_FragColor = vec4(lit * focus(-2.0), 0.92 * (1.0 - smoothstep(1.0, 1.0 + w, r)));
      }`,
    }),
  );
  mesh.scale.set(radius, 1, radius);
  mesh.renderOrder = 2; // over the wire it stands on
  mesh.frustumCulled = false;
  return { mesh, set: (used: number, color: string) => ((u.uUsed.value = used), u.uColor.value.set(color)) };
}

// Fine lines every bay and every hundred meters, fading out toward the edge.
export function floor(size: number, bay: number, color: string) {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(size, size),
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      uniforms: { uColor: { value: new THREE.Color(color) }, uBay: { value: bay }, uSize: { value: size } },
      vertexShader: /* glsl */ `varying vec2 vAt; void main() { vAt = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform float uBay, uSize; varying vec2 vAt;
      float grid(float step) {
        vec2 g = abs(fract(vAt / step - 0.5) - 0.5) * step, w = fwidth(vAt);
        vec2 l = 1.0 - smoothstep(vec2(0.0), w * 1.2, g);
        return max(l.x, l.y) * clamp(step / max(w.x, w.y) / 9.0 - 0.4, 0.0, 1.0);
      }
      void main() {
        float r = length(vAt) / (uSize * 0.5);
        gl_FragColor = vec4(uColor * (grid(uBay) * 0.026 + grid(uBay * 10.0) * 0.05) * pow(max(0.0, 1.0 - r), 1.4), 1.0);
      }`,
    }),
  );
  mesh.rotation.x = -Math.PI / 2;
  return mesh;
}

// The roof as a field of solar panels that lights up with the sun.
export function roof(length: number, width: number, share: number, color: string, outline?: Corners) {
  const u = { uSun: { value: 0 }, uOn: { value: 1 } };
  const mesh = new THREE.Mesh(
    outline ? flat(outline) : new THREE.PlaneGeometry(length, width),
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      uniforms: {
        ...shared,
        ...u,
        uColor: { value: new THREE.Color(color) },
        uBox: { value: new THREE.Vector2(length, width) },
        uShare: { value: share },
        uRim: { value: outline ? 0 : 1 }, // a real outline gets its edge drawn as a line instead
      },
      vertexShader: /* glsl */ `varying vec2 vAt; varying float vY; void main() { vAt = position.xy; vec4 w = modelMatrix * vec4(position, 1.0); vY = w.y; gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform vec2 uBox; uniform float uSun, uOn, uShare, uRim, uScan, uTime; varying vec2 vAt; varying float vY; ${DIM}
      float box(vec2 p, vec2 cell, vec2 gap) {
        vec2 q = abs(fract(p / cell) - 0.5) * cell, w = fwidth(p) * 0.8 + 0.001;
        vec2 e = smoothstep(cell * 0.5 - gap + w, cell * 0.5 - gap - w, q);
        return e.x * e.y;
      }
      void main() {
        if (vY > uScan) discard;
        // Blocks of panels with walkways between them, covering the share of the roof that can hold them
        float k = sqrt(uShare);
        vec2 block = vec2(26.0, 17.0);
        float inBlock = box(vAt + uBox * 0.5, block, block * (1.0 - k) * 0.5);
        float panel = box(vAt, vec2(2.1, 4.2), vec2(0.16));
        float fine = clamp(2.1 / max(fwidth(vAt.x), 1e-4) / 6.0 - 0.3, 0.0, 1.0);
        float body = inBlock * mix(0.82, panel, fine);
        vec2 edge = uBox * 0.5 - abs(vAt);
        float rim = 1.0 - smoothstep(0.0, fwidth(edge.x) + fwidth(edge.y) + 0.2, min(edge.x, edge.y));
        float shimmer = 0.85 + 0.15 * sin(vAt.x * 0.05 + vAt.y * 0.03 - uTime * 1.4);
        gl_FragColor = vec4(uColor * (body * uOn * (0.02 + 0.20 * uSun * shimmer) + uRim * rim * mix(0.25, 0.8, uOn)), 1.0);
      }`,
    }),
  );
  mesh.rotation.x = outline ? Math.PI / 2 : -Math.PI / 2;
  return { mesh, set: (sun: number, on: number) => ((u.uSun.value = sun), (u.uOn.value = on)) };
}

// Little carts that drive the aisles, each a bright head with a short tail. They stay where the power reaches.
export type Lane = { x: number; z0: number; z1: number; far0: number; far1: number };
export function carts(lanes: Lane[], color: string) {
  const at: number[] = [],
    lane: number[] = [],
    far: number[] = [];
  lanes.forEach((l, i) => {
    for (const tail of [0, 1]) {
      at.push(l.x, tail, (i * 0.618) % 1);
      lane.push(l.z0, l.z1);
      far.push(l.far0, l.far1);
    }
  });
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(at, 3)); // x, whether it is the tail, and its luck
  geo.setAttribute("lane", new THREE.Float32BufferAttribute(lane, 2));
  geo.setAttribute("far", new THREE.Float32BufferAttribute(far, 2));
  const mesh = new THREE.LineSegments(
    geo,
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: { ...shared, uColor: { value: new THREE.Color(color) } },
      vertexShader: /* glsl */ `
      attribute vec2 lane, far; uniform float uTime, uReach; varying float vOn, vTail, vY;
      void main() {
        float length_ = max(lane.y - lane.x, 1.0), luck = position.z;
        float t = uTime * (2.2 + 1.4 * luck) / length_ + luck * 7.0;
        float there = abs(fract(t) * 2.0 - 1.0), way = fract(t) < 0.5 ? -1.0 : 1.0;
        float k = smoothstep(0.03, 0.97, there);
        float z = mix(lane.x, lane.y, k) - way * position.y * min(7.0, length_ * 0.2) * smoothstep(0.0, 0.12, min(k, 1.0 - k));
        vOn = 1.0 - smoothstep(uReach - 3.0, uReach, mix(far.x, far.y, k));
        vTail = position.y;
        vec4 w = modelMatrix * vec4(position.x, 0.9, z, 1.0);
        vY = w.y;
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
      fragmentShader: /* glsl */ `uniform vec3 uColor; uniform float uScan; varying float vOn, vTail, vY;
      void main() { if (vY > uScan) discard; gl_FragColor = vec4(uColor * vOn * pow(1.0 - vTail, 1.6) * 1.9, 1.0); }`,
    }),
  );
  mesh.frustumCulled = false;
  return mesh;
}

type Corners = [number, number][];
const flat = (outline: Corners) =>
  new THREE.ShapeGeometry(new THREE.Shape(outline.map(([x, z]) => new THREE.Vector2(x, z))));

// The building's own floor. A dark, polished slab: each run of cable lights the floor under it by the power it carries
// now, and past the reach the same floor is there in pencil, hatched the way a drawing marks what is not in use.
export const RUNS = 8;
export function slab(outline: Corners, from: { x: number; z: number }, bay: number, high: number, color: string) {
  const runs = Array.from({ length: RUNS }, () => new THREE.Vector4()), // x, z to x, z
    load = new Array<number>(RUNS).fill(0); // 0 to 1
  const mesh = new THREE.Mesh(
    flat(outline),
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: {
        ...shared,
        uColor: { value: new THREE.Color(color) },
        uFrom: { value: new THREE.Vector2(from.x, from.z) },
        uBay: { value: bay },
        uRuns: { value: runs },
        uLoad: { value: load },
      },
      vertexShader: /* glsl */ `varying vec2 vAt, vBack; void main() {
        vAt = position.xy;
        // Where a sight line that bounces off the floor here has got to by the height of the cables
        vec3 eye = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz;
        vBack = position.xy + (position.xy - eye.xy) / max(abs(eye.z), 1.0) * ${high.toFixed(1)};
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform vec2 uFrom; uniform vec4 uRuns[${RUNS}]; uniform float uLoad[${RUNS}];
      uniform float uLow, uHigh, uBay, uScan; varying vec2 vAt, vBack; ${DIM} ${LIT}
      float away(vec2 p, vec4 run) {
        vec2 a = p - run.xy, b = run.zw - run.xy;
        return length(a - b * clamp(dot(a, b) / max(dot(b, b), 1e-3), 0.0, 1.0));
      }
      // A thin dashed arc at one distance from the power room
      float arc(float far, float at, float w, float turn) {
        float dash = smoothstep(0.0, 0.08, 0.5 - abs(fract(turn * at / 9.0) - 0.5) - 0.2);
        return step(0.0, at) * (1.0 - smoothstep(w * 0.7, w * 1.7, abs(far - at))) * dash;
      }
      void main() {
        if (uScan < 0.5) discard;
        float far = length(vAt - uFrom), w = max(fwidth(far), 0.05), turn = atan(vAt.y - uFrom.y, vAt.x - uFrom.x);
        float in_ = 1.0 - smoothstep(uReach - w, uReach + w, far);
        vec2 g = abs(fract(vAt / uBay - 0.5) - 0.5) * uBay, gw = fwidth(vAt);
        vec2 l = 1.0 - smoothstep(vec2(0.0), gw * 1.3, g);
        float grid = max(l.x, l.y) * clamp(uBay / max(gw.x, gw.y) / 9.0 - 0.4, 0.0, 1.0);
        // The hatch doubles its spacing as it gets small on screen, so it never turns to mush or drops out
        float s = vAt.x + vAt.y, sw = fwidth(s), gap = 3.0 * exp2(ceil(log2(max(sw * 7.0 / 3.0, 1.0))));
        float hatch = 1.0 - smoothstep(sw * 0.4, sw * 1.5, abs(fract(s / gap) - 0.5) * gap);
        float pool = 0.0;
        for (int i = 0; i < ${RUNS}; i++) {
          float under = away(vAt, uRuns[i]), shine = away(vBack, uRuns[i]);
          pool += uLoad[i] * (1.0 / (1.0 + under * under / 60.0) + 0.6 * exp(-shine * shine / 20.0));
        }
        float front = step(uReach, 1e5) * (exp(-abs(far - uReach) / (w * 1.2 + 0.25)) + 0.16 * exp(-max(uReach - far, 0.0) / 7.0) * in_);
        // Where it stopped before the roof, the battery or the new service came on
        float was = step(uOwn + 1.0, uReach) * step(0.5, uOwn) * exp(-abs(far - uOwn) / (w * 1.2 + 0.2));
        vec3 own = worn(uColor, far), light = own * (0.028 + 0.075 * grid + 0.30 * pool), pencil = PENCIL * (0.12 + 0.40 * grid + 0.30 * hatch);
        gl_FragColor = vec4(mix(pencil, light, in_) + own * front * 0.9 + uColor * was * 0.45
          + vec3(0.72, 0.95, 0.84) * 0.5 * max(arc(far, uLow, w, turn), arc(far, uHigh, w, turn)), 1.0);
        float side = min(abs(vAt.x - uSpan.x), abs(vAt.x - uSpan.y)), sidew = fwidth(vAt.x);
        gl_FragColor.rgb = gl_FragColor.rgb * mix(1.0, hand(vAt.x), 0.8) + vec3(0.26, 0.40, 0.34) * uSpan.z * (1.0 - smoothstep(sidew * 0.6, sidew * 1.6, side));
      }`,
    }),
  );
  mesh.rotation.x = Math.PI / 2; // its y runs along z
  mesh.position.y = 0.15;
  mesh.frustumCulled = false;
  return { mesh, runs, load };
}

// Where the light stops it stands up as a thin sheet, so the edge reads from any side and not only from above.
export function curtain(outline: Corners, from: { x: number; z: number }, height: number, color: string) {
  const N = 360,
    geo = new THREE.CylinderGeometry(1, 1, height, N, 1, true).translate(0, height / 2, 0),
    on = new THREE.BufferAttribute(new Float32Array(2 * (N + 1)), 1);
  geo.setAttribute("on", on);
  const mesh = new THREE.Mesh(
    geo,
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: { ...shared, uColor: { value: new THREE.Color(color) } },
      vertexShader: /* glsl */ `attribute float on; uniform float uReach; varying float vOn, vUp, vY; void main() {
        vOn = on; vUp = uv.y;
        vec4 w = modelMatrix * vec4(position.x * uReach, position.y, position.z * uReach, 1.0);
        vY = w.y; gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: /* glsl */ `uniform vec3 uColor; uniform float uScan; varying float vOn, vUp, vY; ${LIT}
      void main() { if (vY > uScan) discard; gl_FragColor = vec4(worn(uColor, uReach) * vOn * 0.34 * pow(clamp(1.0 - vUp, 0.0, 1.0), 1.8), 1.0); }`,
    }),
  );
  mesh.position.set(from.x, 0, from.z);
  mesh.frustumCulled = false;
  let was = -1;
  const inside = (x: number, z: number) => {
    let odd = false;
    outline.forEach(([ax, az], i) => {
      const [bx, bz] = outline[(i + 1) % outline.length];
      if (az > z !== bz > z && x < ((bx - ax) * (z - az)) / (bz - az) + ax) odd = !odd;
    });
    return odd ? 1 : 0;
  };
  // Only the part of the circle that is inside the walls
  const cut = () => {
    const r = shared.uReach.value;
    mesh.visible = r > 1 && r < 1e5;
    if (r === was || !mesh.visible) return;
    was = r;
    const at = geo.getAttribute("position");
    for (let i = 0; i <= N; i++)
      on.array[i] = on.array[i + N + 1] = inside(from.x + at.getX(i) * r, from.z + at.getZ(i) * r);
    on.needsUpdate = true;
  };
  return { mesh, cut };
}

// See-through walls that glow at the foot and fade out toward the top.
export function walls(outline: Corners, height: number, color: string, from: { x: number; z: number }) {
  const at: number[] = [],
    up: number[] = [];
  outline.forEach(([x, z], i) => {
    const [a, b] = outline[(i + 1) % outline.length];
    at.push(x, 0, z, a, 0, b, a, height, b, x, 0, z, a, height, b, x, height, z);
    up.push(0, 0, 1, 0, 1, 1);
  });
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  geo.setAttribute("up", new THREE.Float32BufferAttribute(up, 1));
  const mesh = new THREE.Mesh(
    geo,
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: {
        ...shared,
        uColor: { value: new THREE.Color(color) },
        uFrom: { value: new THREE.Vector2(from.x, from.z) },
      },
      vertexShader: /* glsl */ `attribute float up; varying vec2 vAt; varying float vUp, vY; void main() { vUp = up; vAt = position.xz; vec4 w = modelMatrix * vec4(position, 1.0); vY = w.y; gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: /* glsl */ `uniform vec3 uColor; uniform vec2 uFrom; uniform float uScan; varying vec2 vAt; varying float vUp, vY; ${LIT}
      void main() {
        if (vY > uScan) discard;
        float foot = pow(clamp(1.0 - vUp, 0.0, 1.0), 2.2);
        gl_FragColor = vec4(mix(PENCIL * 0.05, worn(uColor, distance(vAt, uFrom)) * (0.012 + 0.085 * foot), powered(distance(vAt, uFrom))), 1.0);
      }`,
    }),
  );
  mesh.frustumCulled = false;
  return mesh;
}

// Lets a wide line go from light to pencil where the power runs out
export function reaching(material: THREE.ShaderMaterial, from: { x: number; z: number }) {
  material.uniforms.uFrom = { value: new THREE.Vector2(from.x, from.z) };
  for (const name of ["uReach", "uOwn", "uAdd"] as const) material.uniforms[name] = shared[name];
  material.vertexShader = material.vertexShader.replace(
    "void main() {",
    "varying vec2 vPlace; void main() { vPlace = (position.y < 0.5 ? instanceStart : instanceEnd).xz;",
  );
  material.fragmentShader = material.fragmentShader
    .replace("void main() {", `varying vec2 vPlace; uniform vec2 uFrom; ${LIT} void main() {`)
    .replace(
      "gl_FragColor = vec4( diffuseColor.rgb, alpha );",
      "gl_FragColor = vec4(mix(PENCIL * 1.5, worn(diffuseColor.rgb, distance(vPlace, uFrom)), powered(distance(vPlace, uFrom))), alpha);",
    );
}
