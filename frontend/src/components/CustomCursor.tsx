import { useEffect, useRef } from 'react';

/**
 * #1 Editorial Diamond-Arrow with continuously rotating Champagne box:
 * - Sculpted Oxblood architectural nib arrow with ivory keyline & Champagne bevel highlight
 * - Surrounding Champagne diamond box rotates smoothly around the arrow while idle/moving
 * - Hovering anything clickable smoothly stops rotation and locks cleanly around the pointer
 * - "DRAG ↻" pill over 3D studio canvas, auto-hides over text inputs
 * - 60fps direct GPU transforms (zero React re-renders) & disabled on touch/reduced-motion
 */
export function CustomCursor() {
  const arrowRef = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const dragPillRef = useRef<HTMLDivElement>(null);
  const dragTextRef = useRef<HTMLSpanElement>(null);
  const rippleHostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const isCoarse = window.matchMedia('(pointer: coarse)').matches;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (isCoarse || reduced) return;

    document.body.classList.add('has-custom-cursor');

    let mx = -100;
    let my = -100;
    let bx = -100;
    let by = -100;
    let spinAngle = 0;
    let lastTs = performance.now();
    let rafId = 0;
    let visible = false;
    let pressed = false;
    let lastSparkTs = 0;
    let lastSparkX = -100;
    let lastSparkY = -100;
    let sparkCount = 0;
    let mode: 'default' | 'interactive' | 'drag' | 'input' = 'default';

    const applyVisuals = () => {
      const arrow = arrowRef.current;
      const box = boxRef.current;
      const dragPill = dragPillRef.current;
      const dragText = dragTextRef.current;
      if (!arrow || !box || !dragPill || !dragText) return;

      const show = visible && mode !== 'input';
      arrow.style.opacity = show && mode !== 'drag' ? '1' : '0';
      box.style.opacity = show && mode !== 'drag' ? '1' : '0';
      dragPill.style.opacity = show && mode === 'drag' ? '1' : '0';

      if (mode === 'drag') {
        dragText.textContent = pressed ? '↻ DRAGGING' : 'DRAG ↻';
        dragPill.style.backgroundColor = pressed ? '#642B38' : 'rgba(252, 250, 247, 0.94)';
        dragPill.style.color = pressed ? '#FCFAF7' : '#642B38';
        dragPill.style.borderColor = '#642B38';
      } else if (mode === 'interactive') {
        box.style.width = pressed ? '28px' : '36px';
        box.style.height = pressed ? '28px' : '36px';
        box.style.marginLeft = pressed ? '-14px' : '-18px';
        box.style.marginTop = pressed ? '-14px' : '-18px';
        box.style.borderColor = '#642B38';
        box.style.backgroundColor = 'rgba(217, 191, 165, 0.24)';
        box.style.borderRadius = '6px';
      } else {
        box.style.width = pressed ? '20px' : '24px';
        box.style.height = pressed ? '20px' : '24px';
        box.style.marginLeft = pressed ? '-10px' : '-12px';
        box.style.marginTop = pressed ? '-10px' : '-12px';
        box.style.borderColor = 'rgba(197, 154, 107, 0.72)';
        box.style.backgroundColor = 'rgba(217, 191, 165, 0.08)';
        box.style.borderRadius = '4px';
      }
    };

    const spawnRipple = (x: number, y: number) => {
      const host = rippleHostRef.current;
      if (!host) return;
      const el = document.createElement('span');
      Object.assign(el.style, {
        position: 'fixed',
        left: `${x}px`,
        top: `${y}px`,
        width: '26px',
        height: '26px',
        marginLeft: '-13px',
        marginTop: '-13px',
        borderRadius: '9999px',
        border: '2px solid #C59A6B',
        backgroundColor: 'rgba(100, 43, 56, 0.1)',
        pointerEvents: 'none',
        zIndex: '9998',
      });
      host.appendChild(el);
      const anim = el.animate(
        [
          { transform: 'scale(0.5)', opacity: 0.8 },
          { transform: 'scale(2.4)', opacity: 0 },
        ],
        { duration: 440, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' },
      );
      anim.onfinish = () => el.remove();
    };

    const resolveMode = (target: EventTarget | null) => {
      if (!(target instanceof HTMLElement)) {
        mode = 'default';
        return;
      }
      if (target.closest('input, textarea, select, [contenteditable="true"]')) {
        mode = 'input';
        return;
      }
      if (target.closest('a, button, [role="button"], label[for]')) {
        mode = 'interactive';
        return;
      }
      if (target.closest('.cursor-grab, .cursor-grabbing')) {
        mode = 'drag';
        return;
      }
      mode = 'default';
    };

    const spawnEmber = (x: number, y: number, now: number) => {
      if (mode === 'input' || sparkCount >= 22) return;
      const dist = Math.hypot(x - lastSparkX, y - lastSparkY);
      if (dist < 6 || now - lastSparkTs < 24) return;

      const host = rippleHostRef.current;
      if (!host) return;
      lastSparkX = x;
      lastSparkY = y;
      lastSparkTs = now;
      sparkCount += 1;

      const colors = ['#642B38', '#873F4C', '#C59A6B', '#D9BFA5'];
      const color = colors[Math.floor(Math.random() * colors.length)];
      const size = 5 + Math.random() * 4;
      const driftX = (Math.random() - 0.5) * 32;
      const driftY = -(18 + Math.random() * 28);

      const el = document.createElement('span');
      Object.assign(el.style, {
        position: 'fixed',
        left: `${x + 4}px`,
        top: `${y + 4}px`,
        width: `${size}px`,
        height: `${size}px`,
        marginLeft: `${-size / 2}px`,
        marginTop: `${-size / 2}px`,
        borderRadius: '1.5px',
        backgroundColor: color,
        boxShadow: `0 0 8px ${color}`,
        pointerEvents: 'none',
        zIndex: '9998',
        willChange: 'transform, opacity',
      });
      host.appendChild(el);

      const anim = el.animate(
        [
          { transform: 'translate3d(0, 0, 0) rotate(45deg) scale(1)', opacity: 0.95 },
          { transform: `translate3d(${driftX}px, ${driftY}px, 0) rotate(135deg) scale(0.15)`, opacity: 0 },
        ],
        { duration: 640, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', fill: 'forwards' },
      );
      anim.onfinish = () => {
        el.remove();
        sparkCount = Math.max(0, sparkCount - 1);
      };
    };

    const onMove = (e: MouseEvent) => {
      mx = e.clientX;
      my = e.clientY;
      if (!visible) {
        bx = mx;
        by = my;
        lastSparkX = mx;
        lastSparkY = my;
        visible = true;
      }
      resolveMode(e.target);
      applyVisuals();
      spawnEmber(mx, my, performance.now());
    };

    const onDown = (e: MouseEvent) => {
      pressed = true;
      applyVisuals();
      if (mode !== 'input') spawnRipple(e.clientX, e.clientY);
    };

    const onUp = () => {
      pressed = false;
      applyVisuals();
    };

    const onLeave = () => {
      visible = false;
      applyVisuals();
    };

    const onEnter = () => {
      visible = true;
      applyVisuals();
    };

    const tick = (now: number) => {
      const dt = Math.min((now - lastTs) / 1000, 0.05);
      lastTs = now;

      bx += (mx - bx) * 0.2;
      by += (my - by) * 0.2;

      // Rotate continuously around the arrow; stop & lock cleanly at nearest 45° diamond angle when hovering clickable!
      if (mode === 'interactive') {
        const nearestDiamond = Math.round((spinAngle - 45) / 90) * 90 + 45;
        spinAngle += (nearestDiamond - spinAngle) * Math.min(1, dt * 14);
      } else if (mode === 'default') {
        spinAngle += dt * 78;
      }

      if (arrowRef.current) {
        const scale = pressed ? 0.85 : mode === 'interactive' ? 1.1 : 1;
        const rot = mode === 'interactive' ? -4 : 0;
        arrowRef.current.style.transform = `translate3d(${mx}px, ${my}px, 0) scale(${scale}) rotate(${rot}deg)`;
      }
      if (boxRef.current) {
        boxRef.current.style.transform = `translate3d(${bx}px, ${by}px, 0) rotate(${spinAngle}deg)`;
      }
      if (dragPillRef.current) {
        dragPillRef.current.style.transform = `translate3d(${bx}px, ${by}px, 0)`;
      }

      rafId = window.requestAnimationFrame(tick);
    };

    window.addEventListener('mousemove', onMove, { passive: true });
    window.addEventListener('mousedown', onDown, { passive: true });
    window.addEventListener('mouseup', onUp, { passive: true });
    document.addEventListener('mouseleave', onLeave);
    document.addEventListener('mouseenter', onEnter);
    rafId = window.requestAnimationFrame(tick);

    return () => {
      document.body.classList.remove('has-custom-cursor');
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mousedown', onDown);
      window.removeEventListener('mouseup', onUp);
      document.removeEventListener('mouseleave', onLeave);
      document.removeEventListener('mouseenter', onEnter);
      window.cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <div aria-hidden="true" className="no-print pointer-events-none fixed inset-0 z-[9999] overflow-hidden">
      {/* Click Ripple */}
      <div ref={rippleHostRef} className="fixed inset-0 pointer-events-none" />

      {/* Continuously Rotating Champagne Diamond Box (stops & locks on clickable hover!) */}
      <div
        ref={boxRef}
        className="fixed top-0 left-0 border-[1.5px] opacity-0"
        style={{
          width: 24,
          height: 24,
          marginLeft: -12,
          marginTop: -12,
          borderRadius: 4,
          borderColor: 'rgba(197, 154, 107, 0.72)',
          transition:
            'width 180ms cubic-bezier(0.22,1,0.36,1), height 180ms cubic-bezier(0.22,1,0.36,1), margin 180ms cubic-bezier(0.22,1,0.36,1), border-radius 180ms ease, border-color 160ms ease, background-color 160ms ease, opacity 140ms ease',
          willChange: 'transform',
        }}
      />

      {/* Sculpted Editorial Oxblood Diamond-Arrow Nib */}
      <div
        ref={arrowRef}
        className="fixed top-0 left-0 opacity-0 origin-top-left"
        style={{
          marginLeft: -2,
          marginTop: -2,
          filter: 'drop-shadow(0 2px 6px rgba(41, 35, 38, 0.25))',
          transition: 'opacity 140ms ease',
          willChange: 'transform',
        }}
      >
        <svg width="24" height="26" viewBox="0 0 24 26" fill="none">
          <path
            d="M2.5 2L20.5 11.2L12.2 13.7L9.4 22.5L2.5 2Z"
            fill="#642B38"
            stroke="#FCFAF7"
            strokeWidth="1.4"
            strokeLinejoin="round"
          />
          <path
            d="M4.2 4.2L18.2 11.1L11.4 12.9L4.2 4.2Z"
            fill="#D9BFA5"
            fillOpacity="0.48"
          />
        </svg>
      </div>

      {/* Drag Pill over 3D Studio Canvas */}
      <div
        ref={dragPillRef}
        className="fixed top-0 left-0 -ml-10 -mt-4 h-8 px-3 rounded-full border-[1.5px] flex items-center justify-center opacity-0 shadow-card"
        style={{
          borderColor: '#642B38',
          backgroundColor: 'rgba(252, 250, 247, 0.94)',
          transition: 'opacity 150ms ease, background-color 150ms ease, color 150ms ease',
          willChange: 'transform',
        }}
      >
        <span ref={dragTextRef} className="font-mono text-[10px] font-bold tracking-[0.12em] whitespace-nowrap select-none">
          DRAG ↻
        </span>
      </div>
    </div>
  );
}
