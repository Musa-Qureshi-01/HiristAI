import { ImageResponse } from "next/og";

export const alt = "HiristAI — Find the right roles. Apply with confidence.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        width: "100%",
        height: "100%",
        padding: 80,
        background: "#f6f8f6",
        color: "#233b35",
      }}
    >
      <div style={{ display: "flex", fontSize: 32 }}>
        Hirist<span style={{ color: "#17665a" }}>AI</span>
      </div>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          fontSize: 68,
          lineHeight: 1.12,
          letterSpacing: -3,
        }}
      >
        <span>Find the right roles.</span>
        <span style={{ color: "#17665a" }}>Apply with confidence.</span>
      </div>
      <div style={{ display: "flex", fontSize: 24, color: "#586b64" }}>
        In development · Early access
      </div>
    </div>,
    size,
  );
}
