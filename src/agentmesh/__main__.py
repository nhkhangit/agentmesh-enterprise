"""CLI entrypoint for AgentMesh Enterprise (HTTP console/A2A/MCP/Voice or MCP stdio)."""

from __future__ import annotations

import argparse

from agentmesh.mcp.stdio import serve_stdio
from agentmesh.runtime import AgentMeshRuntime
from agentmesh.server.stdlib_server import create_stdlib_server


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentMesh Enterprise Runtime")
    parser.add_argument("--mode", choices=("http", "mcp-stdio"), default="http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--db", default=":memory:")
    args = parser.parse_args()

    if args.mode == "mcp-stdio":
        serve_stdio(db_path=args.db)
        return

    runtime = AgentMeshRuntime.create(
        db_path=args.db,
        public_base_url=f"http://{args.host}:{args.port}",
    )
    server = create_stdlib_server(runtime, host=args.host, port=args.port)
    print(f"AgentMesh Enterprise listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
