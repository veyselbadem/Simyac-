from dataclasses import dataclass, field

@dataclass
class MCPServerConfig:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    enabled: bool = True

@dataclass
class MCPToolDescriptor:
    server_name: str
    tool_name: str
    description: str
    input_schema: dict = field(default_factory=dict)

class MCPClient:
    def __init__(self, transport=None):
        self._servers: dict[str, MCPServerConfig] = {}
        self._transport = transport

    @staticmethod
    def build_rpc_request(method: str, params: dict | None = None, req_id: int = 1) -> dict:
        return {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}

    def register_server(self, config: MCPServerConfig) -> None:
        self._servers[config.name] = config

    def list_servers(self) -> list[MCPServerConfig]:
        return list(self._servers.values())

    def discover_tools(self, server_name: str) -> list[MCPToolDescriptor]:
        if server_name not in self._servers:
            raise KeyError(f"Bilinmeyen MCP sunucusu: {server_name}")
        if self._transport:
            resp = self._transport(server_name, self.build_rpc_request("tools/list"))
            return [
                MCPToolDescriptor(
                    server_name=server_name,
                    tool_name=t["name"],
                    description=t.get("description", ""),
                    input_schema=t.get("inputSchema", {}),
                )
                for t in resp.get("result", {}).get("tools", [])
            ]
        return []

    def call_tool(self, server_name: str, tool_name: str, arguments: dict) -> dict:
        if server_name not in self._servers:
            raise KeyError(f"Bilinmeyen MCP sunucusu: {server_name}")
        req = self.build_rpc_request("tools/call", {"name": tool_name, "arguments": arguments})
        if self._transport:
            return self._transport(server_name, req)
        return {"jsonrpc": "2.0", "id": 1, "result": {"ok": True, "mock": True}}
