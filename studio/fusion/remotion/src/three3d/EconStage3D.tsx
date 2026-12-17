import React, {useEffect, useRef, useState} from "react";
import {continueRender, delayRender, useCurrentFrame, useVideoConfig} from "remotion";
import * as THREE from "three";
import {DURATION, PALETTE, SERIES, fmt} from "./data";

type Stage = {draw: (frame: number) => void; dispose: () => void};

const clamp = (v: number) => Math.max(0, Math.min(1, v));
const easeOut = (p: number) => 1 - (1 - p) * (1 - p) * (1 - p);
const barHeight = (v: number) => 1.5 + ((v - 1340) * 5) / 16;

function makeLabel(text: string, big: boolean): THREE.Sprite {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 192;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "rgba(11, 18, 32, 0.72)";
    ctx.fillRect(0, 40, 512, 112);
    ctx.font = `700 ${big ? 108 : 84}px "Malgun Gothic", "Noto Sans KR", sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = big ? PALETTE.alert : PALETTE.accent;
    ctx.fillText(text, 256, 98);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.needsUpdate = true;
  const material = new THREE.SpriteMaterial({map: texture, transparent: true, depthWrite: false});
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(2.15, 0.8, 1);
  return sprite;
}

export const EconStage3D: React.FC = () => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stageRef = useRef<Stage | null>(null);
  const [handle] = useState(() => delayRender("econ3d"));

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const stage = buildStage(canvas, width, height);
    stageRef.current = stage;
    return () => {
      stage.dispose();
      stageRef.current = null;
    };
  }, [width, height]);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    stage.draw(frame);
    continueRender(handle);
  }, [frame, handle]);

  return (
    <canvas
      ref={canvasRef}
      width={width}
      height={height}
      style={{position: "absolute", left: 0, top: 0, width, height, display: "block"}}
    />
  );
};

function buildStage(canvas: HTMLCanvasElement, width: number, height: number): Stage {
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true, preserveDrawingBuffer: true, alpha: false});
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(PALETTE.bg);
  scene.fog = new THREE.Fog(PALETTE.bg, 18, 46);

  const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 200);
  camera.position.set(3.4, 6.9, 18.0);
  camera.lookAt(1.9, 3.5, 0);

  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(60, 60),
    new THREE.MeshStandardMaterial({color: PALETTE.floor, roughness: 0.75, metalness: 0.15})
  );
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  const grid = new THREE.GridHelper(60, 30, PALETTE.grid, PALETTE.grid);
  const gridMat = grid.material as unknown as THREE.LineBasicMaterial;
  gridMat.transparent = true;
  gridMat.opacity = 0.35;
  grid.position.y = 0.02;
  scene.add(grid);

  scene.add(new THREE.AmbientLight(0x8899bb, 0.55));
  const key = new THREE.DirectionalLight(0xfff2d6, 2.4);
  key.position.set(7, 13, 9);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.camera.left = -12;
  key.shadow.camera.right = 12;
  key.shadow.camera.top = 12;
  key.shadow.camera.bottom = -12;
  key.shadow.camera.far = 40;
  scene.add(key);

  const glow = new THREE.PointLight(new THREE.Color(PALETTE.alert), 20, 18, 2);
  glow.position.set(6.3, 7.4, 0);
  scene.add(glow);

  type Bar = {mesh: THREE.Mesh; label: THREE.Sprite; target: number; delay: number};
  const bars: Bar[] = SERIES.map((row, i) => {
    const last = i === SERIES.length - 1;
    const tint = last ? PALETTE.alert : PALETTE.accent;
    const material = new THREE.MeshStandardMaterial({
      color: new THREE.Color(tint),
      emissive: new THREE.Color(tint),
      emissiveIntensity: last ? 0.9 : 0.35,
      roughness: 0.32,
      metalness: 0.55,
    });
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(0.85, 1, 0.85), material);
    mesh.position.set(-6.3 + i * 1.8, 0.02, 0);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    scene.add(mesh);
    const label = makeLabel(fmt(row.value), last);
    label.position.set(mesh.position.x, 1.2, 0);
    label.visible = !last;
    scene.add(label);
    return {mesh, label, target: barHeight(row.value), delay: i * 6};
  });

  const draw = (frame: number) => {
    const t = clamp(frame / DURATION);
    const push = easeOut(t);
    camera.position.set(3.4 - 0.8 * push + Math.sin(t * Math.PI) * 0.5, 6.9 - 1.0 * push, 18.0 - 1.4 * push);
    camera.lookAt(1.9, 3.5, 0);

    bars.forEach((bar, i) => {
      const grown = easeOut(clamp((frame - bar.delay) / 45));
      const h = Math.max(0.02, bar.target * grown);
      bar.mesh.scale.y = h;
      bar.mesh.position.y = h / 2;
      const labelIn = clamp((frame - (60 + i * 4)) / 18);
      (bar.label.material as THREE.SpriteMaterial).opacity = labelIn;
      bar.label.position.y = h + 0.72 + (i % 2) * 0.4;
    });

    const pulse = frame < 170 ? 0 : (Math.sin((frame - 170) / 6) + 1) / 2;
    const lastBar = bars[bars.length - 1];
    (lastBar.mesh.material as THREE.MeshStandardMaterial).emissiveIntensity = 0.9 + pulse * 0.8;
    glow.intensity = 18 + pulse * 10;

    renderer.render(scene, camera);
  };

  const dispose = () => {
    scene.traverse((obj) => {
      const holder = obj as unknown as {geometry?: THREE.BufferGeometry; material?: THREE.Material | THREE.Material[]};
      if (holder.geometry) holder.geometry.dispose();
      const mats = holder.material;
      const list = Array.isArray(mats) ? mats : mats ? [mats] : [];
      list.forEach((m) => {
        const tex = (m as unknown as {map?: THREE.Texture}).map;
        if (tex) tex.dispose();
        m.dispose();
      });
    });
    renderer.dispose();
  };

  return {draw, dispose};
}