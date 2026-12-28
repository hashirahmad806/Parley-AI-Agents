/** The recorded offers as a 3D step chart. Scrolling draws it, then turns it into the flat chart. */
import type * as Three from 'three';
import { stepCorners } from './chart';
import type { Speaker, TurnEvent } from './events';
import { money } from './money';
import { gsap } from './motion';

const COLOR: Record<Speaker, number> = { you: 0x2f4bd8, them: 0xc2410c };
const DEPTH: Record<Speaker, number> = { you: -1.8, them: 1.8 };
const clamp = (v: number) => Math.min(1, Math.max(0, v));

interface Data {
  turns: TurnEvent[];
  limit: number;
  currency: string;
}

export function buildScene(
  THREE: typeof Three,
  stage: HTMLElement,
  layer: HTMLElement,
  { turns, limit, currency }: Data,
) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.domElement.setAttribute('role', 'img');
  renderer.domElement.setAttribute(
    'aria-label',
    'Offers from both sides step toward each other until they meet at a deal',
  );
  stage.append(renderer.domElement);

  const priced = turns.filter((t): t is TurnEvent & { price: number } => t.price !== null);
  const last = priced.length - 1;
  const prices = [limit, ...priced.map((t) => t.price)];
  const [low, high] = [Math.min(...prices), Math.max(...prices)];
  const height = (price: number) => ((price - (low + high) / 2) / (high - low)) * 6.4;
  const point = (i: number, price: number, side: Speaker) =>
    new THREE.Vector3(-5 + (8 * i) / last, height(price), DEPTH[side] * (1 - i / last)); // the sides converge

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 200);
  const sun = new THREE.DirectionalLight(0xffffff, 1.5);
  sun.position.set(4, 8, 6);
  const grid = new THREE.GridHelper(16, 16, 0xcfc8b6, 0xe1dccf);
  grid.position.y = -4.2;
  scene.add(new THREE.HemisphereLight(0xffffff, 0xbdb6a4, 2.1), sun, grid);

  const paint = (color: number) => new THREE.MeshStandardMaterial({ color, roughness: 0.4 });
  const ball = (radius: number, color: number, at?: Three.Vector3) => {
    const mesh = new THREE.Mesh(new THREE.SphereGeometry(radius, 32, 16), paint(color));
    if (at) mesh.position.copy(at);
    scene.add(mesh);
    return mesh;
  };
  const rounded = (points: Three.Vector3[], r = 0.4) => {
    const path = new THREE.CurvePath<Three.Vector3>();
    let from = points[0]!;
    for (let i = 1; i < points.length - 1; i++) {
      const [corner, next] = [points[i]!, points[i + 1]!];
      const a = corner.clone().add(
        from
          .clone()
          .sub(corner)
          .setLength(Math.min(r, from.distanceTo(corner) / 2)),
      );
      const b = corner.clone().add(
        next
          .clone()
          .sub(corner)
          .setLength(Math.min(r, corner.distanceTo(next) / 2)),
      );
      path.add(new THREE.LineCurve3(from, a));
      path.add(new THREE.QuadraticBezierCurve3(a, corner, b));
      from = b;
    }
    path.add(new THREE.LineCurve3(from, points.at(-1)!));
    return path;
  };

  const corners = stepCorners(priced);
  const ribbons = (['them', 'you'] as const)
    .filter((side) => corners[side].length > 1)
    .map((side) => {
      const points = corners[side].map((c) => point(c.i, c.price, side));
      const curve = rounded(points);
      const geometry = new THREE.TubeGeometry(curve, 400, 0.14, 16);
      scene.add(new THREE.Mesh(geometry, paint(COLOR[side])));
      ball(0.22, COLOR[side], points[0]);
      const tip = ball(0.24, COLOR[side]);
      const [start, end] = [corners[side][0]!.i, corners[side].at(-1)!.i];
      return (reveal: number) => {
        const k = Math.round(clamp((reveal * last - start) / (end - start)) * 400);
        geometry.setDrawRange(0, k * 96); // 16 sides × 6 indices per segment
        tip.visible = k > 0 && k < 400;
        tip.position.copy(curve.getPointAt(k / 400));
      };
    });

  const limitLine = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-5.2, height(limit), -1.8),
      new THREE.Vector3(3.4, height(limit), -1.8),
    ]),
    new THREE.LineDashedMaterial({ color: 0x575d6e, dashSize: 0.25, gapSize: 0.18 }),
  );
  limitLine.computeLineDistances();
  const deal = priced.at(-1)!;
  const dealAt = point(last, deal.price, 'you');
  const core = ball(0.5, 0x047857, dealAt);
  (core.material as Three.MeshStandardMaterial).emissive.set(0x047857);
  (core.material as Three.MeshStandardMaterial).emissiveIntensity = 0.25;
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(0.72, 0.035, 8, 64),
    new THREE.MeshBasicMaterial({ color: 0x047857, transparent: true }),
  );
  ring.position.copy(dealAt);
  scene.add(limitLine, ring);

  const firstOffer = priced.findIndex((t) => t.speaker === 'you' && t.action === 'offer');
  const lift = (at: Three.Vector3, by: number) => at.clone().add(new THREE.Vector3(0, by, 0));
  const tags = [
    {
      at: lift(point(0, priced[0]!.price, priced[0]!.speaker), 0.55),
      text: `Asking ${money(priced[0]!.price, currency)}`,
      from: 0,
    },
    { at: new THREE.Vector3(-1.8, height(limit) - 0.45, -1.8), text: 'your limit · private', from: 0 },
    ...(firstOffer > 0
      ? [
          {
            at: lift(point(firstOffer, priced[firstOffer]!.price, 'you'), -0.55),
            text: `You ${money(priced[firstOffer]!.price, currency)}`,
            from: firstOffer / last,
          },
        ]
      : []),
    { at: lift(dealAt, 1.05), text: `Deal ${money(deal.price, currency)}`, from: 0.99, style: 'tag-deal' },
  ].map(({ at, text, from, style }: { at: Three.Vector3; text: string; from: number; style?: string }) => {
    const el = Object.assign(document.createElement('span'), {
      className: `tag3d ${style ?? ''}`,
      textContent: text,
    });
    layer.append(el);
    return { at, from, el };
  });

  const state = { intro: 0, scroll: 0 };
  const mouse = { x: 0, y: 0 };
  const eased = { x: 0, y: 0 };
  const projected = new THREE.Vector3();
  const easeTurn = gsap.parseEase('power2.inOut');
  window.addEventListener('pointermove', (e) => {
    mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
    mouse.y = (e.clientY / window.innerHeight) * 2 - 1;
  });

  let [w, h, radius] = [1, 1, 18];
  new ResizeObserver(() => {
    if (!stage.clientWidth) return;
    [w, h] = [stage.clientWidth, stage.clientHeight];
    renderer.setSize(w, h);
    camera.aspect = w / h;
    const wide = w > 900;
    radius = wide ? Math.max(19, 33 / camera.aspect) : 17 / camera.aspect;
    camera.setViewOffset(w, h, wide ? -w * 0.2 : 0, wide ? 0 : -h * 0.16, w, h); // room for the headline
  }).observe(stage);

  const frame = (time: number) => {
    const reveal = Math.max(state.intro, clamp(state.scroll / 0.65));
    ribbons.forEach((draw) => draw(reveal));
    const arrived = clamp((reveal - 0.94) / 0.06);
    const beat = (time / 1500) % 1;
    core.scale.setScalar(Math.max(arrived, 0.001));
    ring.scale.setScalar(1 + beat * 1.5);
    ring.material.opacity = arrived * (1 - beat) * 0.7;
    const turn = easeTurn(clamp((state.scroll - 0.68) / 0.27)); // 3D view → flat scorecard chart
    eased.x += (mouse.x - eased.x) * 0.05;
    eased.y += (mouse.y - eased.y) * 0.05;
    const angle = -0.62 * (1 - turn) + eased.x * 0.09;
    camera.position.set(Math.sin(angle) * radius, 4.4 * (1 - turn) - eased.y * 0.7, Math.cos(angle) * radius);
    camera.lookAt(0, -0.3, 0);
    ring.lookAt(camera.position);
    renderer.render(scene, camera);
    for (const { at, from, el } of tags) {
      projected.copy(at).project(camera);
      el.style.transform = `translate(${((projected.x + 1) / 2) * w}px, ${((1 - projected.y) / 2) * h}px) translate(-50%, -50%)`;
      el.style.opacity = reveal >= from ? '1' : '0';
    }
  };

  // Render only while the hero is on screen.
  new IntersectionObserver(([entry]) =>
    renderer.setAnimationLoop(entry!.isIntersecting ? frame : null),
  ).observe(stage);
  return state;
}
