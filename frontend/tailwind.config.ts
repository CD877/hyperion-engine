import type { Config } from "tailwindcss";

// Warm, low-light palette (OKLCH). The `slate` and `indigo` scales are redefined so
// every existing component shares one calm neutral and one accent:
// - slate: neutrals tinted slightly warm (hue 60), never pure black or white
// - indigo: the single accent, a warm coral (hue 35) distinct from platform colours
const scale = (hue: number, steps: Record<string, [number, number]>) =>
  Object.fromEntries(
    Object.entries(steps).map(([step, [l, c]]) => [
      step,
      `oklch(${l} ${c} ${hue} / <alpha-value>)`,
    ]),
  );

const neutral = scale(60, {
  50: [0.975, 0.004],
  100: [0.95, 0.006],
  200: [0.9, 0.008],
  300: [0.83, 0.01],
  400: [0.71, 0.012],
  500: [0.58, 0.012],
  600: [0.46, 0.012],
  700: [0.37, 0.012],
  800: [0.28, 0.011],
  900: [0.215, 0.01],
  950: [0.17, 0.009],
});

const accent = scale(35, {
  50: [0.97, 0.02],
  100: [0.93, 0.04],
  200: [0.87, 0.07],
  300: [0.8, 0.1],
  400: [0.73, 0.13],
  500: [0.66, 0.15],
  600: [0.57, 0.15],
  700: [0.49, 0.13],
  800: [0.41, 0.1],
  900: [0.33, 0.07],
  950: [0.24, 0.05],
});

const token = (name: string) => `oklch(var(--${name}) / <alpha-value>)`;

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    container: {
      center: true,
      padding: "1rem",
      screens: {
        "2xl": "1280px",
      },
    },
    extend: {
      colors: {
        slate: neutral,
        indigo: accent,
        // Platform identities, used only on their own connector cards.
        playstation: {
          DEFAULT: "oklch(0.55 0.17 255 / <alpha-value>)",
          deep: "oklch(0.36 0.15 262 / <alpha-value>)",
          light: "oklch(0.82 0.08 250 / <alpha-value>)",
        },
        xbox: {
          DEFAULT: "oklch(0.55 0.17 142 / <alpha-value>)",
          deep: "oklch(0.36 0.12 142 / <alpha-value>)",
          light: "oklch(0.85 0.1 142 / <alpha-value>)",
        },
        gog: {
          DEFAULT: "oklch(0.55 0.15 305 / <alpha-value>)",
          deep: "oklch(0.36 0.12 305 / <alpha-value>)",
          light: "oklch(0.84 0.08 305 / <alpha-value>)",
        },
        border: token("border"),
        input: token("input"),
        ring: token("ring"),
        background: token("background"),
        foreground: token("foreground"),
        primary: {
          DEFAULT: token("primary"),
          foreground: token("primary-foreground"),
        },
        secondary: {
          DEFAULT: token("secondary"),
          foreground: token("secondary-foreground"),
        },
        muted: {
          DEFAULT: token("muted"),
          foreground: token("muted-foreground"),
        },
        accent: {
          DEFAULT: token("accent"),
          foreground: token("accent-foreground"),
        },
        card: {
          DEFAULT: token("card"),
          foreground: token("card-foreground"),
        },
      },
      fontFamily: {
        sans: [
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
      },
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
    },
  },
  plugins: [],
};

export default config;
