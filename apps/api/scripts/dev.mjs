import { spawn } from "node:child_process";
import { access, mkdir } from "node:fs/promises";
import { constants } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

async function prepareCacheDirectory(path) {
  try {
    await mkdir(path, { recursive: true });
    await access(path, constants.W_OK);
    return true;
  } catch {
    return false;
  }
}

const fallbackCache = join(tmpdir(), "hiristai-uv-cache");
const configuredCache = process.env.UV_CACHE_DIR;
if (!configuredCache || !(await prepareCacheDirectory(configuredCache))) {
  process.env.UV_CACHE_DIR = fallbackCache;
}

if (!(await prepareCacheDirectory(process.env.UV_CACHE_DIR))) {
  console.error(`Unable to create a writable uv cache at ${process.env.UV_CACHE_DIR}.`);
  process.exit(1);
}

const uvicornArgs = [
  "run", "--locked", "uvicorn", "src.main:app", "--host", "127.0.0.1", "--port", "4001",
];
if (!process.argv.includes("--no-reload")) uvicornArgs.push("--reload");

const child = spawn("uv", uvicornArgs, { stdio: "inherit", env: process.env });

child.on("error", (error) => {
  console.error(`Could not start the API development server: ${error.message}`);
  process.exitCode = 1;
});

child.on("exit", (code, signal) => {
  process.exitCode = code ?? (signal ? 1 : 0);
});
