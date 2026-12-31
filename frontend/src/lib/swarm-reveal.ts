// Swarm-Up Cursor Assembly Engine for the ProofFolio homepage.
// Pure vanilla TypeScript + requestAnimationFrame + IntersectionObserver + CSS.highlights.

type CursorTool = "arrow" | "cross" | "ibeam" | "resize" | "pen";

interface Point {
  x: number;
  y: number;
}

type Anchor =
  | { at: Point }
  | { el: HTMLElement; fx: number; fy: number; dx?: number; dy?: number }
  | { get: () => Point };

interface HandAction {
  t0: number;
  t1: number;
  from: Anchor;
  to: Anchor;
  tool: CursorTool;
  down?: boolean;
  aim?: boolean;
  bow?: number;
  ease?: (t: number) => number;
  path?: (progress: number, now: number) => Point;
}

interface HighlightLike {
  add: (range: AbstractRange) => void;
  delete: (range: AbstractRange) => void;
  clear: () => void;
}

interface HighlightCtorLike {
  new (...ranges: AbstractRange[]): HighlightLike;
}

interface HighlightRegistryLike {
  set: (name: string, highlight: HighlightLike) => void;
  delete: (name: string) => void;
}

interface ScheduledDriver {
  t0: number;
  t1: number;
  fn: (progress: number, now: number) => void;
  job: ActiveScope | null;
}

interface ScheduledEvent {
  t: number;
  fn: () => void;
  job: ActiveScope | null;
}

interface ActiveScope {
  events: Set<ScheduledEvent>;
  drivers: Set<ScheduledDriver>;
  hands: Set<Hand>;
  acts: WeakSet<HandAction>;
  boxes: Set<HTMLElement>;
  slips: Set<HTMLElement>;
  guides: Set<HTMLElement>;
}

interface TextLeaf {
  el: HTMLElement;
  chars: string[];
  rest: Range | null;
  nodes: Text[];
  shown: number;
  withHand: boolean;
  framed: boolean;
  isHeading: boolean;
  hasHighlight: boolean;
  shortLabel: boolean;
}

interface CounterSpec {
  el: HTMLElement;
  targetStr: string;
  targetNum: number;
  fromNum: number;
  major: boolean;
  inStage: boolean;
}

interface BarSpec {
  el: HTMLElement;
  targetWidth: string;
  targetPct: number;
}

interface ChartPlan {
  wrap: HTMLElement;
  gridLines: SVGLineElement[];
  refPaths: SVGGeometryElement[];
  primaryCurves: SVGGeometryElement[];
  dots: SVGCircleElement[];
  labels: SVGTextElement[];
  areas: HTMLElement[];
}

interface SectionPlan {
  frames: HTMLElement[];
  leaves: TextLeaf[];
  counts: CounterSpec[];
  bars: BarSpec[];
  lights: HTMLElement[];
  charts: ChartPlan[];
}

interface BucketData {
  frames: HTMLElement[];
  leaves: TextLeaf[];
  counts: CounterSpec[];
  bars: BarSpec[];
  lights: HTMLElement[];
  charts: ChartPlan[];
}

interface KeyStep {
  t: number;
  n: number;
  extra: string;
}

type BucketChild =
  | { kind: "frame"; frame: HTMLElement; el: HTMLElement }
  | { kind: "leaf"; leaf: TextLeaf; el: HTMLElement }
  | { kind: "bar"; bar: BarSpec; el: HTMLElement }
  | { kind: "count"; count: CounterSpec; el: HTMLElement }
  | { kind: "chart"; chart: ChartPlan; el: HTMLElement };

const CAST_COLORS = [
  "var(--c-blue)",
  "var(--c-red)",
  "var(--c-green)",
  "var(--c-ochre)",
  "var(--c-violet)",
  "var(--c-pink)",
  "var(--c-rust)",
  "var(--c-pine)",
] as const;

const CAST_NAMES = [
  "Ada",
  "Leo",
  "Mia",
  "Kai",
  "Zoe",
  "Max",
  "Ivy",
  "Sam",
] as const;

const TOOL_SVG: Record<CursorTool, string> = {
  arrow: `<path class="rv-body" d="M2 2L14 6.7L8.7 8.7L6.7 14Z"/>`,
  cross: `<path class="rv-rim" d="M8 2.5V13.5M2.5 8H13.5"/><circle class="rv-rim" cx="8" cy="8" r="2.7"/><path class="rv-ink" d="M8 2.5V13.5M2.5 8H13.5"/><circle class="rv-ink" cx="8" cy="8" r="2.7"/>`,
  ibeam: `<path class="rv-rim" d="M6 2.5H10M6 13.5H10M8 2.5V13.5"/><path class="rv-ink" d="M6 2.5H10M6 13.5H10M8 2.5V13.5"/>`,
  resize: `<path class="rv-rim" d="M4 4L12 12M4 4V7.5M4 4H7.5M12 12V8.5M12 12H8.5"/><path class="rv-ink" d="M4 4L12 12M4 4V7.5M4 4H7.5M12 12V8.5M12 12H8.5"/>`,
  pen: `<path class="rv-body" d="M2 14L3.3 10L10.6 2.7L13.3 5.4L6 12.7Z"/>`,
};

const TOOL_HOTSPOT: Record<CursorTool, Point> = {
  arrow: { x: 2, y: 2 },
  cross: { x: 8, y: 8 },
  ibeam: { x: 8, y: 8 },
  resize: { x: 8, y: 8 },
  pen: { x: 2, y: 14 },
};

const DEFAULT_HEADING = Math.atan2(-1, -1);

const TIMING = {
  fontWaitMaxMs: 360,
  splashDurationMs: 850,
  heroStartMs: 720,
  travelSpeed: 0.48,
  newHandPenaltyMs: 120,
  frameStaggerMs: 100,
  frameBoxLingerMs: 320,
  textBoxLingerMs: 240,
  boxRemoveAfterFadeMs: 650,
  guideLingerMs: 380,
  guideRemoveAfterFadeMs: 500,
  countDurationMs: 950,
  barFillDurationMs: 620,
  lineTraceDurationMs: 880,
  headingResizeDurationMs: 380,
  headingStartScale: 0.46,
  taskGapMs: 35,
  idleRetireMs: 1600,
  scrollRetireMs: 200,
} as const;

const HIGHLIGHT_NAME = "rv-untyped";
const KEYBOARD_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890"];

// Smooth quintic-biased curve matching tactile pointer motion
function easePointer(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  const u = Math.pow(c, 0.86);
  return u * u * u * (10 - 15 * u + 6 * u * u);
}

function easeOutQuart(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return 1 - Math.pow(1 - c, 4);
}

function easeInOutSine(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return 0.5 - Math.cos(Math.PI * c) / 2;
}

function gaussianRandom(): number {
  return (
    Math.sqrt(-2 * Math.log(Math.random() || 1e-9)) *
    Math.cos(2 * Math.PI * Math.random())
  );
}

function settlePause(): number {
  return Math.min(85, Math.max(35, Math.exp(Math.log(60) + 0.32 * gaussianRandom())));
}

function travelMs(
  dist: number,
  targetSize: number,
  speed: number = TIMING.travelSpeed,
): number {
  return (130 + 145 * Math.log2(dist / Math.max(targetSize, 8) + 1)) * speed;
}

function frameDragMs(w: number, h: number): number {
  return Math.min(
    520,
    Math.max(220, 140 + 80 * Math.log2(Math.hypot(w, h) / 24 + 1)),
  );
}

function parseCounterParts(targetStr: string): {
  num: number;
  decimals: number;
  padLen: number;
  suffix: string;
} {
  const match = targetStr.trim().match(/^(-?\d+(?:\.\d+)?)(.*)$/);
  if (!match) {
    return { num: 0, decimals: 0, padLen: 0, suffix: "" };
  }
  const numPart = match[1];
  const suffix = match[2] ?? "";
  const decimals = numPart.includes(".") ? numPart.split(".")[1].length : 0;
  const intPart = numPart.split(".")[0].replace("-", "");
  const padLen = intPart.length > 1 && intPart.startsWith("0") ? intPart.length : 0;
  return {
    num: Number.parseFloat(numPart),
    decimals,
    padLen,
    suffix,
  };
}

function formatCounterValue(val: number, targetStr: string): string {
  const { decimals, padLen, suffix } = parseCounterParts(targetStr);
  const fixed = decimals > 0 ? val.toFixed(decimals) : String(Math.round(val));
  if (padLen > 0 && decimals === 0) {
    return `${fixed.padStart(padLen, "0")}${suffix}`;
  }
  return `${fixed}${suffix}`;
}

function nearbyTypoChar(ch: string): string | null {
  const lower = ch.toLowerCase();
  for (const row of KEYBOARD_ROWS) {
    const idx = row.indexOf(lower);
    if (idx < 0) continue;
    const neighborIdx =
      idx === 0
        ? 1
        : idx === row.length - 1
          ? idx - 1
          : idx + (Math.random() < 0.5 ? -1 : 1);
    return ch === lower ? row[neighborIdx] : row[neighborIdx].toUpperCase();
  }
  return null;
}

function buildTypingSchedule(
  chars: string[],
  baseCharMs: number,
  maxDurationMs: number,
  allowTypo: boolean,
): KeyStep[] {
  const charDelay = (idx: number): number => {
    if (chars[idx] === "") return 0;
    const prev = chars[idx - 1] ?? " ";
    let ms = Math.exp(Math.log(baseCharMs) + 0.34 * gaussianRandom());
    if (/\s/.test(prev)) ms *= 1.45;
    if (/[,.;:!?]/.test(prev)) ms *= 1.8;
    if (/[A-Z]/.test(chars[idx])) ms *= 1.18;
    return ms;
  };

  const steps: KeyStep[] = [];
  let t = 0;
  let typoUsed = false;

  for (let i = 0; i < chars.length; i += 1) {
    const shouldTypo =
      allowTypo &&
      !typoUsed &&
      i > Math.min(12, Math.floor(chars.length * 0.2)) &&
      i < chars.length - 6 &&
      Math.random() < 0.035;

    const wrong = shouldTypo ? nearbyTypoChar(chars[i]) : null;
    if (wrong) {
      typoUsed = true;
      let extra = wrong;
      t += charDelay(i);
      steps.push({ t, n: i, extra });

      const extraCount = 1 + Math.floor(Math.random() * 2);
      for (let k = 1; k <= extraCount && i + k < chars.length; k += 1) {
        extra += chars[i + k];
        t += charDelay(i + k);
        steps.push({ t, n: i, extra });
      }

      t += 230 + Math.random() * 160;
      while (extra.length > 0) {
        extra = extra.slice(0, -1);
        t += 68 + Math.random() * 35;
        steps.push({ t, n: i, extra });
      }
      t += 105;
    }

    t += charDelay(i);
    steps.push({ t, n: i + 1, extra: "" });
  }

  if (t > maxDurationMs && t > 0) {
    const scale = maxDurationMs / t;
    return steps.map((s) => ({ ...s, t: s.t * scale }));
  }
  return steps;
}

