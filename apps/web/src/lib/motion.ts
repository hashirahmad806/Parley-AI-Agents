/** One place for GSAP plugins, smooth scrolling and shared motion. */
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import Lenis from 'lenis';

gsap.registerPlugin(ScrollTrigger, SplitText);
export { gsap, ScrollTrigger, SplitText };

export const calm = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export function startSmoothScroll() {
  if (calm()) return;
  const lenis = new Lenis({ autoRaf: false, anchors: { offset: -70 } });
  lenis.on('scroll', ScrollTrigger.update);
  gsap.ticker.add((time) => lenis.raf(time * 1000));
  gsap.ticker.lagSmoothing(0);
}

export function trackProgress() {
  const bar = document.querySelector('.progress');
  if (bar)
    ScrollTrigger.create({
      start: 0,
      end: 'max',
      refreshPriority: -1,
      onUpdate: (s) => gsap.set(bar, { scaleX: s.progress }),
    });
}

/** Cards that lean toward the pointer. */
export function tilt(selector: string) {
  if (calm()) return;
  document.querySelectorAll<HTMLElement>(selector).forEach((card) => {
    card.addEventListener('pointermove', (e) => {
      const box = card.getBoundingClientRect();
      const rotateY = ((e.clientX - box.left) / box.width - 0.5) * 14;
      const rotateX = (0.5 - (e.clientY - box.top) / box.height) * 14;
      gsap.to(card, { rotateX, rotateY, transformPerspective: 800, duration: 0.4 });
    });
    card.addEventListener('pointerleave', () => gsap.to(card, { rotateX: 0, rotateY: 0, duration: 0.7 }));
  });
}
