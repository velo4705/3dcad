import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

document.documentElement.classList.add('js');

const host = document.getElementById('viewer');
const pauseButton = document.getElementById('pause');
if (!host) throw new Error('viewer host missing');

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let userPaused = reduceMotion;
let hoverPaused = false;

const scene = new THREE.Scene();
const backdrop = getComputedStyle(document.body).backgroundColor || '#141210';
scene.background = new THREE.Color(backdrop.startsWith('oklch') ? '#141210' : backdrop);

const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
camera.position.set(4.4, 3.2, 5.4);

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'low-power' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
host.appendChild(renderer.domElement);

scene.add(new THREE.AmbientLight(0xfff4e8, 1.8));
const key = new THREE.DirectionalLight(0xffd9b0, 2.6);
key.position.set(5, 8, 6);
scene.add(key);
const fill = new THREE.DirectionalLight(0xffd7b8, 0.8);
fill.position.set(-5, 2, -4);
scene.add(fill);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 2.6;
controls.maxDistance = 12;
controls.maxPolarAngle = Math.PI / 2.05;
controls.target.set(0, 0, 0);
controls.autoRotate = !userPaused && !hoverPaused;
controls.autoRotateSpeed = 0.7;

function syncRotation() {
  controls.autoRotate = !userPaused && !hoverPaused;
  if (pauseButton) {
    pauseButton.textContent = userPaused ? 'Resume rotation' : 'Pause rotation';
    pauseButton.setAttribute('aria-pressed', String(userPaused));
  }
}
syncRotation();

['pointerenter', 'focusin'].forEach((event) => host.addEventListener(event, () => {
  hoverPaused = true;
  syncRotation();
}));
['pointerleave', 'focusout'].forEach((event) => host.addEventListener(event, () => {
  hoverPaused = false;
  syncRotation();
}));
pauseButton?.addEventListener('click', () => {
  userPaused = !userPaused;
  syncRotation();
});

function resize() {
  const width = host.clientWidth;
  const height = host.clientHeight;
  if (!width || !height) return;
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(host);
resize();

const assetBase = new URL('./assets/', import.meta.url).href;
new GLTFLoader().load(`${assetBase}part.glb`, (gltf) => {
  const model = gltf.scene;
  const box = new THREE.Box3().setFromObject(model);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const scale = 3.4 / Math.max(size.x, size.y, size.z);
  model.scale.setScalar(scale);
  model.position.set(-center.x * scale, -center.y * scale, -center.z * scale);
  model.traverse((object) => {
    if (object.isMesh) {
      object.castShadow = true;
      object.receiveShadow = true;
    }
  });
  scene.add(model);
}, undefined, (error) => {
  console.error('Could not load the measured model', error);
  document.getElementById('viewer-fallback')?.removeAttribute('hidden');
});

function animate() {
  controls.update();
  renderer.render(scene, camera);
  requestAnimationFrame(animate);
}
animate();
