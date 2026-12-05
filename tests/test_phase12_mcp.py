from simyaci.mcp.client import MCPClient, MCPServerConfig

def test_mcp_client_mock_flow():
    def fake_transport(server, req):
        if req["method"] == "tools/list":
            return {"result": {"tools": [{"name": "ping", "description": "Test"}]}}
        return {"result": {"ok": True, "echo": req["params"]["arguments"]}}

    client = MCPClient(transport=fake_transport)
    client.register_server(MCPServerConfig(name="local", command="echo"))
    assert len(client.list_servers()) == 1
    tools = client.discover_tools("local")
    assert len(tools) == 1 and tools[0].tool_name == "ping"
    out = client.call_tool("local", "ping", {"msg": "selam"})
    assert out["result"]["echo"]["msg"] == "selam"
