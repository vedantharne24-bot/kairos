import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useMemo, useRef, type MutableRefObject } from "react";
import * as THREE from "three";
import { INPUT_NODES, OUTPUT_NODES, type NodeSpec } from "./nodes";

interface Palette {
  signal: string;
  ink: string;
  faint: string;
  ice: string;
  amber: string;
}

type Registry = MutableRefObject<Map<string, THREE.Object3D>>;
type LabelRefs = MutableRefObject<Map<string, HTMLDivElement>>;

const PARTICLES_PER_FLOW = 22;
const ALL_NODES = [...INPUT_NODES.map((n) => ({ ...n, kind: "input" as const })), ...OUTPUT_NODES.map((n) => ({ ...n, kind: "output" as const }))];

function nodePosition(angleDeg: number, radius: number, y: number): THREE.Vector3 {
  const a = (angleDeg * Math.PI) / 180;
  return new THREE.Vector3(Math.cos(a) * radius, y, Math.sin(a) * radius * 0.55);
}

function Flows({ curves, colors }: { curves: THREE.QuadraticBezierCurve3[]; colors: THREE.Color[] }) {
  const ref = useRef<THREE.Points>(null);
  const count = curves.length * PARTICLES_PER_FLOW;
  const { positions, colorArray, offsets } = useMemo(() => {
    const p = new Float32Array(count * 3);
    const c = new Float32Array(count * 3);
    const o = new Float32Array(count);
    for (let f = 0; f < curves.length; f++) {
      for (let i = 0; i < PARTICLES_PER_FLOW; i++) {
        const k = f * PARTICLES_PER_FLOW + i;
        o[k] = i / PARTICLES_PER_FLOW + ((k * 7919) % 97) / 3000;
        c.set([colors[f].r, colors[f].g, colors[f].b], k * 3);
      }
    }
    return { positions: p, colorArray: c, offsets: o };
  }, [curves, colors, count]);
  const point = useMemo(() => new THREE.Vector3(), []);

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    const geometry = ref.current?.geometry;
    if (!geometry) return;
    const attr = geometry.getAttribute("position") as THREE.BufferAttribute;
    for (let f = 0; f < curves.length; f++) {
      const speed = 0.16 + (f % 3) * 0.03;
      for (let i = 0; i < PARTICLES_PER_FLOW; i++) {
        const k = f * PARTICLES_PER_FLOW + i;
        curves[f].getPoint((offsets[k] + t * speed) % 1, point);
        attr.setXYZ(k, point.x, point.y, point.z);
      }
    }
    attr.needsUpdate = true;
  });

  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
        <bufferAttribute attach="attributes-color" args={[colorArray, 3]} />
      </bufferGeometry>
      <pointsMaterial size={0.055} vertexColors transparent opacity={0.95} depthWrite={false} sizeAttenuation />
    </points>
  );
}

function Core({ palette }: { palette: Palette }) {
  const wire = useRef<THREE.LineSegments>(null);
  const inner = useRef<THREE.Mesh>(null);
  const halo = useRef<THREE.Mesh>(null);
  const edges = useMemo(() => new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(0.95, 1)), []);
  useFrame(({ clock }, delta) => {
    const t = clock.getElapsedTime();
    if (wire.current) {
      wire.current.rotation.y += delta * 0.25;
      wire.current.rotation.x = Math.sin(t * 0.3) * 0.25;
    }
    if (inner.current) inner.current.scale.setScalar(0.52 + Math.sin(t * 2.1) * 0.035);
    if (halo.current) {
      const phase = (t * 0.5) % 1;
      halo.current.scale.setScalar(1 + phase * 0.9);
      (halo.current.material as THREE.MeshBasicMaterial).opacity = 0.32 * (1 - phase);
    }
  });
  return (
    <group>
      <lineSegments ref={wire} geometry={edges}>
        <lineBasicMaterial color={palette.signal} transparent opacity={0.75} />
      </lineSegments>
      <mesh ref={inner}>
        <icosahedronGeometry args={[1, 3]} />
        <meshBasicMaterial color={palette.signal} transparent opacity={0.9} />
      </mesh>
      <mesh ref={halo} rotation={[Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.98, 1.02, 64]} />
        <meshBasicMaterial color={palette.signal} transparent opacity={0.3} side={THREE.DoubleSide} />
      </mesh>
    </group>
  );
}

function Node({ spec, position, color, size, registry, labels }: { spec: NodeSpec; position: THREE.Vector3; color: string; size: number; registry: Registry; labels: LabelRefs }) {
  const ref = useRef<THREE.Mesh | null>(null);
  const hovered = useRef(false);
  const target = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ clock }) => {
    if (!ref.current) return;
    const s = hovered.current ? 1.6 : 1;
    ref.current.scale.lerp(target.set(s, s, s), 0.15);
    ref.current.position.y = position.y + Math.sin(clock.getElapsedTime() * 1.2 + position.x) * 0.06;
  });
  const setHover = (value: boolean) => {
    hovered.current = value;
    labels.current.get(spec.key)?.classList.toggle("is-hot", value);
  };
  return (
    <mesh
      ref={(mesh) => {
        ref.current = mesh;
        if (mesh) registry.current.set(spec.key, mesh);
        else registry.current.delete(spec.key);
      }}
      position={[position.x, position.y, position.z]}
      onPointerOver={() => setHover(true)}
      onPointerOut={() => setHover(false)}
    >
      <sphereGeometry args={[size, 24, 24]} />
      <meshBasicMaterial color={color} />
    </mesh>
  );
}

