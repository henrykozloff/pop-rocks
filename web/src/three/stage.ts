import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import type { Site } from "../api";
import { BlueprintView } from "./blueprint";
import { MapView, type MapEvents } from "./map";

// The last step. Where light piles up it turns paler but keeps its color, so a busy green never burns to battery blue,
// and a grain finer than the eye can see keeps the dark from showing bands
export const FINISH = {
  uniforms: { tDiffuse: { value: null } },
  vertexShader: /* glsl */ `varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
  fragmentShader: /* glsl */ `
  uniform sampler2D tDiffuse; varying vec2 vUv;
  void main() {
    vec3 c = texture2D(tDiffuse, vUv).rgb;
    float top = max(max(c.r, c.g), max(c.b, 1.0));
    c = mix(c / top, vec3(1.0), 0.75 * (1.0 - exp((1.0 - top) * 0.9)));
    gl_FragColor = vec4(c, 1.0);
    #include <colorspace_fragment>
    gl_FragColor.rgb += (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5) / 255.0;
  }`,
};

// Owns the one canvas and moves between the two views: the country by day, one site by night.

export class Stage {
  map: MapView;
  plan: BlueprintView;
  private renderer: THREE.WebGLRenderer;
  private composer: EffectComposer;
  private bloom: UnrealBloomPass;
  private veil: HTMLElement;
  private clock = new THREE.Timer();
  private watch: ResizeObserver;
  private frame = 0;
  private left = 0;
  private below = 0;
  private trip = 0;

  constructor(
    private host: HTMLElement,
    events: MapEvents,
  ) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    this.renderer.setClearColor(0, 0);
    const canvas = this.renderer.domElement;
    host.appendChild(canvas);
    this.veil = host.appendChild(Object.assign(document.createElement("div"), { className: "veil" }));
    const overlay = host.appendChild(Object.assign(document.createElement("div"), { className: "overlay" }));
    this.map = new MapView(canvas, overlay, events);
    this.plan = new BlueprintView(canvas, overlay);
    const target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 });
    this.composer = new EffectComposer(this.renderer, target);
    this.composer.addPass(new RenderPass(this.plan.scene, this.plan.camera));
    this.bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.3, 0.45, 0.5);
    this.composer.addPass(this.bloom);
    this.composer.addPass(new ShaderPass(FINISH));
    this.watch = new ResizeObserver(() => this.resize());
    this.watch.observe(host);
    this.resize();
    this.frame = requestAnimationFrame(this.tick);
  }

  // How much of the left side the panel covers, and how much of the bottom the day chart does
  inset(left: number, below = this.below) {
    this.left = left;
    this.below = below;
    this.resize();
  }

  private resize() {
    const w = Math.max(1, this.host.clientWidth),
      h = Math.max(1, this.host.clientHeight),
      dpr = Math.min(devicePixelRatio, 2);
    this.renderer.setPixelRatio(dpr);
    this.renderer.setSize(w, h);
    this.composer.setPixelRatio(Math.min(dpr, 1.6));
    this.composer.setSize(w, h);
    this.map.resize(w, h, this.left, dpr);
    this.plan.resize(w, h, this.left, this.below, Math.min(dpr, 1.6));
  }

  // The blueprint as a picture for paper, without the part the panel and the chart cover
  picture() {
    this.composer.render(0);
    const from = this.renderer.domElement,
      k = from.width / this.host.clientWidth,
      [x, w, h] = [this.left * k, from.width - this.left * k, from.height - this.below * k];
    const to = Object.assign(document.createElement("canvas"), { width: w, height: h }),
      pen = to.getContext("2d")!;
    pen.fillStyle = "#05130d";
    pen.fillRect(0, 0, w, h);
    pen.drawImage(from, x, 0, w, h, 0, 0, w, h);
    return to.toDataURL("image/jpeg", 0.9);
  }

  // Falls out of the map and into the site
  enter(site: Site) {
    const trip = ++this.trip;
    if (this.plan.active) return this.plan.open(site, false);
    this.map.dive(site.lon, site.lat, !!site.building, () => {
      if (trip !== this.trip) return;
      this.map.shown = false;
      this.plan.shown = true;
      this.plan.open(site, true);
      this.veil.className = "veil lifting";
      this.host.dataset.view = "plan";
    });
    this.veil.className = site.building ? "veil falling late" : "veil falling";
  }

  leave() {
    this.trip++;
    this.veil.className = "veil";
    this.host.dataset.view = "map";
    if (!this.plan.active) {
      this.map.flight.stop();
      this.map.shown = true;
      return;
    }
    this.plan.close();
    this.plan.shown = false;
    this.map.shown = true;
  }

  private tick = () => {
    this.frame = requestAnimationFrame(this.tick);
    this.clock.update();
    const dt = Math.min(this.clock.getDelta(), 0.1);
    if (this.plan.step(dt)) this.composer.render(dt);
    else if (this.map.step(dt)) this.renderer.render(this.map.scene, this.map.camera);
  };

  dispose() {
    cancelAnimationFrame(this.frame);
    this.watch.disconnect();
    this.composer.dispose();
    this.renderer.dispose();
    this.host.replaceChildren();
  }
}
