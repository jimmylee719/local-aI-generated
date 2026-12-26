// 3D 模型檢視器：控制台的成品庫、3D 鏡頭、Blender 分頁共用。three.js（MIT）放在 lib/three，不連網路。
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

// 打光只是接近 Blender 那四種風格的樣子，用來先看構圖；成品以「先看一格」為準
const LIGHTS = { studio: [0xffffff, 0xffffff, 1.0], warm: [0xffd9a8, 0xffb070, 0.8], night: [0x9db8ff, 0x4a6cff, 0.45], sunset: [0xffb37a, 0xff7a4a, 0.65] };

export async function mount(el, url, opt = {}) {
  el.innerHTML = `<div class="v3-wait">讀取模型中</div>`;
  const gltf = await new GLTFLoader().loadAsync(url);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  renderer.toneMapping = THREE.NeutralToneMapping;
  const scene = new THREE.Scene(), pm = new THREE.PMREMGenerator(renderer);
  const env = pm.fromScene(new RoomEnvironment(), 0.04).texture; scene.environment = env;
  const key = new THREE.DirectionalLight(0xffffff, 1.6), rim = new THREE.DirectionalLight(0xffffff, 0.8);
  key.position.set(2, 3, 3); rim.position.set(-3, 2, -2); scene.add(key, rim);

  const root = gltf.scene, turn = new THREE.Group(); turn.add(root); scene.add(turn);
  root.updateWorldMatrix(true, true);
  const box = new THREE.Box3().setFromObject(root), size = box.getSize(new THREE.Vector3()), mid = box.getCenter(new THREE.Vector3());
  const k = 1 / (Math.max(size.x, size.y, size.z) || 1);
  root.scale.multiplyScalar(k); root.position.sub(mid.clone().multiplyScalar(k)); root.position.y += size.y * k / 2;
  const H = size.y * k, W = Math.max(size.x, size.z) * k;
  const floor = new THREE.Mesh(new THREE.CircleGeometry(3, 64), new THREE.MeshStandardMaterial({ color: 0x55595d, roughness: 1 }));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.002; scene.add(floor);

  let tris = 0; const mats = new Set();
  root.traverse(o => { if (!o.isMesh) return; const g = o.geometry; tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
    (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => mats.add(m)); });

  const cam = new THREE.PerspectiveCamera(35, 1, 0.01, 50), ctl = new OrbitControls(cam, renderer.domElement);
  ctl.enableDamping = true; ctl.autoRotate = opt.spin !== false && !matchMedia("(prefers-reduced-motion: reduce)").matches; ctl.autoRotateSpeed = 1.4;
  ctl.target.set(0, H / 2, 0);
  let look = { lens: 60, elev: 12, bg: "#33373a", light: "studio", fit: 1, ratio: 0, yaw: 0 };
  function frame() {   // 焦段、仰角 → 相機位置
    const asp = cam.aspect; cam.fov = 2 * Math.atan(12 / look.lens / Math.min(1, asp) * (asp < 1 ? 1 : 1)) * 180 / Math.PI;
    const need = Math.max(H, W / Math.max(asp, 0.1)) * 1.35, d = need / 2 / Math.tan(cam.fov * Math.PI / 360) * look.fit + W / 2, e = look.elev * Math.PI / 180;
    const a = Math.atan2(cam.position.x, cam.position.z) || (opt.front ? 0 : 0.5);
    cam.position.set(Math.sin(a) * Math.cos(e) * d, H / 2 + Math.sin(e) * d, Math.cos(a) * Math.cos(e) * d); cam.updateProjectionMatrix(); ctl.update();
  }
  function set(o) {
    Object.assign(look, o); turn.rotation.y = look.yaw * Math.PI / 180;
    scene.background = new THREE.Color(look.bg); floor.material.color.set(look.bg);
    const [c1, c2, p] = LIGHTS[look.light] || LIGHTS.studio; key.color.set(c1); rim.color.set(c2); key.intensity = 1.6 * p; scene.environmentIntensity = 0.8 * p;
    if (look.ratio) (el.closest(".v3") || el).style.aspectRatio = look.ratio;
    fit(); frame();
  }
  function fit() { const w = el.clientWidth || 320, h = el.clientHeight || 220; renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); }

  const mixer = gltf.animations.length ? new THREE.AnimationMixer(root) : null; let act = null;
  function play(name) { if (!mixer) return; act?.stop(); const c = gltf.animations.find(a => a.name === name); act = c ? mixer.clipAction(c) : null; act?.play(); }
  function wire(on) { mats.forEach(m => { m.wireframe = on; }); }

  el.innerHTML = ""; el.append(renderer.domElement); set({});
  const ro = new ResizeObserver(() => { fit(); frame(); }); ro.observe(el);
  const clock = new THREE.Clock(); let alive = true;
  (function tick() {
    if (!alive) return; if (!el.isConnected) return dispose();
    requestAnimationFrame(tick); mixer?.update(clock.getDelta()); ctl.update(); renderer.render(scene, cam);
  })();
  function dispose() { if (!alive) return; alive = false; ro.disconnect(); ctl.dispose(); env.dispose(); pm.dispose();
    root.traverse(o => o.geometry?.dispose()); mats.forEach(m => m.dispose()); renderer.dispose(); renderer.forceContextLoss(); }
  return { set, play, wire, spin: on => { ctl.autoRotate = on; }, dispose,
    info: { tris: Math.round(tris), materials: mats.size, size: [size.x, size.z, size.y].map(v => +v.toFixed(2)), actions: gltf.animations.map(a => a.name) } };
}
