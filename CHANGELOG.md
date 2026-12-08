# 更新日志（Changelog）

本项目遵循 `vx.y.z` 语义化版本号格式；无特殊说明时每次发布默认递增修订号（`z+1`）。

## [v0.1.2] - 2026-12-08

### 修复
- **静态资源自动防缓存（解决更新后按钮无响应）**：服务端输出 `index.html` 时自动为 `/static/app.css` 与 `/static/app.js` 附加版本号与文件内容哈希（`?v=<ver>-<hash>`），并增强 `Cache-Control` 响应头，避免在 Cloudflare CDN 或浏览器缓存旧版脚本时出现页面已更新但脚本未生效的问题。

## [v0.1.1] - 2026-12-08

### 优化
- **内置更新仓库地址**：将 GitHub 更新仓库固定内置为 `mohen-ink/MoSubPanel`，接口与「系统设置」页不再允许修改仓库地址，仅保留可选的「下载加速源（`github_proxy`）」配置，界面更简洁安全。

## [v0.1.0] - 2026-12-08

### 新增
- **订阅与节点管理**：支持 `vless://`（含 REALITY、`support-x25519mlkem768`、VLESS Encryption 及 Shadowrocket Base64 格式）、`hysteria2://` / `hy2://`、`trojan://`、`vmess://`、`ss://` 单条/批量导入与本地 Xray JSON 配置解析，生成 Clash Meta / Mihomo 订阅并支持上游订阅合并。
- **Realm 中转联动**：支持为节点一键开启/关闭 Realm 中转、自动分配空闲端口、自动匹配 TCP/UDP 协议，并以异步延迟方式平滑重载 `realm.service`，避免经中转访问面板时断连。
- **多机统一流量监控**：提供单文件轻量流量 Agent（`agent/mo_traffic_agent.py`），支持按订阅节点自动创建与同步监控服务器、按单机计费口径（入站/出站/双向）统计流量与趋势图，并支持 `/sub` 响应头回传 `subscription-userinfo` 与 `profile-web-page-url`。
- **GitHub 在线更新与自动发版**：支持在「系统设置」页检查 GitHub Releases 最新版本、查看更新日志并一键下载校验覆盖代码与平滑重启；新增 GitHub Actions 自动发版工作流，推送 `vx.y.z` 标签时自动读取 `CHANGELOG.md` 发布 Release。
