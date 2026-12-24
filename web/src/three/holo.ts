import * as THREE from "three";

// The pieces the blueprint is drawn with: see-through boxes with lit edges, tubes that carry power,
// and a floor of fine lines. All of them share one clock and one scan line that builds the drawing up.

export const shared = {
  uTime: { value: 0 },
  uScan: { value: 0 }, // meters: nothing above this height is drawn yet
  uFocus: { value: -1 }, // which system is picked out in the panel, or -1 for none
};

const DIM = /* glsl */ `
  uniform float uFocus;
  float focus(float system) { return uFocus < -0.5 ? 1.0 : abs(system - uFocus) < 0.5 ? 1.6 : 0.16; }
`;

export type Box = { x: number; y: number; z: number; w: number; h: number; d: number; system?: number };

// Many boxes in one draw. `fill` is how solid the faces look, `edge` how bright the lines are.
export function boxes(list: Box[], color: string, { fill = 0.05, edge = 0.9, px = 1.1 } = {}) {
  const geo = new THREE.BoxGeometry(1, 1, 1);
  const system = new Float32Array(list.length),
    size = new Float32Array(list.length * 3),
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
      attribute float system; attribute vec3 size;
      varying vec3 vIn, vSize; varying float vY, vSystem;
      void main() {
        vIn = position; vSize = size; vSystem = system;
        vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0);
        vY = w.y;
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform float uFill, uEdge, uPx, uScan, uLevel;
      varying vec3 vIn, vSize; varying float vY, vSystem;
      ${DIM}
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
        gl_FragColor = vec4(uColor * (line * uEdge + uFill + scan * 0.35) * focus(vSystem), 1.0);
      }`,
    }),
    list.length,
  );
  list.forEach((b, i) => {
    mesh.setMatrixAt(i, m.makeScale(b.w, b.h, b.d).setPosition(b.x, b.y + b.h / 2, b.z));
    system[i] = b.system ?? -2;
    size.set([b.w, b.h, b.d], 3 * i);
  });
  geo.setAttribute("system", new THREE.InstancedBufferAttribute(system, 1));
  geo.setAttribute("size", new THREE.InstancedBufferAttribute(size, 3));
  mesh.frustumCulled = false;
  return mesh;
}

// Robot arms: a base and two bones that keep working, each a little out of step with the next.
export function arms(at: [number, number][], system: number, color: string) {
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
  at.forEach(([x, z], i) => off.push(x - 1.5, z, i * 1.7, x + 1.5, z, i * 1.7 + 2.4));
  geo.setAttribute("spot", new THREE.InstancedBufferAttribute(new Float32Array(off), 3));
  geo.instanceCount = at.length * 2;
  const lines = new THREE.LineSegments(
    geo,
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: { ...shared, uColor: { value: new THREE.Color(color) }, uSystem: { value: system } },
      vertexShader: /* glsl */ `
      attribute float bone; attribute vec3 spot; uniform float uTime; varying float vY, vNear;
      mat2 turn(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }
      void main() {
        float t = uTime * 0.9 + spot.z;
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
      fragmentShader: /* glsl */ `uniform vec3 uColor; uniform float uScan, uSystem; varying float vY, vNear; ${DIM}
      void main() { if (vY > uScan) discard; gl_FragColor = vec4(uColor * vNear * focus(uSystem), 1.0); }`,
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
    { system = -2, wide = 1, gap = 40 } = {},
  ) {
    const curve = new THREE.CurvePath<THREE.Vector3>();
    for (let i = 1; i < path.length; i++) curve.add(new THREE.LineCurve3(path[i - 1], path[i]));
    const length = curve.getLength(),
      steps = Math.max(8, Math.min(400, Math.round(length / 4)));
    const geo = new THREE.TubeGeometry(curve, steps, 1, 6);
    const along = new Float32Array(geo.getAttribute("uv").count);
    for (let i = 0; i < along.length; i++) along[i] = geo.getAttribute("uv").getX(i) * length;
    geo.setAttribute("along", new THREE.BufferAttribute(along, 1));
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
        attribute float along; uniform float uPower, uWide; varying float vAlong, vY;
        void main() {
          vAlong = along;
          // Never thinner than a line on screen, however far away
          vec4 mid = modelViewMatrix * vec4(position - normal, 1.0);
          float r = max(uWide * (0.16 + 0.55 * sqrt(abs(uPower))), -mid.z * 0.0011 * (0.6 + 0.9 * sqrt(abs(uPower))));
          vec4 w = modelMatrix * vec4(position - normal + normal * r, 1.0);
          vY = w.y;
          gl_Position = projectionMatrix * viewMatrix * w;
        }`,
        fragmentShader: /* glsl */ `
        uniform vec3 uColor; uniform float uPower, uPhase, uSystem, uGap, uScan; varying float vAlong, vY; ${DIM}
        void main() {
          if (vY > uScan) discard;
          float p = fract(vAlong / uGap - uPhase);
          p = uPower < 0.0 ? 1.0 - p : p;
          float head = pow(p, 5.0);
          float on = smoothstep(0.0, 0.04, abs(uPower));
          gl_FragColor = vec4(uColor * (0.13 + on * (0.22 + 1.5 * head)) * focus(uSystem), 1.0);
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
        gl_FragColor = vec4(uColor * (grid(uBay) * 0.045 + grid(uBay * 10.0) * 0.09) * pow(max(0.0, 1.0 - r), 1.4), 1.0);
      }`,
    }),
  );
  mesh.rotation.x = -Math.PI / 2;
  return mesh;
}

// The roof as a field of solar panels that lights up with the sun.
export function roof(length: number, width: number, share: number, color: string) {
  const u = { uSun: { value: 0 }, uOn: { value: 1 } };
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(length, width),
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
      },
      vertexShader: /* glsl */ `varying vec2 vAt; varying float vY; void main() { vAt = position.xy; vec4 w = modelMatrix * vec4(position, 1.0); vY = w.y; gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform vec2 uBox; uniform float uSun, uOn, uShare, uScan, uTime; varying vec2 vAt; varying float vY; ${DIM}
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
        gl_FragColor = vec4(uColor * (body * uOn * (0.02 + 0.20 * uSun * shimmer) + rim * mix(0.25, 0.8, uOn)), 1.0);
      }`,
    }),
  );
  mesh.rotation.x = -Math.PI / 2;
  return { mesh, set: (sun: number, on: number) => ((u.uSun.value = sun), (u.uOn.value = on)) };
}
