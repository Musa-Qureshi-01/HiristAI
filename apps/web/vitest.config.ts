import { defineConfig } from "vitest/config";

// Next preserves JSX for its own compiler; render tests need a JSX transform.
export default defineConfig({
  resolve: { tsconfigPaths: true },
  oxc: { jsx: { runtime: "automatic" } },
});
