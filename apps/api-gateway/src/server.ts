import type { Server, Socket } from "node:net";
import { createServer } from "node:http";
import { InternalJwtSigner } from "./auth/internal-jwt-signer.js";
import { createGatewayApp } from "./app.js";
import { loadGatewayConfig, type GatewayConfig } from "./config/gateway-config.js";

const SHUTDOWN_GRACE_MS = 10_000;

export async function startGateway(
    config: GatewayConfig = loadGatewayConfig(),
): Promise<ReturnType<typeof createServer>> {
  const internalJwtSigner = new InternalJwtSigner(config.internalJwt);
  await internalJwtSigner.initialize();
  const server = createServer(
    createGatewayApp(config, { internalJwtSigner }),
  );
    const sockets = new Set<Socket>();
    let shuttingDown = false;

    server.on("connection", (socket) => {
        sockets.add(socket);
        socket.on("close", () => sockets.delete(socket));
    });

    const shutdown = (signal: string) => {
        if (shuttingDown) {
            return;
        }

        shuttingDown = true;
        console.info(`Received ${signal}; draining API Gateway connections.`);
        const forceCloseTimer = setTimeout(() => {
            for (const socket of sockets) {
                socket.destroy();
            }
        }, SHUTDOWN_GRACE_MS);
        forceCloseTimer.unref();

        server.close((error) => {
            clearTimeout(forceCloseTimer);
            process.exitCode = error ? 1 : 0;
        });
    };

    process.once("SIGTERM", () => shutdown("SIGTERM"));
    process.once("SIGINT", () => shutdown("SIGINT"));
    server.listen(config.port, () => {
        console.info(`HiristAI API Gateway listening on port ${config.port}`);
    });

    return server;
}

const launchedDirectly =
    process.argv[1]?.endsWith("server.ts") ||
    process.argv[1]?.endsWith("server.js");

if (launchedDirectly) {
  void startGateway();
}
