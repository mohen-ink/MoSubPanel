# MoSubPanel

轻量、零外部 Web 框架依赖（仅需 Python 3.11+ 与 PyYAML）的自建代理订阅管理、Realm 中转联动与多机统一流量监控面板。

## 核心特性

- **订阅管理（100% 兼容 Clash Meta / Mihomo）**
  - 支持 `vless://`（含 REALITY、`support-x25519mlkem768`、VLESS Encryption `mlkem768x25519plus` 及 Shadowrocket Base64 格式）、`hysteria2://` / `hy2://`（含 `pinSHA256`、`alpn`、`sni`）、`trojan://`、`vmess://`、`ss://` 单条/批量一键导入。
  - 同时兼容本地 Xray JSON 配置文件来源。
  - 支持节点启用/禁用、编辑、重命名、拖拽/上下排序、删除，以及 Clash YAML 实时预览与订阅二维码。
  - 完整保留 `/sub?token=...`、`/sub/<token>` 与 `/health` 接口。
- **Realm 中转联动**
  - 每个直连节点支持一键开启/关闭中转，自动顺延分配空闲端口，并按协议自动匹配 TCP / UDP（如 Hysteria2 自动启用端点级 UDP 转发）。
  - 自动备份并原子更新 `/etc/realm/config.toml`，重载 `realm.service`，并在页面清晰提示需手动放行的防火墙端口与协议（不擅自改动本机防火墙规则）。
  - 支持在独立视图查看 Realm 服务状态、日志与管理自定义非订阅转发规则。
- **多机统一流量统计（轻量 Agent）**
  - 单文件零依赖 Python Agent（`agent/mo_traffic_agent.py`），通过独立的 `iptables`/`ip6tables` `mangle` 纯计数链（`MO_ACCT_IN` / `MO_ACCT_OUT`）按端口统计 TCP/UDP 精确上下行流量，并读取主网卡 `/proc/net/dev` 与系统负载，完全不干扰防火墙策略。
  - 面板端使用 SQLite 持久化增量统计，支持今日 / 当前账单周期 / 累计流量、月额度进度条（可选按出站 `TX` 或双向 `Total` 计费，适合 GCP/Azure/国内中转机）、近 14/30 天趋势图。
  - 支持从面板一键生成安装命令，并自动热同步每台机器的监控端口列表，无需手动重启 Agent。

- **GitHub 在线更新与自动发版**
  - 面板「系统设置」页支持检查 `mohen-ink/MoSubPanel` GitHub Releases 最新版本、查看更新日志并一键下载（支持可选加速前缀与 SHA-256 校验）、自动备份回滚与平滑重启，升级过程严格保留 `config.json`、`data/` 与 `logs/`。
  - 内置 `.github/workflows/release.yml`，推送 `vx.y.z` 标签时自动校验版本号、从 `CHANGELOG.md` 提取更新说明并打包发布 GitHub Release（默认每次修订递增 `z+1`）。

## 目录结构

```text
MoSubPanel/
├── .github/workflows/
│   └── release.yml            # 推送 vx.y.z 标签自动读取 CHANGELOG 发布 Release
├── VERSION                    # 当前面板版本号（vx.y.z）
├── CHANGELOG.md               # 版本更新日志
├── server.py                  # HTTP 服务、静态面板托管与 REST API
├── auth.py                    # PBKDF2-SHA256 密码哈希 + HMAC Cookie 会话 + 防爆破限速
├── parser.py                  # URI / Xray 配置解析与 Clash YAML 生成
├── realm.py                   # Realm 2.x TOML 读写、备份与 systemd 联动
├── storage.py                 # 原子配置存储与 SQLite 流量统计仓库
├── updater.py                 # GitHub Releases 检查、校验与安全热更新
├── agent/
│   └── mo_traffic_agent.py    # 统一轻量流量上报 Agent
├── static/
│   ├── index.html             # 单页 Web 控制台
│   ├── app.css                # 样式表（零外部 CDN）
│   └── app.js                 # 前端逻辑、SVG 趋势图与客户端二维码
├── deploy/
│   └── xray-clash-sub.service # systemd 服务模板
└── config.example.json        # 示例配置文件
```

## 快速部署

1. 将项目文件上传到服务器（如 `/opt/mosubpanel` 或 `/root/mohen/xray-clash-sub`）。
2. 复制 `config.example.json` 为 `config.json`（或保留已有旧版 `config.json`，首次启动自动平滑迁移）。
3. 首次启动可通过环境变量指定初始密码：
   ```bash
   MOSUB_INIT_PASSWORD='YourStrongPassword' python3 server.py
   ```
4. 配置 systemd 服务与 Nginx/OpenResty 反向代理到 `http://127.0.0.1:18900`。
5. 登录面板 → **流量统计** → 添加机器并复制一键安装命令到落地机/中转机执行即可接入监控。
