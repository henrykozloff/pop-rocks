import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import type { Site } from "../api";
import { BlueprintView } from "./blueprint";
import { MapView, type MapEvents, type Mark } from "./map";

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
  private fresh = true; // the size just changed, which empties the canvas
  private due = 0;

  constructor(
    private host: HTMLElement,
    events: MapEvents,
  ) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    this.renderer.setClearColor(0, 0);
    const canvas = this.renderer.domElement;
    host.appendChild(canvas);
    canvas.addEventListener("webglcontextrestored", () => (this.map.dirty = true));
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
    this.fresh = true;
    this.map.resize(w, h, this.left, dpr);
    this.plan.resize(w, h, this.left, this.below, Math.min(dpr, 1.6));
  }

  // The blueprint as a picture at its own size, always from the angle it was framed for. `words` go in the empty corner
  // in front of the building, biggest first
  picture(w: number, h: number, words: string[] = []) {
    const sharp = 2,
      { renderer, composer, plan } = this;
    renderer.setPixelRatio(sharp);
    renderer.setSize(w, h, false);
    composer.setPixelRatio(sharp);
    composer.setSize(w, h);
    const undo = plan.still(w, h, words.length ? 90 : 70, sharp);
    composer.render(0);
    const pen = this.copy("#05130d", sharp);
    const font = (i: number) => `400 ${i ? 17 : 34}px 'Geist Variable', sans-serif`,
      tall = words.length * 26 + 60,
      wide = Math.max(0, ...words.map((text, i) => ((pen.font = font(i)), pen.measureText(text).width)));
    plan.sign(pen, words.length ? { x: 0, y: h - tall, w: Math.min(wide, w - 88) + 60, h: tall } : undefined);
    if (words.length) {
      // A shade under the words, so no line of the drawing runs through them
      const shade = pen.createRadialGradient(0, 0, 0, 0, 0, 1);
      shade.addColorStop(0.35, "rgb(5 19 13 / 0.94)");
      shade.addColorStop(1, "rgb(5 19 13 / 0)");
      pen.save();
      pen.translate(180, h);
      pen.scale(840, 270);
      pen.fillStyle = shade;
      pen.fillRect(-1, -1, 2, 1);
      pen.restore();
    }
    words.forEach((text, i) => {
      pen.font = font(i);
      pen.fillStyle = i ? "#8fc4ac" : "#fff";
      pen.fillText(text, 44, h - 44 - (words.length - 1 - i) * 26 - (i ? 0 : 8), w - 88);
    });
    // Back to the page before the screen is next drawn, so nobody sees it happen
    undo();
    this.resize();
    composer.render(0);
    return pen.canvas.toDataURL("image/jpeg", 0.92);
  }

  // What the canvas shows now, on one that can be drawn on
  private copy(behind: string, sharp: number) {
    const from = this.renderer.domElement,
      to = Object.assign(document.createElement("canvas"), { width: from.width, height: from.height }),
      pen = to.getContext("2d")!;
    pen.fillStyle = behind;
    pen.fillRect(0, 0, to.width, to.height);
    pen.drawImage(from, 0, 0);
    pen.scale(sharp, sharp);
    return pen;
  }

  // The blueprint of a site that isn't open, while the map stays on the screen
  drawing(site: Site, w: number, h: number) {
    const { plan } = this;
    plan.shown = true;
    plan.open(site, true);
    for (let i = 0; i < 3; i++) plan.step(60); // the camera is there and everything on the floor runs
    const picture = this.picture(w, h);
    plan.close();
    plan.shown = false;
    return picture;
  }

  // The map with a number at every spot, as a picture at its own size
  atlas(marks: Mark[], w: number, h: number, joined = false) {
    const sharp = 2,
      { renderer, map } = this;
    renderer.setPixelRatio(sharp);
    renderer.setSize(w, h, false);
    const undo = map.still(marks, w, h, sharp);
    renderer.render(map.scene, map.camera);
    const pen = this.copy("#e9f2ed", sharp);
    map.sign(pen, marks, joined);
    undo();
    this.resize();
    return pen.canvas.toDataURL("image/jpeg", 0.92);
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

  private tick = (now = 0) => {
    this.frame = requestAnimationFrame(this.tick);
    // The blueprint moves all the time. 60 frames a second is plenty, and 20 in a window nobody is using
    if (this.plan.active && !this.fresh && now < this.due) return;
    this.due = now + (document.hasFocus() ? 15 : 48);
    this.fresh = false;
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
