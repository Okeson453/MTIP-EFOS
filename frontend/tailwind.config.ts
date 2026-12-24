import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        terminal: {
          bg: "#07090c",
          panel: "#0d1117",
          line: "#1c2430",
          muted: "#8b98a8",
          text: "#e6edf5",
          accent: "#d4a017",
          up: "#3fb950",
          down: "#f85149",
          info: "#58a6ff",
        },
      },
      fontFamily: {
        sans: ["IBM Plex Sans", "Segoe UI", "sans-serif"],
        mono: ["IBM Plex Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
