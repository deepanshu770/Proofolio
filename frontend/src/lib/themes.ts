export type ReadingSurfaceId = "daylight" | "ledger" | "night-flight" | "obsidian";
export type SiteThemeMode = "day" | "night";

export interface ReadingSurfacePreset {
  id: ReadingSurfaceId;
  name: string;
  description: string;
  siteTheme: SiteThemeMode;
  paper: string;
  card: string;
  ink: string;
  soft: string;
  rule: string;
  accent: string;
  accentInk: string;
  verifiedBg: string;
  verifiedInk: string;
}

export const THEME_STORAGE_KEY = "prooffolio-theme";
export const SURFACE_STORAGE_KEY = "prooffolio-surface";
export const SURFACE_CHANGE_EVENT = "prooffolio-surface-change";

export const READING_SURFACES: readonly ReadingSurfacePreset[] = [
  {
    id: "daylight",
    name: "Daylight Paper",
    description: "Warm archival paper with crisp ink and gold citations.",
    siteTheme: "day",
    paper: "#f7f6f1",
    card: "#fcfbf8",
    ink: "#1a1a18",
    soft: "#5f5f59",
    rule: "rgba(26, 26, 24, 0.14)",
    accent: "#f5cb5c",
    accentInk: "#1a1a18",
    verifiedBg: "#ecfdf5",
    verifiedInk: "#065f46",
  },
  {
    id: "ledger",
    name: "Warm Ledger",
    description: "Soft linen stock with warm ochre highlights for reading.",
    siteTheme: "day",
    paper: "#f0ece1",
    card: "#f7f4ec",
    ink: "#23201b",
    soft: "#645d52",
    rule: "rgba(35, 32, 27, 0.16)",
    accent: "#d9a532",
    accentInk: "#1a1a18",
    verifiedBg: "#e8eddf",
    verifiedInk: "#2f5a2e",
  },
  {
    id: "night-flight",
    name: "Night Flight",
    description: "Deep slate canvas tuned for calm late-night reviews.",
    siteTheme: "night",
    paper: "#111317",
    card: "#191c22",
    ink: "#e9ebf0",
    soft: "#9ca3af",
    rule: "rgba(233, 235, 240, 0.14)",
    accent: "#8098f2",
    accentInk: "#0d1016",
    verifiedBg: "rgba(128, 152, 242, 0.18)",
    verifiedInk: "#bfc9ff",
  },
  {
    id: "obsidian",
    name: "Obsidian Ink",
    description: "Pure black studio ground with cream ink and gold.",
    siteTheme: "night",
    paper: "#000000",
    card: "#111111",
    ink: "#eeebe2",
    soft: "#a3a3a3",
    rule: "rgba(238, 235, 226, 0.16)",
    accent: "#f3d27a",
    accentInk: "#111111",
    verifiedBg: "rgba(16, 185, 129, 0.16)",
    verifiedInk: "#8fcb7a",
  },
];

export function getReadingSurface(id?: string | null): ReadingSurfacePreset {
  return READING_SURFACES.find((surface) => surface.id === id) ?? READING_SURFACES[0];
}

export function isValidReadingSurfaceId(id?: string | null): id is ReadingSurfaceId {
  return READING_SURFACES.some((surface) => surface.id === id);
}

export function applyReadingSurface(surfaceId: ReadingSurfaceId): ReadingSurfacePreset {
  const preset = getReadingSurface(surfaceId);
  if (typeof document !== "undefined") {
    const root = document.documentElement;
    root.dataset.surface = preset.id;
    root.dataset.theme = preset.siteTheme;

    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute("content", preset.paper);
    }
  }

  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(SURFACE_STORAGE_KEY, preset.id);
      window.localStorage.setItem(THEME_STORAGE_KEY, preset.siteTheme);
    } catch {
      // Ignore storage failures in restricted browsing contexts.
    }
    window.dispatchEvent(new CustomEvent(SURFACE_CHANGE_EVENT, { detail: preset.id }));
  }

  return preset;
}