/** Projects each node's world position to screen space and moves its DOM label (no extra React roots). */
function LabelProjector({ registry, labels }: { registry: Registry; labels: LabelRefs }) {
  const { camera, size } = useThree();
  const world = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    registry.current.forEach((object, key) => {
      const label = labels.current.get(key);
      if (!label) return;
      object.getWorldPosition(world);
      world.y += 0.32;
      world.project(camera);
      const x = (world.x * 0.5 + 0.5) * size.width;
      const y = (-world.y * 0.5 + 0.5) * size.height;
      label.style.transform = `translate(-50%, -100%) translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      label.style.opacity = "1";
    });
  });
  return null;
}

function Orbit({ radius, y, color, opacity }: { radius: number; y: number; color: string; opacity: number }) {
  const geometry = useMemo(() => {
    const points = Array.from({ length: 129 }, (_, i) => {
      const a = (i / 128) * Math.PI * 2;
      return new THREE.Vector3(Math.cos(a) * radius, y, Math.sin(a) * radius * 0.55);
    });
    return new THREE.BufferGeometry().setFromPoints(points);
  }, [radius, y]);
  return (
    <lineLoop geometry={geometry}>
      <lineBasicMaterial color={color} transparent opacity={opacity} />
    </lineLoop>
  );
}

function Rig({ children }: { children: React.ReactNode }) {
  const group = useRef<THREE.Group>(null);
  const { pointer } = useThree();
  useFrame(({ clock }) => {
    if (!group.current) return;
    const t = clock.getElapsedTime();
    group.current.rotation.y = THREE.MathUtils.lerp(group.current.rotation.y, pointer.x * 0.35 + Math.sin(t * 0.15) * 0.12, 0.05);
    group.current.rotation.x = THREE.MathUtils.lerp(group.current.rotation.x, -pointer.y * 0.18 + 0.12, 0.05);
  });
  return <group ref={group}>{children}</group>;
}

function Scene({ palette, registry, labels }: { palette: Palette; registry: Registry; labels: LabelRefs }) {
  const inputs = useMemo(() => INPUT_NODES.map((_, i) => nodePosition(144 + i * 18, 2.45, 0.9 - i * 0.45)), []);
  const outputs = useMemo(() => OUTPUT_NODES.map((_, i) => nodePosition(-26 + i * 26, 2.4, 0.6 - i * 0.6)), []);
  const { curves, colors } = useMemo(() => {
    const origin = new THREE.Vector3(0, 0, 0);
    const c: THREE.QuadraticBezierCurve3[] = [];
    const col: THREE.Color[] = [];
    inputs.forEach((p) => {
      c.push(new THREE.QuadraticBezierCurve3(p.clone(), new THREE.Vector3(p.x * 0.45, p.y + 0.9, p.z * 0.45), origin));
      col.push(new THREE.Color(palette.ice));
    });
    outputs.forEach((p) => {
      c.push(new THREE.QuadraticBezierCurve3(origin, new THREE.Vector3(p.x * 0.5, p.y - 0.7, p.z * 0.5), p.clone()));
      col.push(new THREE.Color(palette.signal));
    });
    return { curves: c, colors: col };
  }, [inputs, outputs, palette]);

  return (
    <>
      <Rig>
        <Orbit radius={2.45} y={0} color={palette.faint} opacity={0.35} />
        <Orbit radius={2.4} y={-0.02} color={palette.faint} opacity={0.18} />
        <Core palette={palette} />
        <Flows curves={curves} colors={colors} />
        {INPUT_NODES.map((spec, i) => (
          <Node key={spec.key} spec={spec} position={inputs[i]} color={palette.ice} size={0.1} registry={registry} labels={labels} />
        ))}
        {OUTPUT_NODES.map((spec, i) => (
          <Node key={spec.key} spec={spec} position={outputs[i]} color={i === 1 ? palette.amber : palette.signal} size={0.13} registry={registry} labels={labels} />
        ))}
      </Rig>
      <LabelProjector registry={registry} labels={labels} />
    </>
  );
}

export default function IntelligenceCore({ palette, active }: { palette: Palette; active: boolean }) {
  const registry: Registry = useRef(new Map());
  const labels: LabelRefs = useRef(new Map());
  return (
    <div className="relative h-full w-full">
      <Canvas
        frameloop={active ? "always" : "never"}
        dpr={[1, 1.75]}
        camera={{ position: [0, 0.7, 8.6], fov: 40 }}
        gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
        style={{ background: "transparent" }}
        aria-hidden
      >
        <Scene palette={palette} registry={registry} labels={labels} />
      </Canvas>
      <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
        {ALL_NODES.map((node, i) => (
          <div
            key={node.key}
            ref={(el) => {
              if (el) labels.current.set(node.key, el);
              else labels.current.delete(node.key);
            }}
            className="k-node-label absolute left-0 top-0 whitespace-nowrap rounded-full border border-line-strong px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.14em] opacity-0 backdrop-blur transition-[border-color,color] duration-200"
            style={{ background: "color-mix(in oklab, var(--k-surface) 82%, transparent)", color: node.kind === "output" ? "var(--k-ink)" : "var(--k-muted)" }}
          >
            <span style={{ color: node.kind === "input" ? palette.ice : i === INPUT_NODES.length + 1 ? palette.amber : palette.signal }}>●</span> {node.label}
          </div>
        ))}
      </div>
      <style>{`.k-node-label.is-hot{border-color:var(--k-signal-line);color:var(--k-ink)!important}`}</style>
    </div>
  );
}
