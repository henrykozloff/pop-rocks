import * as THREE from "three";

// The pieces the blueprint is drawn with: see-through boxes with lit edges, tubes that carry power,
// and a floor of fine lines. All of them share one clock and one scan line that builds the drawing up.

export const shared = {
  uTime: { value: 0 },
  uScan: { value: 0 }, // meters: nothing above this height is drawn yet
  uFocus: { value: -1 }, // which system is picked out in the panel, or -1 for none
  uReach: { value: 1e6 }, // meters from the power room: the floor is lit this far and dark past it
  uLow: { value: -1 }, // where it would stop with half the amps, while the amps are only a guess
  uHigh: { value: -1 }, // and with twice as many
};

const DIM = /* glsl */ `
  uniform float uFocus;
  float focus(float system) { return uFocus < -0.5 ? 1.0 : abs(system - uFocus) < 0.5 ? 1.6 : 0.16; }
`;
// Lit inside the reach, dark outside it, and brightest right where the power runs out
const LIT = /* glsl */ `
  uniform float uReach;
  float lit(float far) {
    float in_ = 1.0 - smoothstep(uReach - 1.0, uReach + 1.0, far);
    float edge = exp(-abs(far - uReach) * 0.22) * step(0.5, uReach) * step(uReach, 1e5);
    return mix(0.13, 1.0, in_) + edge * 0.9;
  }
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
      varying vec3 vIn, vSize; varying float vY, vSystem, vFar;
      void main() {
        vIn = position; vSize = size; vSystem = system; vFar = far;
        vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0);
        vY = w.y;
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform float uFill, uEdge, uPx, uScan, uLevel;
      varying vec3 vIn, vSize; varying float vY, vSystem, vFar;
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
        gl_FragColor = vec4(uColor * (line * uEdge + uFill + scan * 0.35) * focus(vSystem) * lit(vFar), 1.0);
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
      attribute float bone; attribute vec4 spot; uniform float uTime; varying float vY, vNear, vFar; ${LIT}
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
        vec4 w = modelMatrix * vec4(p, 1.0);
        vY = w.y;
        gl_Position = projectionMatrix * viewMatrix * w;
        vNear = clamp(130.0 / gl_Position.w, 0.10, 0.9);
      }`,
      fragmentShader: /* glsl */ `uniform vec3 uColor; uniform float uScan, uSystem; varying float vY, vNear, vFar; ${DIM} ${LIT}
      void main() { if (vY > uScan) discard; gl_FragColor = vec4(uColor * vNear * focus(uSystem) * lit(vFar), 1.0); }`,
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
  };

  // `full` is the megawatts that would light it all the way up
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
        attribute float along, far; uniform float uPower, uWide, uReach; varying float vAlong, vY, vFar;
        void main() {
          vAlong = along; vFar = far;
          // Never thinner than a line on screen, however far away
          vec4 mid = modelViewMatrix * vec4(position - normal, 1.0);
          float r = max(uWide * (0.16 + 0.55 * sqrt(abs(uPower))), -mid.z * 0.0011 * (0.6 + 0.9 * sqrt(abs(uPower))));
          r *= mix(1.0, 0.4, smoothstep(uReach - 4.0, uReach + 1.0, far)); // a dead stretch is only a thin line
          vec4 w = modelMatrix * vec4(position - normal + normal * r, 1.0);
          vY = w.y;
          gl_Position = projectionMatrix * viewMatrix * w;
        }`,
        fragmentShader: /* glsl */ `
        uniform vec3 uColor; uniform float uPower, uPhase, uSystem, uGap, uScan, uReach; varying float vAlong, vY, vFar; ${DIM}
        void main() {
          if (vY > uScan) discard;
          float p = fract(vAlong / uGap - uPhase);
          p = uPower < 0.0 ? 1.0 - p : p;
          float head = pow(p, 5.0);
          float on = smoothstep(0.0, 0.04, abs(uPower)) * (1.0 - smoothstep(uReach - 4.0, uReach + 1.0, vFar));
          gl_FragColor = vec4(uColor * (mix(0.05, 0.13, on) + on * (0.22 + 1.5 * head)) * focus(uSystem), 1.0);
        }`,
      }),
    );
    this.mesh.frustumCulled = false;
  }

  color(hex: string) {
    this.u.uColor.value.set(hex);
  }

  // Megawatts now. Below zero it runs the other way.
  carry(mw: number, dt: number) {
    const p = Math.max(-1, Math.min(1, mw / this.full));
    this.u.uPower.value = p;
    this.u.uPhase.value +=
      dt * Math.sign(p) * (0.25 + 1.5 * Math.abs(p)) * (40 / this.u.uGap.value) * (Math.abs(p) > 0.002 ? 1 : 0);
  }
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

// The building's own floor. Power spreads across it from the power room, and past the front it is only hatched.
export function slab(outline: Corners, from: { x: number; z: number }, bay: number, color: string) {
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
      },
      vertexShader: /* glsl */ `varying vec2 vAt; void main() { vAt = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform vec2 uFrom; uniform float uReach, uLow, uHigh, uTime, uBay, uScan; varying vec2 vAt;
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
        float s = vAt.x + vAt.y, sw = fwidth(s);
        float hatch = (1.0 - smoothstep(0.0, sw * 1.2, abs(fract(s / 9.0) - 0.5) * 9.0)) * clamp(9.0 / sw / 6.0 - 0.3, 0.0, 1.0);
        // Slow rings run outward through the lit part, like the current feeling its way
        float ring = pow(1.0 - abs(fract(far / 70.0 - uTime * 0.12) - 0.5) * 2.0, 10.0);
        float front = step(uReach, 1e5) * (exp(-abs(far - uReach) / (w * 1.5 + 0.35)) + 0.22 * exp(-max(uReach - far, 0.0) / 9.0) * in_);
        gl_FragColor = vec4(uColor * (in_ * (0.045 + 0.10 * grid + 0.05 * ring) + (1.0 - in_) * 0.05 * hatch + front * 0.9)
          + vec3(0.72, 0.95, 0.84) * 0.5 * max(arc(far, uLow, w, turn), arc(far, uHigh, w, turn)), 1.0);
      }`,
    }),
  );
  mesh.rotation.x = Math.PI / 2; // its y runs along z
  mesh.position.y = 0.15;
  mesh.frustumCulled = false;
  return mesh;
}

// See-through walls that glow at the foot and fade out toward the top.
export function walls(outline: Corners, height: number, color: string, strength = 1) {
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
      uniforms: { ...shared, uColor: { value: new THREE.Color(color) }, uStrength: { value: strength } },
      vertexShader: /* glsl */ `attribute float up; varying float vUp, vY; void main() { vUp = up; vec4 w = modelMatrix * vec4(position, 1.0); vY = w.y; gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: /* glsl */ `uniform vec3 uColor; uniform float uScan, uStrength; varying float vUp, vY;
      void main() { if (vY > uScan) discard; gl_FragColor = vec4(uColor * uStrength * (0.012 + 0.075 * pow(1.0 - vUp, 2.2)), 1.0); }`,
    }),
  );
  mesh.frustumCulled = false;
  return mesh;
}