function getHighlightSupport(): {
  registry: HighlightRegistryLike;
  Ctor: HighlightCtorLike;
} | null {
  if (typeof CSS === "undefined" || typeof window === "undefined") return null;
  const cssAny = CSS as unknown as { highlights?: HighlightRegistryLike };
  const winAny = window as unknown as { Highlight?: HighlightCtorLike };
  if (cssAny.highlights && typeof winAny.Highlight === "function") {
    return { registry: cssAny.highlights, Ctor: winAny.Highlight };
  }
  return null;
}

function resolveAnchor(anchor: Anchor): Point {
  if ("at" in anchor) return anchor.at;
  if ("get" in anchor) return anchor.get();
  const r = anchor.el.getBoundingClientRect();
  return {
    x: r.left + r.width * anchor.fx + (anchor.dx ?? 0),
    y: r.top + r.height * anchor.fy + (anchor.dy ?? 0),
  };
}

function offsetAnchor(anchor: Anchor, dx: number, dy: number): Anchor {
  if ("el" in anchor) {
    return { ...anchor, dx: (anchor.dx ?? 0) + dx, dy: (anchor.dy ?? 0) + dy };
  }
  if ("at" in anchor) {
    return { at: { x: anchor.at.x + dx, y: anchor.at.y + dy } };
  }
  return {
    get: () => {
      const p = anchor.get();
      return { x: p.x + dx, y: p.y + dy };
    },
  };
}

function nearestEdgePoint(p: Point): Point {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const distances = [p.x, vw - p.x, p.y, vh - p.y];
  const minIdx = distances.indexOf(Math.min(...distances));
  const cx = Math.min(Math.max(p.x, 0), vw);
  const cy = Math.min(Math.max(p.y, 0), vh);
  return [
    { x: -38, y: cy },
    { x: vw + 38, y: cy },
    { x: cx, y: -38 },
    { x: cx, y: vh + 38 },
  ][minIdx];
}

// Strict 5–8 cursor pool across viewports
function maxActiveHands(): number {
  const area = window.innerWidth * window.innerHeight;
  return Math.round(Math.min(Math.max(area / 160000, 5), 8));
}

class Hand {
  el: HTMLDivElement;
  iconWrap: HTMLDivElement;
  acts: HandAction[] = [];
  free: number;
  at: Anchor;
  pos: Point;
  tool: CursorTool | null = null;
  down = false;
  named = false;
  aim = false;
  heading = DEFAULT_HEADING;

  constructor(container: HTMLElement, index: number, startPos: Point, now: number) {
    const color = CAST_COLORS[index % CAST_COLORS.length];
    const name = CAST_NAMES[index % CAST_NAMES.length];

    this.el = document.createElement("div");
    this.el.className = "rv-cursor is-visible";
    this.el.style.setProperty("--cursor-color", color);

    this.iconWrap = document.createElement("div");
    this.iconWrap.className = "rv-cursor-icon";

    const tag = document.createElement("span");
    tag.className = "rv-tag";
    tag.textContent = name;
    tag.style.rotate = `${((Math.random() - 0.5) * 7).toFixed(1)}deg`;

    this.el.append(this.iconWrap, tag);
    container.appendChild(this.el);

    this.pos = startPos;
    this.at = { at: startPos };
    this.free = now;
    this.setTool("arrow");
    this.place(startPos);
  }

  setTool(next: CursorTool) {
    if (next === this.tool) return;
    this.tool = next;
    this.el.dataset.tool = next;
    this.iconWrap.innerHTML = `<svg class="rv-cursor-svg" viewBox="0 0 16 16" aria-hidden="true">${TOOL_SVG[next]}</svg>`;
    const hs = TOOL_HOTSPOT[next];
    this.iconWrap.style.transformOrigin = `${hs.x}px ${hs.y}px`;
  }

  setDown(down: boolean) {
    if (down === this.down) return;
    this.down = down;
    this.el.classList.toggle("is-down", down);
  }

  setNamed(named: boolean) {
    if (named === this.named) return;
    this.named = named;
    this.el.classList.toggle("is-named", named);
  }

  place(p: Point) {
    const tool = this.tool ?? "arrow";
    const dx = p.x - this.pos.x;
    const dy = p.y - this.pos.y;

    if (!this.aim) {
      this.heading = DEFAULT_HEADING;
    } else if (Math.hypot(dx, dy) > 0.8) {
      const targetAngle = Math.atan2(dy, dx);
      this.heading +=
        Math.atan2(
          Math.sin(targetAngle - this.heading),
          Math.cos(targetAngle - this.heading),
        ) * 0.25;
    }

    this.pos = p;
    const hs = TOOL_HOTSPOT[tool];
    const rot = tool === "arrow" ? this.heading - DEFAULT_HEADING : 0;
    this.el.style.transform = `translate3d(${(p.x - hs.x).toFixed(1)}px, ${(p.y - hs.y).toFixed(1)}px, 0)`;
    this.iconWrap.style.rotate =
      Math.abs(rot) > 0.005 ? `${rot.toFixed(3)}rad` : "";
  }

  update(now: number) {
    while (this.acts.length > 1 && this.acts[0].t1 < now) {
      this.acts.shift();
    }
    const act =
      this.acts.find((a) => now < a.t1) ?? this.acts[this.acts.length - 1];
    if (!act) return;

    this.setTool(act.tool);
    const active = now >= act.t0 && now < act.t1;
    this.setDown(Boolean(act.down) && active);
    this.aim = Boolean(act.aim) && active;

    const rawT = Math.min(
      Math.max((now - act.t0) / Math.max(act.t1 - act.t0, 1), 0),
      1,
    );
    if (act.path) {
      this.place(act.path(rawT, now));
      return;
    }

    const from = resolveAnchor(act.from);
    const to = resolveAnchor(act.to);
    const c = act.ease ? act.ease(rawT) : easePointer(rawT);
    const lx = to.x - from.x;
    const ly = to.y - from.y;
    const bow = (act.bow ?? 0) * Math.sin(Math.PI * c);
    this.place({
      x: from.x + lx * c - ly * bow,
      y: from.y + ly * c + lx * bow,
    });
  }
}

function pushAction(
  hand: Hand,
  act: HandAction,
  scope: ActiveScope | null,
) {
  hand.acts.push(act);
  scope?.acts.add(act);
}

function scheduleHumanMove(
  hand: Hand,
  target: Anchor,
  startTime: number,
  targetSize: number,
  endTool: CursorTool,
  scope: ActiveScope | null,
): number {
  const fromPt = resolveAnchor(hand.at);
  const toPt = resolveAnchor(target);
  const dist = Math.hypot(toPt.x - fromPt.x, toPt.y - fromPt.y);

  if (dist < 2) {
    hand.at = target;
    return startTime;
  }

  // Short hops stay crisp without overshoot
  if (dist < 56) {
    const dur = travelMs(dist, targetSize);
    const t1 = startTime + dur;
    const bow = (Math.random() < 0.5 ? -1 : 1) * 0.04;
    pushAction(
      hand,
      {
        t0: startTime,
        t1,
        from: hand.at,
        to: target,
        tool: endTool,
        bow,
      },
      scope,
    );
    hand.at = target;
    return t1;
  }

  // Longer moves get a bowed trajectory + subtle human micro-overshoot & settle
  const overshootFactor =
    (Math.random() < 0.72 ? 1 : -0.5) * (0.015 + Math.random() * 0.035);
  const lateralJitter = Math.min(dist * 0.03, 14) * (Math.random() - 0.5);
  const ux = (toPt.x - fromPt.x) / dist;
  const uy = (toPt.y - fromPt.y) / dist;
  const dx = -ux * dist * overshootFactor - uy * lateralJitter;
  const dy = -uy * dist * overshootFactor + ux * lateralJitter;
  const overAnchor = offsetAnchor(target, dx, dy);
  const bow = (Math.random() < 0.5 ? -1 : 1) * (0.025 + Math.random() * 0.045);

  const t1 = startTime + travelMs(dist, targetSize);
  pushAction(
    hand,
    {
      t0: startTime,
      t1,
      from: hand.at,
      to: overAnchor,
      tool: "arrow",
      bow,
    },
    scope,
  );

  const corrDist = Math.hypot(dx, dy);
  if (corrDist < 1.5) {
    hand.at = target;
    return t1;
  }

  const t2 = t1 + travelMs(corrDist, targetSize) * 0.75;
  pushAction(
    hand,
    {
      t0: t1,
      t1: t2,
      from: overAnchor,
      to: target,
      tool: endTool,
      bow: bow * 0.25,
    },
    scope,
  );
  hand.at = target;
  return t2;
}

function isExcludedNode(el: Element): boolean {
  return Boolean(
    el.closest(
      "svg, script, style, noscript, input, textarea, select, [data-count], [data-instant]",
    ),
  );
}

function isInlineOnlyContainer(el: HTMLElement): boolean {
  if (el.children.length === 0) return true;
  if (isExcludedNode(el)) return false;
  for (const child of Array.from(el.children)) {
    if (!(child instanceof HTMLElement)) return false;
    if (child.hasAttribute("data-frame") || child.hasAttribute("data-count")) {
      return false;
    }
    const tag = child.tagName.toLowerCase();
    const inlineTags = new Set([
      "span",
      "code",
      "strong",
      "em",
      "b",
      "i",
      "sub",
      "sup",
      "small",
    ]);
    if (!inlineTags.has(tag)) return false;
    if (!isInlineOnlyContainer(child)) return false;
  }
  return true;
}

function collectTextNodes(el: HTMLElement): Text[] {
  const nodes: Text[] = [];
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  let cur = walker.nextNode();
  while (cur) {
    if (cur.textContent && cur.textContent.length > 0) {
      nodes.push(cur as Text);
    }
    cur = walker.nextNode();
  }
  return nodes;
}

function setLeafShown(
  leaf: TextLeaf,
  count: number,
  highlightSet: HighlightLike | null,
) {
  if (count === leaf.shown) return;
  const wasZero = leaf.shown === 0;
  leaf.shown = count;
  const done = count >= leaf.chars.length;

  if (leaf.rest && highlightSet) {
    if (wasZero && count > 0) {
      leaf.el.classList.remove("rv-pending");
      if (!done) {
        highlightSet.add(leaf.rest);
      }
    }
    if (done) {
      leaf.el.classList.remove("rv-pending");
      highlightSet.delete(leaf.rest);
      return;
    }
    let remaining = leaf.chars.slice(0, count).join("").length;
    for (let i = 0; i < leaf.nodes.length; i += 1) {
      const node = leaf.nodes[i];
      if (remaining < node.length || i === leaf.nodes.length - 1) {
        leaf.rest.setStart(node, Math.min(remaining, node.length));
        break;
      }
      remaining -= node.length;
    }
  } else {
    if (wasZero && count > 0) {
      leaf.el.classList.remove("rv-pending");
    }
    leaf.el.style.clipPath = done
      ? ""
      : `inset(0 ${((1 - count / Math.max(leaf.chars.length, 1)) * 100).toFixed(1)}% 0 0)`;
  }
}

