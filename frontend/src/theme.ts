/**
 * Futurionyx brand palette — single source of truth for inline/SVG colours.
 * The same values are mirrored as CSS custom properties in styles.css (:root).
 * Prefer CSS classes/tokens; use this object only where JS needs a colour
 * (SVG strokes, inline tints, chart fills).
 */
export const PALETTE = {
  // Brand / primary
  navy950: "#0B1533",
  navy900: "#172554",
  navy800: "#1E3A8A",
  indigo700: "#4338CA",
  indigo600: "#4F46E5",
  indigo500: "#6366F1",
  indigo400: "#818CF8",
  indigo300: "#A5B4FC",
  indigo200: "#C7D2FE",
  indigo100: "#E0E7FF",
  indigo50: "#EEF2FF",
  // Neutrals
  bg: "#F8FAFC",
  surface: "#FFFFFF",
  surfaceMuted: "#F1F5F9",
  surfaceTint: "#F8FAFC",
  indigoTint: "#F5F7FF",
  white: "#FFFFFF",
  text: "#0F172A",
  textSecondary: "#64748B",
  textMuted: "#475569",
  textOnDark: "#E2E8F0",
  slate400: "#94A3B8",
  slate300: "#CBD5E1",
  border: "#E2E8F0",
  borderStrong: "#CBD5E1",
  // Status
  success: "#16A34A",
  successDark: "#15803D",
  successSoft: "#F0FDF4",
  successTint: "#F0FDF4",
  successBorder: "#BBF7D0",
  warning: "#D97706",
  warningDark: "#B45309",
  warningSoft: "#FFFBEB",
  warningBorder: "#FDE68A",
  error: "#DC2626",
  errorDark: "#B91C1C",
  errorSoft: "#FEF2F2",
  errorTint: "#FEF2F2",
  errorBorder: "#FECACA",
  green: "#16A34A",
  amber: "#D97706",
  rose: "#DC2626",
  teal: "#0D9488",
  tealDark: "#0F766E",
  tealSoft: "#F0FDFA",
  tealBorder: "#99F6E4",
  violet: "#6366F1",
  violetDark: "#5B21B6",
  violetSoft: "#F5F3FF",
  violetTint: "#F5F3FF",
  violetBorder: "#DDD6FE",
  cyan: "#0891B2",
  cyanSoft: "#ECFEFF",
  cyanBorder: "#A5F3FC",
} as const;

export type PaletteKey = keyof typeof PALETTE;
