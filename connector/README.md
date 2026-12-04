# 接入 qgis-mcp 连接器

本仓库复用上游开源项目 [nkarasiak/qgis-mcp](https://github.com/nkarasiak/qgis-mcp)（GPLv2），不分发其二进制。以下为接入步骤。

## 1. QGIS 侧
QGIS → 插件管理 → 从 ZIP 安装上游 release 的 `qgis_mcp_plugin` → 启用 → 工具栏 MCP 设置中勾选自启，确认 `Server: running on port 9876`。

## 2. 环境
安装 uv：`curl -LsSf https://astral.sh/uv/install.sh | sh`，验证 `uvx --version`。

## 3. MCP 客户端配置（stdio）

```json
{
  "mcpServers": {
    "qgis": {
      "command": "uvx",
      "args": ["--from", "https://github.com/nkarasiak/qgis-mcp/archive/refs/heads/main.zip", "qgis-mcp-server"]
    }
  }
}
```

- 豆包等客户端：设置 → 工具/插件/开发者选项 → 添加 MCP → 命令 `uvx` + 上述参数
- 若客户端仅支持 HTTP/SSE：`uvx mcp-proxy --sse-port 8080 -- uvx --from <上游地址> qgis-mcp-server`，填 `http://localhost:8080/sse`
- 离线环境：从上游仓库构建 wheel（`uv build`），把 `--from` 换成本地 wheel 路径

## 限制
QGIS 与 MCP 服务均在本机 localhost:9876——纯云端客户端无法直连，需可运行本地进程的桌面客户端。