export function initSwarmReveal(root: HTMLElement): () => void {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return () => {};
  }

  const docEl = document.documentElement;
  const reducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)",
  ).matches;
  const splashEl = root.querySelector<HTMLElement>("[data-splash-emblem]");

  if (reducedMotion) {
    docEl.classList.remove("is-preparing");
    if (splashEl) {
      splashEl.classList.remove("is-active");
      splashEl.classList.add("is-done");
    }
    root
      .querySelectorAll<HTMLElement>("[data-highlight], .chart-area")
      .forEach((el) => {
        el.classList.add("is-lit");
      });
    return () => {};
  }

  // Ensure sections stay hidden during initial font prep (also covers SPA navigation to /)
  docEl.classList.add("is-preparing");

  let destroyed = false;
  const highlightSupport = getHighlightSupport();
  const highlightSet = highlightSupport ? new highlightSupport.Ctor() : null;

  if (highlightSupport && highlightSet) {
    highlightSupport.registry.set(HIGHLIGHT_NAME, highlightSet);
  }

  root.classList.add("swarm-active");

  const handsOverlay = document.createElement("div");
  handsOverlay.className = "rv-hands";
  handsOverlay.setAttribute("aria-hidden", "true");
  document.body.appendChild(handsOverlay);

  const activeHands: Hand[] = [];
  const exitingHands: { hand: Hand; removeAt: number }[] = [];
  const splashHands: Hand[] = [];
  const idleSince = new Map<Hand, number>();
  const events: ScheduledEvent[] = [];
  const drivers: ScheduledDriver[] = [];
  const timers = new Set<number>();

  let nextCastIdx = 0;
  let rafId = 0;
  let loopRunning = false;
  let currentScope: ActiveScope | null = null;
  let heroStartAt = 0;
  let splashPeelAt = 0;
  let lastScrollAt = -Infinity;

  const sectionEls = Array.from(
    root.querySelectorAll<HTMLElement>("[data-section]"),
  );
  const heroSection =
    sectionEls.find((s) => s.hasAttribute("data-hero")) ??
    sectionEls.find((s) => !s.matches("header, footer")) ??
    sectionEls[0];

  const plans = new Map<HTMLElement, SectionPlan>();
  const liveScopes = new Map<HTMLElement, ActiveScope>();
  const pendingSectionTimers = new Map<HTMLElement, number>();
  const sectionLayers = new Map<HTMLElement, HTMLDivElement>();
  const finishedSections = new Set<HTMLElement>();

  function scheduleTimeout(fn: () => void, ms: number): number {
    const id = window.setTimeout(() => {
      timers.delete(id);
      if (!destroyed) fn();
    }, ms);
    timers.add(id);
    return id;
  }

  function ensureLoop() {
    if (destroyed || loopRunning) return;
    loopRunning = true;
    rafId = window.requestAnimationFrame(tick);
  }

  function addEvent(t: number, fn: () => void) {
    const ev: ScheduledEvent = { t, fn, job: currentScope };
    events.push(ev);
    currentScope?.events.add(ev);
    ensureLoop();
  }

  function addDriver(
    t0: number,
    t1: number,
    fn: (progress: number, now: number) => void,
  ) {
    const drv: ScheduledDriver = { t0, t1, fn, job: currentScope };
    drivers.push(drv);
    currentScope?.drivers.add(drv);
    ensureLoop();
  }

  function acquireHand(
    targetPt: Point,
    desiredStart: number,
    exclude: Hand[] = [],
  ): Hand {
    const now = performance.now();
    let bestHand: Hand | null = null;
    let bestArrival = Infinity;

    for (const h of activeHands) {
      if (exclude.includes(h)) continue;
      const curPt = resolveAnchor(h.at);
      const arrival =
        Math.max(h.free, now) +
        travelMs(Math.hypot(targetPt.x - curPt.x, targetPt.y - curPt.y), 24);
      if (arrival < bestArrival) {
        bestHand = h;
        bestArrival = arrival;
      }
    }

    const cap = maxActiveHands();
    if (activeHands.length < cap) {
      const edgePt = nearestEdgePoint(targetPt);
      const edgeTravel = travelMs(
        Math.hypot(targetPt.x - edgePt.x, targetPt.y - edgePt.y),
        24,
      );
      const spawnArrival = Math.max(now, desiredStart - edgeTravel) + edgeTravel;

      if (
        !bestHand ||
        spawnArrival + TIMING.newHandPenaltyMs <
          Math.max(bestArrival, desiredStart)
      ) {
        const hand = new Hand(handsOverlay, nextCastIdx++, edgePt, now);
        activeHands.push(hand);
        bestHand = hand;
      }
    }

    const chosen = bestHand ?? (exclude.length > 0 ? acquireHand(targetPt, desiredStart) : null);
    if (!chosen) {
      throw new Error("No cursor hand available in swarm pool.");
    }
    idleSince.delete(chosen);
    currentScope?.hands.add(chosen);
    return chosen;
  }

  function reuseOrAcquireHand(
    preferredHand: Hand | null,
    targetPt: Point,
    desiredStart: number,
  ): Hand {
    if (preferredHand && activeHands.includes(preferredHand)) {
      idleSince.delete(preferredHand);
      currentScope?.hands.add(preferredHand);
      return preferredHand;
    }
    return acquireHand(targetPt, desiredStart);
  }

  function queueMove(
    hand: Hand,
    target: Anchor,
    desiredStart: number,
    targetSize: number,
    tool: CursorTool = "arrow",
  ): number {
    const now = performance.now();
    const fromPt = resolveAnchor(hand.at);
    const toPt = resolveAnchor(target);
    const dist = Math.hypot(toPt.x - fromPt.x, toPt.y - fromPt.y);
    const plannedStart = Math.max(
      hand.free,
      now,
      desiredStart - travelMs(dist, targetSize) * 1.05,
    );
    const end = scheduleHumanMove(
      hand,
      target,
      plannedStart,
      targetSize,
      tool,
      currentScope,
    );
    hand.free = end;
    return end;
  }

  function queueHold(
    hand: Hand,
    t0: number,
    t1: number,
    tool: CursorTool,
    down = false,
  ) {
    pushAction(
      hand,
      { t0, t1, from: hand.at, to: hand.at, tool, down },
      currentScope,
    );
    hand.free = Math.max(hand.free, t1);
  }

  function queueDrag(
    hand: Hand,
    target: Anchor,
    t0: number,
    t1: number,
    tool: CursorTool,
    down = false,
    ease?: (t: number) => number,
  ) {
    pushAction(
      hand,
      {
        t0,
        t1,
        from: hand.at,
        to: target,
        tool,
        down,
        ease,
        bow: 0,
      },
      currentScope,
    );
    hand.at = target;
    hand.free = Math.max(hand.free, t1);
  }

  function retireHand(hand: Hand, now: number, immediate = false) {
    const idx = activeHands.indexOf(hand);
    if (idx !== -1) activeHands.splice(idx, 1);
    idleSince.delete(hand);

    if (immediate) {
      hand.el.remove();
      return;
    }

    const fromPt = hand.pos;
    const edgePt = nearestEdgePoint(fromPt);
    const dist = Math.hypot(edgePt.x - fromPt.x, edgePt.y - fromPt.y);
    const end = now + travelMs(dist, 40) * 1.05;
    hand.setDown(false);
    hand.setNamed(false);
    hand.acts = [
      {
        t0: now,
        t1: end,
        from: { at: fromPt },
        to: { at: edgePt },
        tool: "arrow",
        bow: 0.05 * (Math.random() < 0.5 ? -1 : 1),
      },
    ];
    exitingHands.push({ hand, removeAt: end + 40 });
  }

  function tick(now: number) {
    if (destroyed) {
      loopRunning = false;
      return;
    }

    for (let i = events.length - 1; i >= 0; i -= 1) {
      if (events[i].t > now) continue;
      const ev = events[i];
      events.splice(i, 1);
      ev.job?.events.delete(ev);
      ev.fn();
    }

    for (let i = drivers.length - 1; i >= 0; i -= 1) {
      const drv = drivers[i];
      if (now < drv.t0) continue;
      const p = Math.min((now - drv.t0) / Math.max(drv.t1 - drv.t0, 1), 1);
      drv.fn(p, now);
      if (p >= 1) {
        drivers.splice(i, 1);
        drv.job?.drivers.delete(drv);
      }
    }

    // Update active hands & keep finished cursors calmly available for reuse
    for (let i = activeHands.length - 1; i >= 0; i -= 1) {
      const hand = activeHands[i];
      hand.update(now);

      const lastEnd = Math.max(
        hand.free,
        hand.acts[hand.acts.length - 1]?.t1 ?? 0,
      );
      if (lastEnd > now) continue;

      if (!idleSince.has(hand)) {
        idleSince.set(hand, lastEnd);
        hand.setDown(false);
        hand.setNamed(false);
        hand.acts.push({
          t0: now,
          t1: now + 1,
          from: hand.at,
          to: hand.at,
          tool: "arrow",
        });
      }

      const idleStart = idleSince.get(hand)!;
      const outOfView =
        hand.pos.x < -8 ||
        hand.pos.y < -8 ||
        hand.pos.x > window.innerWidth + 8 ||
        hand.pos.y > window.innerHeight + 8;

      const scrolledRecently =
        now - lastScrollAt < TIMING.scrollRetireMs && now - idleStart > 180;
      if (
        now - idleStart > TIMING.idleRetireMs ||
        outOfView ||
        scrolledRecently
      ) {
        retireHand(hand, now, outOfView || scrolledRecently);
      }
    }

    for (let i = exitingHands.length - 1; i >= 0; i -= 1) {
      const item = exitingHands[i];
      item.hand.update(now);
      if (now >= item.removeAt) {
        item.hand.el.remove();
        exitingHands.splice(i, 1);
      }
    }

    if (
      events.length > 0 ||
      drivers.length > 0 ||
      activeHands.length > 0 ||
      exitingHands.length > 0
    ) {
      rafId = window.requestAnimationFrame(tick);
    } else {
      loopRunning = false;
    }
  }

  function createSelectionBox(
    layer: HTMLDivElement,
    variant: "frame" | "text" = "frame",
  ) {
    const box = document.createElement("div");
    box.className = variant === "text" ? "rv-box rv-text" : "rv-box";
    box.style.display = "none";

    for (const corner of ["tl", "tr", "bl", "br"] as const) {
      const handle = document.createElement("span");
      handle.className = `rv-handle rv-handle--${corner}`;
      box.appendChild(handle);
    }

    const badge = document.createElement("span");
    badge.className = "rv-badge";
    box.appendChild(badge);
    layer.appendChild(box);
    currentScope?.boxes.add(box);
    return { box, badge };
  }

  function positionBox(
    section: HTMLElement,
    box: HTMLDivElement,
    left: number,
    top: number,
    width: number,
    height: number,
  ) {
    const sr = section.getBoundingClientRect();
    box.style.display = "";
    box.style.left = `${(left - sr.left).toFixed(1)}px`;
    box.style.top = `${(top - sr.top).toFixed(1)}px`;
    box.style.width = `${Math.max(1, width).toFixed(1)}px`;
    box.style.height = `${Math.max(1, height).toFixed(1)}px`;
  }

  function slowFadeRemoveBox(box: HTMLElement) {
    if (!box.isConnected) return;
    box.classList.add("is-fading");
    scheduleTimeout(() => {
      if (box.isConnected) box.remove();
    }, TIMING.boxRemoveAfterFadeMs);
  }

  function fadeRemoveGuide(guide: HTMLElement) {
    if (!guide.isConnected) return;
    guide.classList.add("is-fading");
    scheduleTimeout(() => {
      if (guide.isConnected) guide.remove();
    }, TIMING.guideRemoveAfterFadeMs);
  }

  function flushScope(scope: ActiveScope) {
    const now = performance.now();

    for (const drv of scope.drivers) {
      const idx = drivers.indexOf(drv);
      if (idx !== -1) drivers.splice(idx, 1);
      drv.fn(1, now);
    }
    scope.drivers.clear();

    const sortedEvents = Array.from(scope.events).sort((a, b) => a.t - b.t);
    for (const ev of sortedEvents) {
      const idx = events.indexOf(ev);
      if (idx !== -1) events.splice(idx, 1);
    }
    scope.events.clear();
    for (const ev of sortedEvents) {
      ev.fn();
    }

    for (const box of scope.boxes) {
      if (box.isConnected) box.remove();
    }
    scope.boxes.clear();

    for (const slip of scope.slips) {
      if (slip.isConnected) slip.remove();
    }
    scope.slips.clear();

    for (const guide of scope.guides) {
      if (guide.isConnected) guide.remove();
    }
    scope.guides.clear();

    // Only strip actions belonging to this flushed scope; preserve queued work for other visible sections
    for (const hand of scope.hands) {
      if (!activeHands.includes(hand)) continue;
      const firstIdx = hand.acts.findIndex((a) => scope.acts.has(a));
      if (firstIdx !== -1) {
        const lastIdx = hand.acts.findLastIndex((a) => scope.acts.has(a));
        hand.acts.splice(firstIdx, lastIdx - firstIdx + 1);
        const prev = hand.acts[firstIdx - 1];
        const next = hand.acts[firstIdx];
        const anchor: Anchor = prev?.to ?? { at: hand.pos };
        if (next) {
          if (next.from !== next.to) next.from = anchor;
        } else {
          hand.at = anchor;
          hand.free = Math.max(prev?.t1 ?? now, now);
          hand.setDown(false);
          hand.setNamed(false);
          hand.setTool("arrow");
        }
      }
      if (now - lastScrollAt < 350 && hand.acts.length === 0) {
        retireHand(hand, now, true);
      }
    }
    scope.hands.clear();
  }

  function prepareSection(section: HTMLElement): SectionPlan {
    const frames = Array.from(section.querySelectorAll<HTMLElement>("[data-frame]"));
    frames.forEach((f) => f.classList.add("rv-hidden"));

    const counts: CounterSpec[] = Array.from(
      section.querySelectorAll<HTMLElement>("[data-count]"),
    ).map((el) => {
      const targetStr = el.dataset.count ?? el.textContent ?? "0";
      const { num: targetNum } = parseCounterParts(targetStr);
      const fromRaw = el.dataset.countFrom;
      const fromNum = fromRaw !== undefined ? Number.parseFloat(fromRaw) : 0;

      el.style.display = "inline-block";
      const targetW = el.getBoundingClientRect().width;
      el.textContent = formatCounterValue(fromNum, targetStr);
      const fromW = el.getBoundingClientRect().width;
      const maxW = Math.ceil(Math.max(targetW, fromW));
      if (maxW > 0) {
        el.style.minWidth = `${maxW}px`;
      }

      const inStage = Boolean(el.closest(".stage-ui"));
      const major = Boolean(
        !inStage && el.closest("article") && !el.closest("ul") && maxW >= 26,
      );
      return { el, targetStr, targetNum, fromNum, major, inStage };
    });

    const bars: BarSpec[] = Array.from(
      section.querySelectorAll<HTMLElement>("[data-bar]"),
    ).map((el) => {
      const targetWidth = el.dataset.bar ?? el.style.width ?? "100%";
      const targetPct = Number.parseFloat(targetWidth) || 100;
      el.style.width = "0%";
      return { el, targetWidth, targetPct };
    });

    const lights = Array.from(
      section.querySelectorAll<HTMLElement>("[data-highlight]"),
    );

    const charts: ChartPlan[] = [];
    section.querySelectorAll<HTMLElement>("[data-line]").forEach((wrap) => {
      const gridLines = Array.from(wrap.querySelectorAll<SVGLineElement>("line"));
      const allPaths = Array.from(wrap.querySelectorAll<SVGPathElement>("path"));
      const areas = Array.from(wrap.querySelectorAll<HTMLElement>(".chart-area"));
      const refPaths: SVGGeometryElement[] = [];
      const primaryCurves: SVGGeometryElement[] = [];

      for (const p of allPaths) {
        if (p.classList.contains("chart-area")) continue;
        if (p.hasAttribute("stroke-dasharray")) {
          p.style.clipPath = "inset(0 100% 0 0)";
          refPaths.push(p);
        } else {
          p.style.clipPath = "inset(0 100% 0 0)";
          primaryCurves.push(p);
        }
      }

      gridLines.forEach((l) => {
        l.style.clipPath = "inset(0 100% 0 0)";
      });

      const dots = Array.from(wrap.querySelectorAll<SVGCircleElement>("circle"));
      dots.forEach((d) => {
        d.style.opacity = "0";
        d.style.transform = "scale(0.15)";
      });

      const labels = Array.from(wrap.querySelectorAll<SVGTextElement>("text"));
      labels.forEach((t) => {
        t.style.opacity = "0";
        t.style.transform = "translateY(4px)";
      });

      charts.push({
        wrap,
        gridLines,
        refPaths,
        primaryCurves,
        dots,
        labels,
        areas,
      });
    });

    const leaves: TextLeaf[] = [];
    const seenElements = new Set<HTMLElement>();

    const candidates = Array.from(
      section.querySelectorAll<HTMLElement>(
        "h1, h2, h3, p, li, blockquote, a, button, span, div",
      ),
    );

    for (const el of candidates) {
      if (seenElements.has(el)) continue;
      if (isExcludedNode(el)) continue;
      if (!isInlineOnlyContainer(el)) continue;

      let ancestorCaptured = false;
      let p = el.parentElement;
      while (p && p !== section) {
        if (seenElements.has(p)) {
          ancestorCaptured = true;
          break;
        }
        p = p.parentElement;
      }
      if (ancestorCaptured) continue;

      const text = el.textContent ?? "";
      const trimmed = text.trim();
      if (trimmed.length === 0 || /^[•·|]$/.test(trimmed)) continue;

      const nodes = collectTextNodes(el);
      if (nodes.length === 0) continue;

      seenElements.add(el);
      el.querySelectorAll<HTMLElement>("*").forEach((c) => seenElements.add(c));

      const inStage = Boolean(el.closest(".stage-ui"));
      const withHand = !inStage;
      const isHeading = el.matches("h1, h2") && !inStage;
      const hasHighlight = Boolean(
        el.querySelector("[data-highlight]") || el.matches("[data-highlight]"),
      );

      let rest: Range | null = null;
      el.classList.add("rv-pending");
      if (highlightSet) {
        rest = document.createRange();
        rest.selectNodeContents(el);
      } else {
        el.setAttribute("data-rv-clip", "");
        el.style.setProperty("--rv-clip-pct", "100%");
      }

      if (isHeading) {
        const centered = getComputedStyle(el).textAlign === "center";
        el.style.transformOrigin = centered ? "center top" : "0 0";
        el.style.scale = String(TIMING.headingStartScale);
      }

      leaves.push({
        el,
        chars: Array.from(text),
        rest,
        nodes,
        shown: 0,
        withHand,
        framed: withHand && (isHeading || el.matches("p:not(article p)")),
        isHeading,
        hasHighlight,
        shortLabel: trimmed.length <= 36 && !isHeading,
      });
    }

    return { frames, leaves, counts, bars, lights, charts };
  }

  function runGuideLines(
    section: HTMLElement,
    layer: HTMLDivElement,
    startAt: number,
  ): number {
    const wrap = section.classList.contains("editorial-wrap")
      ? section
      : (section.querySelector<HTMLElement>(".editorial-wrap") ?? section);
    const cs = getComputedStyle(wrap);
    const padL = Number.parseFloat(cs.paddingLeft) || 0;
    const padR = Number.parseFloat(cs.paddingRight) || 0;
    let maxGuideEnd = startAt;

    const drawGuide = (
      horizontal: boolean,
      getStart: () => Point,
      getEnd: () => Point,
      tStart: number,
    ) => {
      const guide = document.createElement("i");
      guide.className = horizontal
        ? "rv-guide rv-guide--h"
        : "rv-guide rv-guide--v";
      guide.style.display = "none";
      layer.appendChild(guide);
      currentScope?.guides.add(guide);

      const startPt = getStart();
      const hand = acquireHand(startPt, tStart);
      const arriveT = queueMove(hand, { get: getStart }, tStart, 16, "cross");
      const dragStart = Math.max(arriveT + settlePause() * 0.75, tStart);
      const endPt = getEnd();
      const dist = Math.hypot(endPt.x - startPt.x, endPt.y - startPt.y);
      const dragEnd =
        dragStart + Math.min(440, Math.max(240, travelMs(dist, 40) * 1.15));

      queueHold(hand, arriveT, dragStart, "cross", false);
      queueDrag(
        hand,
        { get: getEnd },
        dragStart,
        dragEnd,
        "cross",
        true,
        easePointer,
      );
      queueHold(hand, dragEnd, dragEnd + 60, "cross", false);

      addDriver(dragStart, dragEnd, () => {
        const sr = section.getBoundingClientRect();
        const origin = getStart();
        const cur = hand.pos;
        guide.style.display = "";
        if (horizontal) {
          guide.style.left = `${(origin.x - sr.left).toFixed(1)}px`;
          guide.style.top = `${(origin.y - sr.top).toFixed(1)}px`;
          guide.style.width = `${Math.max(0, cur.x - origin.x).toFixed(1)}px`;
        } else {
          guide.style.left = `${(origin.x - sr.left).toFixed(1)}px`;
          guide.style.top = `${(origin.y - sr.top).toFixed(1)}px`;
          guide.style.height = `${Math.max(0, cur.y - origin.y).toFixed(1)}px`;
        }
      });

      addEvent(dragEnd + TIMING.guideLingerMs, () => fadeRemoveGuide(guide));
      maxGuideEnd = Math.max(maxGuideEnd, dragEnd);
    };

    const viewportBounds = () => {
      const sr = section.getBoundingClientRect();
      return {
        left: Math.max(sr.left, 0) + 4,
        right: Math.min(sr.right, window.innerWidth) - 4,
        top: Math.max(sr.top, 0) + 4,
        bottom: Math.min(sr.bottom, window.innerHeight) - 4,
      };
    };

    if (padL >= 8) {
      drawGuide(
        false,
        () => ({
          x: wrap.getBoundingClientRect().left + padL,
          y: viewportBounds().top,
        }),
        () => ({
          x: wrap.getBoundingClientRect().left + padL,
          y: viewportBounds().bottom,
        }),
        startAt,
      );
    }

    if (padR >= 8) {
      drawGuide(
        false,
        () => ({
          x: wrap.getBoundingClientRect().right - padR,
          y: viewportBounds().top,
        }),
        () => ({
          x: wrap.getBoundingClientRect().right - padR,
          y: viewportBounds().bottom,
        }),
        startAt + 60,
      );
    }

    const heading = section.querySelector<HTMLElement>("h1, h2");
    if (heading && heading.getClientRects().length > 0) {
      const getY = () => heading.getBoundingClientRect().top;
      drawGuide(
        true,
        () => ({ x: viewportBounds().left, y: getY() }),
        () => ({ x: viewportBounds().right, y: getY() }),
        startAt + 110,
      );
    }

    return maxGuideEnd;
  }

  function animateFrame(
    section: HTMLElement,
    layer: HTMLDivElement,
    frame: HTMLElement,
    startAt: number,
    preferredHand: Hand | null = null,
  ): { endAt: number; hand: Hand | null } {
    const r = frame.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) {
      addEvent(startAt, () => frame.classList.remove("rv-hidden"));
      return { endAt: startAt, hand: preferredHand };
    }

    const topLeft: Anchor = { el: frame, fx: 0, fy: 0 };
    const bottomRight: Anchor = { el: frame, fx: 1, fy: 1 };
    const hand = reuseOrAcquireHand(
      preferredHand,
      resolveAnchor(topLeft),
      startAt,
    );

    const arriveT = queueMove(
      hand,
      topLeft,
      startAt,
      Math.min(r.width, r.height, 44),
      "cross",
    );
    const dragStart = Math.max(arriveT + settlePause() * 0.8, startAt);
    const dragEnd = dragStart + frameDragMs(r.width, r.height);

    queueHold(hand, arriveT, dragStart, "cross", false);
    queueDrag(
      hand,
      bottomRight,
      dragStart,
      dragEnd,
      "cross",
      true,
      easePointer,
    );
    queueHold(hand, dragEnd, dragEnd + 65, "cross", false);

    const { box, badge } = createSelectionBox(layer, "frame");

    addDriver(dragStart, dragEnd, (rawP) => {
      const p = easePointer(rawP);
      const live = frame.getBoundingClientRect();
      positionBox(
        section,
        box,
        live.left,
        live.top,
        live.width * p,
        live.height * p,
      );
      badge.textContent = `${Math.round(frame.offsetWidth * p)} × ${Math.round(frame.offsetHeight * p)}`;
    });

    addEvent(dragEnd, () => {
      frame.classList.remove("rv-hidden");
      frame.classList.add("rv-arrive");
      frame.addEventListener(
        "animationend",
        () => frame.classList.remove("rv-arrive"),
        { once: true },
      );
    });

    addEvent(dragEnd + TIMING.frameBoxLingerMs, () => {
      const live = frame.getBoundingClientRect();
      positionBox(section, box, live.left, live.top, live.width, live.height);
      slowFadeRemoveBox(box);
    });

    return { endAt: dragEnd, hand };
  }

  function animateTextSilent(leaf: TextLeaf, startAt: number): number {
    const dur = Math.min(Math.max(leaf.chars.length * 22, 180), 820);
    const endAt = startAt + dur;
    addDriver(startAt, endAt, (p) => {
      setLeafShown(leaf, Math.round(p * leaf.chars.length), highlightSet);
    });
    return endAt;
  }

  function animateTextLeaf(
    section: HTMLElement,
    layer: HTMLDivElement,
    leaf: TextLeaf,
    startAt: number,
    preferredHand: Hand | null,
    allowTypo: boolean,
  ): { endAt: number; hand: Hand } {
    const startPointAnchor: Anchor = {
      get: () => {
        const range = document.createRange();
        range.selectNodeContents(leaf.el);
        const rect =
          range.getClientRects()[0] ?? leaf.el.getBoundingClientRect();
        return {
          x: rect.left + 1,
          y: rect.top + Math.min(rect.height, 22) * 0.5,
        };
      },
    };

    const hand = reuseOrAcquireHand(
      preferredHand,
      resolveAnchor(startPointAnchor),
      startAt,
    );

    const arriveT = queueMove(hand, startPointAnchor, startAt, 20, "ibeam");
    const typeStart = Math.max(arriveT + settlePause() * 0.75, startAt) + 35;

    queueHold(hand, arriveT, typeStart - 35, "ibeam", false);
    queueHold(hand, typeStart - 35, typeStart, "ibeam", true);

    const maxDur = leaf.isHeading ? 720 : leaf.shortLabel ? 420 : 1020;
    const schedule = buildTypingSchedule(leaf.chars, 32, maxDur, allowTypo);
    const typeEnd = typeStart + (schedule[schedule.length - 1]?.t ?? 220);

    // Move cursor calmly slightly right/down near the text as typing progresses
    queueDrag(
      hand,
      {
        get: () => {
          const base = resolveAnchor(startPointAnchor);
          return { x: base.x + 14, y: base.y + 16 };
        },
      },
      typeStart + 90,
      Math.max(typeStart + 400, typeEnd - 90),
      "ibeam",
      false,
    );

    const selection = leaf.framed ? createSelectionBox(layer, "text") : null;
    const updateSelectionBox = () => {
      if (!selection) return;
      const range = document.createRange();
      range.selectNodeContents(leaf.el);
      const rect = range.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        positionBox(
          section,
          selection.box,
          rect.left - 2,
          rect.top - 1,
          rect.width + 4,
          rect.height + 2,
        );
      }
    };

    let slipEl: HTMLSpanElement | null = null;
    if (schedule.some((s) => s.extra)) {
      slipEl = document.createElement("span");
      slipEl.className = "rv-slip";
      slipEl.style.display = "none";
      layer.appendChild(slipEl);
      currentScope?.slips.add(slipEl);
    }

    addDriver(typeStart, typeEnd, (progress, now) => {
      let stepIdx = -1;
      const elapsed = now - typeStart;
      while (
        stepIdx + 1 < schedule.length &&
        schedule[stepIdx + 1].t <= elapsed
      ) {
        stepIdx += 1;
      }
      const step = progress < 1 ? schedule[stepIdx] : undefined;
      const shownCount = progress < 1 ? (step?.n ?? 0) : leaf.chars.length;
      setLeafShown(leaf, shownCount, highlightSet);

      if (slipEl) {
        const extra = step?.extra ?? "";
        if (!extra || !leaf.nodes.length) {
          slipEl.style.display = "none";
        } else {
          let rem = leaf.chars.slice(0, shownCount).join("").length;
          let targetNode = leaf.nodes[0];
          let targetOffset = 0;
          for (let i = 0; i < leaf.nodes.length; i += 1) {
            if (rem < leaf.nodes[i].length || i === leaf.nodes.length - 1) {
              targetNode = leaf.nodes[i];
              targetOffset = Math.min(rem, targetNode.length);
              break;
            }
            rem -= leaf.nodes[i].length;
          }
          const r = document.createRange();
          r.setStart(targetNode, targetOffset);
          r.setEnd(targetNode, Math.min(targetOffset + 1, targetNode.length));
          const rect = r.getClientRects()[0];
          if (rect) {
            const sr = section.getBoundingClientRect();
            const cs = getComputedStyle(targetNode.parentElement ?? leaf.el);
            slipEl.textContent = extra;
            slipEl.style.cssText = `left:${(rect.left - sr.left).toFixed(1)}px;top:${(rect.top - sr.top).toFixed(1)}px;height:${rect.height.toFixed(1)}px;line-height:${rect.height.toFixed(1)}px;font-family:${cs.fontFamily};font-size:${cs.fontSize};font-weight:${cs.fontWeight};font-style:${cs.fontStyle};letter-spacing:${cs.letterSpacing};color:${cs.color}`;
          } else {
            slipEl.style.display = "none";
          }
        }
      }

      updateSelectionBox();
    });

    if (slipEl) {
      addEvent(typeEnd, () => {
        if (slipEl?.isConnected) slipEl.remove();
      });
    }

    // Same cursor switches to resize tool and scales h1/h2 up to 1.0
    if (leaf.isHeading && leaf.el.style.scale) {
      const cornerAnchor: Anchor = {
        get: () => {
          const range = document.createRange();
          range.selectNodeContents(leaf.el);
          const rect = range.getBoundingClientRect();
          return { x: rect.right + 2, y: rect.bottom + 1 };
        },
      };
      const moveEnd = queueMove(hand, cornerAnchor, typeEnd, 14, "resize");
      const resizeStart =
        Math.max(moveEnd, typeEnd) + settlePause() * 0.75;
      const resizeEnd = resizeStart + TIMING.headingResizeDurationMs;

      queueHold(hand, moveEnd, resizeStart, "resize", false);
      queueDrag(
        hand,
        cornerAnchor,
        resizeStart,
        resizeEnd,
        "resize",
        true,
        () => 1,
      );
      queueHold(hand, resizeEnd, resizeEnd + 75, "resize", false);

      addDriver(resizeStart, resizeEnd, (p) => {
        const s =
          TIMING.headingStartScale +
          (1 - TIMING.headingStartScale) * easePointer(p);
        leaf.el.style.scale = s.toFixed(4);
        updateSelectionBox();
      });

      addEvent(resizeEnd, () => {
        leaf.el.style.scale = "";
        leaf.el.style.transformOrigin = "";
      });

      if (selection) {
        addEvent(resizeEnd + TIMING.textBoxLingerMs, () => {
          updateSelectionBox();
          slowFadeRemoveBox(selection.box);
        });
      }

      return { endAt: resizeEnd, hand };
    }

    if (selection) {
      addEvent(typeEnd + TIMING.textBoxLingerMs, () =>
        slowFadeRemoveBox(selection.box),
      );
    }

    return { endAt: typeEnd, hand };
  }

  function animateBar(
    bar: BarSpec,
    startAt: number,
    preferredHand: Hand | null,
  ): { endAt: number; hand: Hand } {
    const track = bar.el.parentElement ?? bar.el;
    const leftAnchor: Anchor = { el: track, fx: 0, fy: 0.5 };
    const fillAnchor: Anchor = { el: track, fx: bar.targetPct / 100, fy: 0.5 };

    const hand = reuseOrAcquireHand(
      preferredHand,
      resolveAnchor(leftAnchor),
      startAt,
    );

    const arriveT = queueMove(hand, leftAnchor, startAt, 16, "resize");
    const dragStart = Math.max(arriveT + settlePause() * 0.7, startAt);
    const dragEnd = dragStart + TIMING.barFillDurationMs;

    queueHold(hand, arriveT, dragStart, "resize", false);
    queueDrag(
      hand,
      fillAnchor,
      dragStart,
      dragEnd,
      "resize",
      true,
      easeOutQuart,
    );
    queueHold(hand, dragEnd, dragEnd + 60, "resize", false);

    addDriver(dragStart, dragEnd, (p) => {
      const val = bar.targetPct * easeOutQuart(p);
      bar.el.style.width = p >= 1 ? bar.targetWidth : `${val.toFixed(2)}%`;
    });

    return { endAt: dragEnd, hand };
  }

  function animateCounter(
    counter: CounterSpec,
    startAt: number,
    preferredHand: Hand | null,
  ): { endAt: number; hand: Hand | null } {
    let cStart = startAt;
    let hand: Hand | null = preferredHand;

    if (counter.major) {
      const targetAnchor: Anchor = { el: counter.el, fx: 0.5, fy: 0.5 };
      hand = reuseOrAcquireHand(
        preferredHand,
        resolveAnchor(targetAnchor),
        startAt,
      );
      const arriveT = queueMove(hand, targetAnchor, startAt, 24, "arrow");
      cStart = Math.max(arriveT + 40, startAt);
      queueHold(hand, cStart, cStart + TIMING.countDurationMs * 0.55, "arrow", true);
    }

    const cEnd = cStart + TIMING.countDurationMs;
    addDriver(cStart, cEnd, (p) => {
      if (p >= 1) {
        counter.el.textContent = counter.targetStr;
      } else {
        const cur =
          counter.fromNum +
          (counter.targetNum - counter.fromNum) * easeOutQuart(p);
        counter.el.textContent = formatCounterValue(cur, counter.targetStr);
      }
    });

    return { endAt: cEnd, hand };
  }

  function animateChart(
    chart: ChartPlan,
    startAt: number,
    preferredHand: Hand | null,
  ): { endAt: number; hand: Hand | null } {
    // 1. Sweep horizontal grid lines in crisply
    chart.gridLines.forEach((line, idx) => {
      const gStart = startAt + idx * 50;
      const gEnd = gStart + 280;
      addDriver(gStart, gEnd, (p) => {
        const t = easePointer(p);
        line.style.clipPath =
          p < 1 ? `inset(0 ${((1 - t) * 100).toFixed(1)}% 0 0)` : "";
      });
    });

    // 2. Sweep cold-scan reference dashed curve
    chart.refPaths.forEach((refPath, idx) => {
      const rStart = startAt + 90 + idx * 55;
      const rEnd = rStart + 420;
      addDriver(rStart, rEnd, (p) => {
        const t = easeInOutSine(p);
        refPath.style.clipPath =
          p < 1 ? `inset(0 ${((1 - t) * 100).toFixed(1)}% 0 0)` : "";
      });
    });

    let maxEnd = startAt + 320;
    let activePenHand: Hand | null = preferredHand;

    // 3. Trace primary curve(s) sequentially with the pen cursor along exact SVG geometry
    for (const curve of chart.primaryCurves) {
      const totalLen = curve.getTotalLength();
      if (!Number.isFinite(totalLen) || totalLen <= 1) {
        addEvent(startAt + 110, () => {
          curve.style.clipPath = "";
        });
        continue;
      }

      const samples = Array.from({ length: 65 }, (_, idx) =>
        curve.getPointAtLength((totalLen * idx) / 64),
      );
      const viewBoxWidth = curve.ownerSVGElement?.viewBox.baseVal.width || 420;

      const pointAt = (t: number): Point => {
        const scaled = Math.min(Math.max(t, 0), 1) * (samples.length - 1);
        const i = Math.min(Math.floor(scaled), samples.length - 2);
        const frac = scaled - i;
        const a = samples[i];
        const b = samples[i + 1];
        const sx = a.x + (b.x - a.x) * frac;
        const sy = a.y + (b.y - a.y) * frac;
        const ctm = curve.getScreenCTM();
        return ctm
          ? {
              x: ctm.a * sx + ctm.c * sy + ctm.e,
              y: ctm.b * sx + ctm.d * sy + ctm.f,
            }
          : { x: sx, y: sy };
      };

      const startAnchor: Anchor = { get: () => pointAt(0) };
      const curveStart = Math.max(startAt + 95, activePenHand ? activePenHand.free : 0);
      const hand = reuseOrAcquireHand(
        activePenHand,
        resolveAnchor(startAnchor),
        curveStart,
      );
      activePenHand = hand;

      const arriveT = queueMove(hand, startAnchor, curveStart, 16, "pen");
      const drawStart = Math.max(arriveT + settlePause() * 0.75, curveStart);
      const drawEnd = drawStart + TIMING.lineTraceDurationMs;

      queueHold(hand, arriveT, drawStart, "pen", false);
      pushAction(
        hand,
        {
          t0: drawStart,
          t1: drawEnd,
          from: startAnchor,
          to: startAnchor,
          tool: "pen",
          down: true,
          path: (progress) => pointAt(easeInOutSine(progress)),
        },
        currentScope,
      );
      hand.at = { get: () => pointAt(1) };
      hand.free = drawEnd;

      addDriver(drawStart, drawEnd, (rawT) => {
        const t = easeInOutSine(rawT);
        const idx = Math.min(
          Math.floor(t * (samples.length - 1)),
          samples.length - 2,
        );
        const frac = t * (samples.length - 1) - idx;
        const x = samples[idx].x + (samples[idx + 1].x - samples[idx].x) * frac;
        curve.style.clipPath =
          rawT < 1
            ? `inset(0 ${((1 - x / viewBoxWidth) * 100).toFixed(1)}% 0 0)`
            : "";
      });

      const dotTrigger = drawStart + TIMING.lineTraceDurationMs * 0.72;
      chart.dots.forEach((dot) => {
        addEvent(dotTrigger, () => {
          dot.style.opacity = "1";
          dot.style.transform = "scale(1)";
        });
      });

      addEvent(drawEnd - 90, () => {
        chart.areas.forEach((a) => a.classList.add("is-lit"));
      });
      chart.labels.forEach((label, idx) => {
        addEvent(drawStart + 140 + idx * 100, () => {
          label.style.opacity = "1";
          label.style.transform = "translateY(0)";
        });
      });

      maxEnd = Math.max(maxEnd, drawEnd);
    }

    return { endAt: maxEnd, hand: activePenHand };
  }

  function runBucket(
    section: HTMLElement,
    layer: HTMLDivElement,
    bucket: BucketData,
    startAt: number,
    isHeroSection: boolean,
  ): number {
    // Group all elements by their nearest enclosing frame inside this bucket
    const childrenByParent = new Map<HTMLElement | null, BucketChild[]>();
    const addChild = (parent: HTMLElement | null, child: BucketChild) => {
      let list = childrenByParent.get(parent);
      if (!list) {
        list = [];
        childrenByParent.set(parent, list);
      }
      list.push(child);
    };

    for (const frame of bucket.frames) {
      const parent =
        bucket.frames.findLast((p) => p !== frame && p.contains(frame)) ?? null;
      addChild(parent, { kind: "frame", frame, el: frame });
    }
    for (const leaf of bucket.leaves) {
      const parent =
        bucket.frames.findLast((f) => f.contains(leaf.el)) ?? null;
      addChild(parent, { kind: "leaf", leaf, el: leaf.el });
    }
    for (const bar of bucket.bars) {
      const parent = bucket.frames.findLast((f) => f.contains(bar.el)) ?? null;
      addChild(parent, { kind: "bar", bar, el: bar.el });
    }
    for (const count of bucket.counts) {
      const parent =
        bucket.frames.findLast((f) => f.contains(count.el)) ?? null;
      addChild(parent, { kind: "count", count, el: count.el });
    }
    for (const chart of bucket.charts) {
      const parent =
        bucket.frames.findLast((f) => f.contains(chart.wrap)) ?? null;
      addChild(parent, { kind: "chart", chart, el: chart.wrap });
    }

    // Preserve exact visual DOM reading order inside every frame
    for (const list of childrenByParent.values()) {
      list.sort((a, b) => {
        if (a.el === b.el) return 0;
        const pos = a.el.compareDocumentPosition(b.el);
        return pos & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1;
      });
    }

    function childAnchorPoint(child: BucketChild): Point {
      const targetEl =
        child.kind === "bar"
          ? (child.bar.el.parentElement ?? child.bar.el)
          : child.el;
      const r = targetEl.getBoundingClientRect();
      return { x: r.left, y: r.top + Math.min(r.height, 24) * 0.5 };
    }

    function runParallelTasks(
      items: {
        anchor: () => Point;
        run: (tStart: number, hand: Hand) => { endAt: number; hand: Hand | null };
      }[],
      startAt: number,
      baseHand: Hand | null,
    ): { endAt: number; hand: Hand | null } {
      const workerCount = Math.min(items.length >= 5 ? 3 : 2, items.length);
      const laneHands: (Hand | null)[] = new Array(workerCount).fill(null);
      const laneTimes: number[] = Array.from(
        { length: workerCount },
        (_, k) => startAt + k * 45,
      );
      const usedHands: Hand[] = [];

      if (baseHand && activeHands.includes(baseHand)) {
        laneHands[0] = baseHand;
        usedHands.push(baseHand);
      }

      let maxEnd = startAt;
      items.forEach((item, idx) => {
        const lane = idx % workerCount;
        let hand = laneHands[lane];
        if (!hand || !activeHands.includes(hand)) {
          hand = acquireHand(item.anchor(), laneTimes[lane], usedHands);
          laneHands[lane] = hand;
          if (!usedHands.includes(hand)) usedHands.push(hand);
        }
        const res = item.run(laneTimes[lane], hand);
        if (res.hand && activeHands.includes(res.hand)) {
          laneHands[lane] = res.hand;
          if (!usedHands.includes(res.hand)) usedHands.push(res.hand);
        }
        laneTimes[lane] = res.endAt + TIMING.taskGapMs;
        maxEnd = Math.max(maxEnd, res.endAt);
      });

      return { endAt: maxEnd, hand: laneHands[0] ?? baseHand };
    }

    // Sequential by default; fans out to 2–3 simultaneous cursors for dense same-kind runs
    function executeNode(
      parentFrame: HTMLElement | null,
      tStart: number,
      owningHand: Hand | null,
    ): { endAt: number; hand: Hand | null } {
      const children = childrenByParent.get(parentFrame) ?? [];
      let cursorTime = tStart;
      let nonHandTime = tStart;
      let maxEnd = tStart;
      let activeHand = owningHand;

      const runLeafInstantOrSilent = (leaf: TextLeaf): boolean => {
        if (leaf.el.getClientRects().length === 0) {
          addEvent(cursorTime, () =>
            setLeafShown(leaf, leaf.chars.length, highlightSet),
          );
          return true;
        }
        if (!leaf.withHand) {
          const silentEnd = animateTextSilent(leaf, nonHandTime);
          nonHandTime += 50;
          maxEnd = Math.max(maxEnd, silentEnd);
          return true;
        }
        return false;
      };

      const runCursorChild = (
        child: BucketChild,
        startAt: number,
        hand: Hand | null,
      ): { endAt: number; hand: Hand | null } => {
        if (child.kind === "frame") {
          const { endAt: frameEnd, hand: frameHand } = animateFrame(
            section,
            layer,
            child.frame,
            startAt,
            hand,
          );
          const inner = executeNode(
            child.frame,
            frameEnd + TIMING.taskGapMs,
            frameHand ?? hand,
          );
          return {
            endAt: Math.max(frameEnd, inner.endAt),
            hand: inner.hand ?? frameHand ?? hand,
          };
        }
        if (child.kind === "leaf") {
          const allowTypo =
            isHeroSection && !child.leaf.isHeading && child.leaf.el.matches("p");
          return animateTextLeaf(
            section,
            layer,
            child.leaf,
            startAt,
            hand,
            allowTypo,
          );
        }
        if (child.kind === "bar") {
          return animateBar(child.bar, startAt, hand);
        }
        if (child.kind === "count") {
          return animateCounter(child.count, startAt, hand);
        }
        return animateChart(child.chart, startAt, hand);
      };

      const isBatchableCursorChild = (child: BucketChild): boolean => {
        if (child.kind === "frame") {
          return !(parentFrame !== null && parentFrame.classList.contains("stage-ui"));
        }
        if (child.kind === "leaf") {
          return (
            child.leaf.withHand &&
            !child.leaf.isHeading &&
            child.leaf.el.getClientRects().length > 0
          );
        }
        if (child.kind === "count") {
          return child.count.major;
        }
        return child.kind === "bar" || child.kind === "chart";
      };

      let i = 0;
      while (i < children.length) {
        const child = children[i];

        if (
          child.kind === "frame" &&
          parentFrame !== null &&
          parentFrame.classList.contains("stage-ui")
        ) {
          const paneStart = cursorTime;
          const { endAt: frameEnd, hand } = animateFrame(
            section,
            layer,
            child.frame,
            paneStart,
            activeHand === owningHand ? activeHand : null,
          );
          activeHand = null;
          const inner = executeNode(
            child.frame,
            frameEnd + TIMING.taskGapMs,
            hand,
          );
          cursorTime = paneStart + TIMING.frameStaggerMs;
          maxEnd = Math.max(maxEnd, frameEnd, inner.endAt);
          i += 1;
          continue;
        }

        if (child.kind === "leaf" && runLeafInstantOrSilent(child.leaf)) {
          i += 1;
          continue;
        }

        if (child.kind === "count" && !child.count.major) {
          const cStart = child.count.inStage ? nonHandTime : cursorTime;
          const { endAt } = animateCounter(child.count, cStart, null);
          if (child.count.inStage) nonHandTime += 45;
          maxEnd = Math.max(maxEnd, endAt);
          i += 1;
          continue;
        }

        // Detect dense repeated metric rows: [leaf, (optional minor count), bar] x 3+
        if (
          child.kind === "leaf" &&
          child.leaf.withHand &&
          !child.leaf.isHeading &&
          child.leaf.el.getClientRects().length > 0
        ) {
          const rows: { label: TextLeaf; count?: CounterSpec; bar: BarSpec }[] = [];
          let j = i;
          while (j < children.length) {
            const cLabel = children[j];
            if (
              cLabel.kind !== "leaf" ||
              !cLabel.leaf.withHand ||
              cLabel.leaf.isHeading ||
              cLabel.leaf.el.getClientRects().length === 0
            ) {
              break;
            }
            let nextIdx = j + 1;
            let rowCount: CounterSpec | undefined;
            const maybeCount = children[nextIdx];
            if (maybeCount?.kind === "count" && !maybeCount.count.major) {
              rowCount = maybeCount.count;
              nextIdx += 1;
            }
            const maybeBar = children[nextIdx];
            if (maybeBar?.kind === "bar") {
              rows.push({
                label: cLabel.leaf,
                count: rowCount,
                bar: maybeBar.bar,
              });
              j = nextIdx + 1;
            } else {
              break;
            }
          }

          if (rows.length >= 3) {
            const res = runParallelTasks(
              rows.map((row) => ({
                anchor: () => {
                  const r = row.label.el.getBoundingClientRect();
                  return { x: r.left, y: r.top + Math.min(r.height, 22) * 0.5 };
                },
                run: (rowStart, hand) => {
                  const labelRes = animateTextLeaf(
                    section,
                    layer,
                    row.label,
                    rowStart,
                    hand,
                    false,
                  );
                  if (row.count) {
                    const cntRes = animateCounter(row.count, labelRes.endAt, null);
                    maxEnd = Math.max(maxEnd, cntRes.endAt);
                  }
                  return animateBar(
                    row.bar,
                    labelRes.endAt + TIMING.taskGapMs,
                    labelRes.hand,
                  );
                },
              })),
              cursorTime,
              activeHand,
            );
            activeHand = res.hand;
            cursorTime = res.endAt + TIMING.taskGapMs;
            maxEnd = Math.max(maxEnd, res.endAt);
            i = j;
            continue;
          }
        }

        // Collect contiguous run of same-kind cursor-animated elements
        if (isBatchableCursorChild(child)) {
          const run: BucketChild[] = [child];
          let j = i + 1;
          while (
            j < children.length &&
            children[j].kind === child.kind &&
            isBatchableCursorChild(children[j])
          ) {
            run.push(children[j]);
            j += 1;
          }

          const inDenseList = Boolean(
            child.el.closest("ul, ol, table") ||
              parentFrame?.matches("ul, ol, table"),
          );
          const threshold =
            child.kind === "leaf" ? (inDenseList ? 3 : 4) : 3;

          if (run.length >= threshold) {
            const res = runParallelTasks(
              run.map((item) => ({
                anchor: () => childAnchorPoint(item),
                run: (itemStart, hand) => runCursorChild(item, itemStart, hand),
              })),
              cursorTime,
              activeHand,
            );
            activeHand = res.hand;
            cursorTime = res.endAt + TIMING.taskGapMs;
            maxEnd = Math.max(maxEnd, res.endAt);
            i = j;
            continue;
          }
        }

        const res = runCursorChild(child, cursorTime, activeHand);
        activeHand = res.hand;
        cursorTime = res.endAt + TIMING.taskGapMs;
        maxEnd = Math.max(maxEnd, res.endAt);
        i += 1;
      }

      return { endAt: maxEnd, hand: activeHand };
    }

    const { endAt } = executeNode(null, startAt, null);

    bucket.lights.forEach((el, idx) => {
      addEvent(endAt + 60 + idx * 65, () => el.classList.add("is-lit"));
    });

    return endAt;
  }

  const deferredFrames = new Map<
    HTMLElement,
    {
      section: HTMLElement;
      layer: HTMLDivElement;
      bucket: BucketData;
      isHero: boolean;
      scope: ActiveScope;
    }
  >();

  function isElementInViewport(el: HTMLElement): boolean {
    const r = el.getBoundingClientRect();
    const vh = window.innerHeight;
    return r.bottom > 24 && r.top < vh - 24;
  }

  function isSectionReadyForReveal(sec: HTMLElement): boolean {
    const r = sec.getBoundingClientRect();
    const vh = window.innerHeight;
    if (r.bottom <= 40 || r.top >= vh - 40) return false;
    const visibleH = Math.max(0, Math.min(r.bottom, vh) - Math.max(r.top, 0));
    return (
      visibleH >= Math.min(r.height * 0.5, vh * 0.45) || r.top <= vh * 0.45
    );
  }

  const frameObserver = new IntersectionObserver(
    (entries) => {
      if (destroyed) return;
      let batchIdx = 0;
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const frame = entry.target as HTMLElement;
        const info = deferredFrames.get(frame);
        if (!info) continue;

        deferredFrames.delete(frame);
        frameObserver.unobserve(frame);
        liveScopes.set(info.section, info.scope);
        currentScope = info.scope;
        const baseAt = performance.now() + batchIdx * TIMING.frameStaggerMs;
        batchIdx += 1;
        runBucket(info.section, info.layer, info.bucket, baseAt, info.isHero);
        currentScope = null;
      }
    },
    { rootMargin: "0px 0px -24px 0px", threshold: 0.12 },
  );

  function revealSectionInstantly(section: HTMLElement) {
    const pending = pendingSectionTimers.get(section);
    if (pending !== undefined) {
      window.clearTimeout(pending);
      timers.delete(pending);
      pendingSectionTimers.delete(section);
    }
    observer.unobserve(section);
    finishedSections.add(section);

    for (const [frame, info] of deferredFrames.entries()) {
      if (info.section === section) {
        deferredFrames.delete(frame);
        frameObserver.unobserve(frame);
      }
    }

    const live = liveScopes.get(section);
    if (live) {
      flushScope(live);
      liveScopes.delete(section);
    }

    const plan = plans.get(section);
    if (plan) {
      plan.frames.forEach((f) => {
        f.classList.remove("rv-hidden", "rv-arrive");
      });
      plan.leaves.forEach((l) => {
        l.el.classList.remove("rv-pending");
        l.el.style.scale = "";
        l.el.style.transformOrigin = "";
        setLeafShown(l, l.chars.length, highlightSet);
      });
      plan.counts.forEach((c) => {
        c.el.textContent = c.targetStr;
      });
      plan.bars.forEach((b) => {
        b.el.style.width = b.targetWidth;
      });
      plan.charts.forEach((ch) => {
        ch.gridLines.forEach((l) => {
          l.style.clipPath = "";
        });
        ch.refPaths.forEach((p) => {
          p.style.clipPath = "";
        });
        ch.primaryCurves.forEach((p) => {
          p.style.clipPath = "";
        });
        ch.dots.forEach((d) => {
          d.style.opacity = "1";
          d.style.transform = "scale(1)";
        });
        ch.labels.forEach((t) => {
          t.style.opacity = "1";
          t.style.transform = "translateY(0)";
        });
        ch.areas.forEach((a) => a.classList.add("is-lit"));
      });
      plan.lights.forEach((l) => l.classList.add("is-lit"));
    }
  }

  function startSection(section: HTMLElement, startAt: number) {
    if (destroyed || finishedSections.has(section)) return;
    finishedSections.add(section);
    observer.unobserve(section);

    const plan = plans.get(section);
    if (!plan) return;

    const layer = document.createElement("div");
    layer.className = "rv-layer";
    layer.setAttribute("aria-hidden", "true");
    section.appendChild(layer);
    sectionLayers.set(section, layer);

    const topFrames = plan.frames.filter(
      (f) => !plan.frames.some((p) => p !== f && p.contains(f)),
    );

    const buckets = new Map<HTMLElement | null, BucketData>();
    const bucketFor = (el: HTMLElement): BucketData => {
      const owner = topFrames.find((f) => f.contains(el)) ?? null;
      let b = buckets.get(owner);
      if (!b) {
        b = {
          frames: [],
          leaves: [],
          counts: [],
          bars: [],
          lights: [],
          charts: [],
        };
        buckets.set(owner, b);
      }
      return b;
    };

    plan.frames.forEach((f) => bucketFor(f).frames.push(f));
    plan.leaves.forEach((l) => bucketFor(l.el).leaves.push(l));
    plan.counts.forEach((c) => bucketFor(c.el).counts.push(c));
    plan.bars.forEach((b) => bucketFor(b.el).bars.push(b));
    plan.lights.forEach((l) => bucketFor(l).lights.push(l));
    plan.charts.forEach((ch) => bucketFor(ch.wrap).charts.push(ch));

    const isHero = heroSection === section;
    const isHeader = section.matches("header");
    const scope: ActiveScope = {
      events: new Set(),
      drivers: new Set(),
      hands: new Set(),
      acts: new WeakSet(),
      boxes: new Set(),
      slips: new Set(),
      guides: new Set(),
    };
    liveScopes.set(section, scope);
    currentScope = scope;

    runGuideLines(section, layer, startAt);

    const rootBucket = buckets.get(null);
    let rootEnd = startAt;
    if (rootBucket) {
      rootEnd = runBucket(section, layer, rootBucket, startAt, isHero);
    }

    let visibleIdx = 0;
    topFrames.forEach((topFrame) => {
      const b = buckets.get(topFrame);
      if (!b) return;
      if (!isHeader && !isElementInViewport(topFrame)) {
        deferredFrames.set(topFrame, {
          section,
          layer,
          bucket: b,
          isHero,
          scope,
        });
        frameObserver.observe(topFrame);
        return;
      }

      const isStage = topFrame.classList.contains("stage-ui");
      const baseAt = isHero
        ? isStage
          ? Math.max(startAt + 520, splashPeelAt + 50)
          : Math.max(startAt + 70, splashPeelAt - 30)
        : isHeader
          ? startAt + 40
          : startAt + 110;
      const delayOffset = visibleIdx * (isHeader ? 60 : TIMING.frameStaggerMs);
      visibleIdx += 1;
      runBucket(section, layer, b, baseAt + delayOffset, isHero);
    });

    currentScope = null;
    void rootEnd;
  }

  function runSplashOrbital() {
    const now = performance.now();
    const endAt = now + TIMING.splashDurationMs;
    heroStartAt = now + TIMING.heroStartMs;
    splashPeelAt = endAt + 60;

    if (splashEl) {
      splashEl.classList.add("is-active");
    }

    const cx = window.innerWidth * 0.5;
    const cy = Math.min(window.innerHeight * 0.44, 340);
    const orbitCount = Math.min(5, maxActiveHands());

    for (let i = 0; i < orbitCount; i += 1) {
      const radiusX = Math.min(126, Math.max(78, window.innerWidth * 0.095));
      const radiusY = radiusX * 0.65;
      const dir = i % 3 === 2 ? -1 : 1;
      const speed = (0.0024 + Math.random() * 0.0012) * dir;
      const baseAngle = (i / orbitCount) * Math.PI * 2 - 0.5;

      const orbitPt = (t: number): Point => {
        const a = baseAngle + speed * (t - now);
        return {
          x: cx + Math.cos(a) * radiusX,
          y: cy + Math.sin(a) * radiusY,
        };
      };

      const startOrbit = orbitPt(now);
      const edgeDist = Math.max(window.innerWidth, window.innerHeight) * 0.55;
      const entryPt: Point = {
        x: startOrbit.x + Math.cos(baseAngle) * edgeDist,
        y: startOrbit.y + Math.sin(baseAngle) * edgeDist,
      };
      const flyMs = 380 + Math.random() * 140;

      const hand = new Hand(handsOverlay, nextCastIdx++, entryPt, now);
      activeHands.push(hand);
      splashHands.push(hand);

      hand.acts.push({
        t0: now,
        t1: endAt,
        from: hand.at,
        to: hand.at,
        tool: "arrow",
        aim: true,
        path: (_p, curNow) => {
          const target = orbitPt(curNow);
          const f = easePointer(Math.min((curNow - now) / flyMs, 1));
          return {
            x: entryPt.x + (target.x - entryPt.x) * f,
            y: entryPt.y + (target.y - entryPt.y) * f,
          };
        },
      });
      hand.at = { get: () => orbitPt(endAt) };
      hand.free = endAt;
    }

    addEvent(endAt, () => {
      if (splashEl) {
        splashEl.classList.remove("is-active");
        splashEl.classList.add("is-done");
      }
    });
    ensureLoop();
  }

  const cancelSplash = (now: number) => {
    if (splashEl) {
      splashEl.classList.remove("is-active");
      splashEl.classList.add("is-done");
    }
    heroStartAt = now;
    splashPeelAt = now;
    while (splashHands.length > 0) {
      const h = splashHands.pop()!;
      if (activeHands.includes(h)) {
        h.acts = [];
        retireHand(h, now, true);
      }
    }
  };

  const handleScroll = () => {
    const now = performance.now();
    lastScrollAt = now;

    if (
      window.scrollY > 80 &&
      (splashEl?.classList.contains("is-active") || splashHands.length > 0)
    ) {
      cancelSplash(now);
    }

    sectionEls.forEach((sec) => {
      const rect = sec.getBoundingClientRect();

      // Any section completely off-screen above the viewport is printed immediately with zero cursors
      if (rect.bottom <= 0 && !sec.matches("header")) {
        revealSectionInstantly(sec);
        return;
      }

      const scope = liveScopes.get(sec);
      if (scope && (rect.bottom < -40 || rect.top > window.innerHeight + 40)) {
        flushScope(scope);
        liveScopes.delete(sec);
      }
    });
  };

  window.addEventListener("scroll", handleScroll, { passive: true });

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        const sec = entry.target as HTMLElement;
        const pending = pendingSectionTimers.get(sec);
        if (pending !== undefined) {
          window.clearTimeout(pending);
          timers.delete(pending);
          pendingSectionTimers.delete(sec);
        }

        if (entry.isIntersecting) {
          if (finishedSections.has(sec)) continue;
          const tId = scheduleTimeout(() => {
            pendingSectionTimers.delete(sec);
            if (finishedSections.has(sec)) return;
            const rect = sec.getBoundingClientRect();
            if (rect.bottom <= 0 && !sec.matches("header")) {
              revealSectionInstantly(sec);
              return;
            }
            if (rect.bottom > 0 && rect.top < window.innerHeight) {
              for (const other of sectionEls) {
                if (other === sec || other.tagName === "HEADER") continue;
                if (other.getBoundingClientRect().bottom <= 0) {
                  revealSectionInstantly(other);
                }
              }
              const curNow = performance.now();
              startSection(sec, Math.max(curNow, heroStartAt));
            }
          }, 75);
          pendingSectionTimers.set(sec, tId);
        } else {
          const rect = sec.getBoundingClientRect();
          if (rect.bottom <= 0 && !sec.matches("header")) {
            revealSectionInstantly(sec);
          } else {
            const scope = liveScopes.get(sec);
            if (scope) {
              flushScope(scope);
              liveScopes.delete(sec);
            }
          }
        }
      }
    },
    { rootMargin: "0px 0px -6% 0px" },
  );

  const fontsReady = document.fonts ? document.fonts.ready : Promise.resolve();
  void Promise.race([
    fontsReady,
    new Promise<void>((res) => scheduleTimeout(res, TIMING.fontWaitMaxMs)),
  ]).then(() => {
    if (destroyed) return;

    // 1. Hide every individual element (frames, untyped text, counters, bars, charts) BEFORE lifting is-preparing
    sectionEls.forEach((sec) => {
      plans.set(sec, prepareSection(sec));
    });

    // 2. Lift page-level mask cleanly with zero flash of un-animated content
    docEl.classList.remove("is-preparing");

    const heroRect = heroSection?.getBoundingClientRect();
    const heroAtTop = Boolean(
      heroRect &&
        heroRect.bottom > 0 &&
        window.scrollY < window.innerHeight * 0.5,
    );

    if (heroAtTop) {
      runSplashOrbital();
    } else if (splashEl) {
      splashEl.classList.remove("is-active");
      splashEl.classList.add("is-done");
    }

    sectionEls.forEach((sec) => {
      const rect = sec.getBoundingClientRect();
      if (rect.bottom <= 48 && !sec.matches("header")) {
        revealSectionInstantly(sec);
      } else if (isSectionReadyForReveal(sec) || sec.matches("header")) {
        const startAt = heroAtTop
          ? Math.max(performance.now(), heroStartAt)
          : performance.now();
        startSection(sec, startAt);
      } else {
        observer.observe(sec);
      }
    });
  });

  return () => {
    destroyed = true;
    docEl.classList.remove("is-preparing");
    observer.disconnect();
    frameObserver.disconnect();
    deferredFrames.clear();
    window.removeEventListener("scroll", handleScroll);

    if (rafId) window.cancelAnimationFrame(rafId);
    timers.forEach((id) => window.clearTimeout(id));
    timers.clear();
    pendingSectionTimers.clear();

    liveScopes.forEach((scope) => flushScope(scope));
    liveScopes.clear();

    sectionEls.forEach((sec) => {
      const plan = plans.get(sec);
      if (plan) {
        plan.frames.forEach((f) => {
          f.classList.remove("rv-hidden", "rv-arrive");
        });
        plan.leaves.forEach((l) => {
          l.el.classList.remove("rv-pending");
          l.el.style.scale = "";
          l.el.style.transformOrigin = "";
          l.el.style.clipPath = "";
          l.el.style.removeProperty("--rv-clip-pct");
          l.el.removeAttribute("data-rv-clip");
          if (l.rest && highlightSet) highlightSet.delete(l.rest);
        });
        plan.counts.forEach((c) => {
          c.el.textContent = c.targetStr;
          c.el.style.minWidth = "";
          c.el.style.display = "";
        });
        plan.bars.forEach((b) => {
          b.el.style.width = b.targetWidth;
        });
        plan.charts.forEach((ch) => {
          ch.gridLines.forEach((l) => {
            l.style.clipPath = "";
          });
          ch.refPaths.forEach((p) => {
            p.style.clipPath = "";
          });
          ch.primaryCurves.forEach((p) => {
            p.style.clipPath = "";
          });
          ch.dots.forEach((d) => {
            d.style.opacity = "";
            d.style.transform = "";
          });
          ch.labels.forEach((t) => {
            t.style.opacity = "";
            t.style.transform = "";
          });
          ch.areas.forEach((a) => a.classList.add("is-lit"));
        });
        plan.lights.forEach((l) => l.classList.add("is-lit"));
      }
      sec
        .querySelectorAll<HTMLElement>(".chart-area")
        .forEach((a) => a.classList.add("is-lit"));
      sectionLayers.get(sec)?.remove();
    });

    if (highlightSupport) {
      highlightSet?.clear();
      highlightSupport.registry.delete(HIGHLIGHT_NAME);
    }

    root.classList.remove("swarm-active");
    if (splashEl) {
      splashEl.classList.remove("is-active");
    }

    activeHands.forEach((h) => h.el.remove());
    exitingHands.forEach((e) => e.hand.el.remove());
    handsOverlay.remove();
  };
}
