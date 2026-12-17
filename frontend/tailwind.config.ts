import type { Config } from "tailwindcss";

// Chalkboard theme. See docs/design/chalkboard/HANDOFF.md.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        board: "#14221D", // page background, side columns
        surface: "#1B2D26", // main work area, panels, dialogs
        ledge: "#2C4439", // selected rows, quiet buttons, tags
        line: "#345045", // dividers (decorative only)
        edge: "#7C9788", // borders of buttons, inputs and cards
        chalk: "#F3F1E7", // main text
        dust: "#B3C2B7", // secondary text, captions, placeholders
        butter: "#F3D67C", // main button, focus ring, links, current item
        "butter-ink": "#1A241C", // text on butter
        correct: "#A9E0B8",
        "correct-bg": "#1F3D30",
        wrong: "#F5BE8E",
        "wrong-bg": "#3A2E1F",
        error: "#FFB3A8",
        "error-bg": "#42261F",
        load: {
          low: "#9FD0EA",
          medium: "#C3BBF4",
          high: "#F2B3C6",
          track: "#4A6A5C",
        },
        code: {
          bg: "#0F1A16",
          line: "#1B2D26",
          text: "#E6EADF",
          keyword: "#F2B3C6",
          function: "#9FD0EA",
          string: "#A9E0B8",
          number: "#F3D67C",
          comment: "#A3B5A9",
          gutter: "#8DA396",
        },
      },
      fontFamily: {
        head: ["var(--font-head)", "Rockwell", "Georgia", "serif"],
        sans: ["var(--font-sans)", "Segoe UI", "sans-serif"],
        mono: ["var(--font-mono)", "Menlo", "monospace"],
      },
      fontSize: {
        display: ["32px", "38px"],
        title: ["24px", "29px"],
        heading: ["19px", "24px"],
        gauge: ["38px", "38px"],
        body: ["16px", "24px"],
        ui: ["15px", "22px"],
        small: ["14px", "21px"],
        caption: ["13px", "20px"],
        code: ["15px", "25px"],
      },
      borderRadius: { tag: "4px", control: "6px", inset: "8px", panel: "10px" },
      boxShadow: { float: "0 16px 40px rgba(0,0,0,.45)" },
    },
  },
  plugins: [],
};

export default config;
