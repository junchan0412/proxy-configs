# proxy-configs

以 Surge 为唯一分流源，通过 `scripts/generate.py` 统一生成并同步 Mihomo、Shadowrocket、Quantumult X、Egern 和 Loon 六大客户端配置。

这套配置采用**三层精简策略组架构**（面板仅保留 10 个核心可见组），将 AI 全解锁、防风控账号出口与日常高速代理清晰解耦，同时将微软/GitHub/Google 的大流量静态下载剥离至高速代理、对海外核心站点优雅拦截 QUIC 防止长时间超时，国内服务与局域网默认直连。所有公开模板均不包含任何占位节点、空代理集或私有订阅，导入后只需按客户端方式添加自己的节点或订阅即可使用。

## 配置下载

| 客户端 | 配置 | 使用方式 |
|---|---|---|
| Surge | [Surge.conf](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/surge/Surge.conf) | 从 URL 下载配置 |
| Mihomo | [mihomo.yaml](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/mihomo/mihomo.yaml) | 完整配置，补充节点或 `proxy-providers` |
| Mihomo YAML 覆写 | [mihomo-override.yaml](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/mihomo/mihomo-override.yaml) | 用于支持 YAML 覆写的客户端 |
| Mihomo JavaScript 覆写 | [mihomo-override.js](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/mihomo/mihomo-override.js) | 用于支持 `main(config)` 的客户端 |
| Shadowrocket | [shadowrocket.conf](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/shadowrocket/shadowrocket.conf) | 配置 → 添加配置 → 下载并使用 |
| Quantumult X | [quantumultx.conf](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/quantumultx/quantumultx.conf) | 下载配置，添加节点资源 |
| Egern | [egern.yaml](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/egern/egern.yaml) | 导入 YAML 配置 |
| Loon | [loon.lcf](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/loon/loon.lcf) | 导入配置，添加远程订阅 |

所有公开模板不含占位节点或占位订阅源；添加自己的订阅后，先更新外部资源、检查地区组匹配，再开启连接。

## 添加订阅

### Surge

在 `[Proxy Group]` 的 `机场合集` 一行末尾添加：

```ini
policy-path=你的Surge订阅地址
```

也可以直接在 `[Proxy]` 添加节点。公开模板中的 `账号合集` 默认继承 `机场合集`（开箱单订阅即可用）；如你有独立的洁净账号订阅，可将 `账号合集` 中的 `include-other-group=机场合集` 替换为专属 `policy-path`。

地区组按节点名称筛选，节点备注需包含常见地区标识（如 `香港`/`HK`、`台湾`/`TW`、`新加坡`/`SG`、`日本`/`JP`、`美国`/`US`、`欧洲`/`EU`/`英国`/`GB`/`德国`/`荷兰` 等）。

### Mihomo

在完整配置中添加自己的 `proxies` 或 `proxy-providers`（模板不含占位项）：

```yaml
proxy-providers:
  订阅:
    type: http
    url: https://example.com/your-mihomo-subscription
    path: ./proxies/subscription.yaml
    interval: 3600
    health-check:
      enable: true
      url: http://cp.cloudflare.com/generate_204
      interval: 600
```

策略组使用 `include-all: true` 读取配置中的节点和所有 provider，再按地区筛选。完整模板需要使用支持 `include-all` 和 DNS 规则模式的新版 Mihomo 内核。

已有订阅配置时，推荐使用 JavaScript 覆写。它保留原配置的节点、provider、监听端口、控制器和 TUN 设置，替换 DNS、策略组、分流规则和 geodata 下载地址。YAML 覆写由客户端按顶层字段合并。

### Shadowrocket

在首页添加自己的订阅，再下载并启用本仓库配置。地区组和自动组均通过 `policy-regex-filter` 从已导入节点中自动筛选。

### Quantumult X

在 `[server_remote]` 添加自己的 Quantumult X 格式订阅地址，或在 `[server_local]` 添加节点。更新 `Surge规则` 资源后，再选择策略。

### Egern

在 `policy_groups` 中找到 `机场合集`（或单独添加顶层 `proxies` / `urls`），填入自己的订阅地址：

```yaml
- select:
    name: 机场合集
    policies:
      - REJECT
    urls:
      - https://example.com/your-egern-subscription
    update_interval: 3600
```

其他地区组与账号组会展开该订阅池，并按地区正则保留对应节点。

### Loon

在 `[Remote Proxy]` 添加自己的 Loon 订阅即可，模板已与 Surge 同步策略组、分流规则、加密 DNS 和 `[Remote Filter]` 地区筛选器，同时保留原有实用去广告/工具插件。使用加密 DNS 时，请在 App 内关闭「加密 DNS 失败回落到普通 DNS」。

## 策略组架构

面板仅显示 **10 个顶层可见组**，底层节点池、自动 Smart 组和 6 大地区组（香港 / 台湾 / 新加坡 / 日本 / 美国 / 欧洲，合并英欧）全部隐藏归位，并全局过滤低质或未标地区节点：

| 层级 | 策略组 | 用途与默认选择 |
|---|---|---|
| 核心入口 | `PROXY` | 日常高速代理入口，默认走隐藏 Smart 组 `Auto`，可随时手切 6 大地区 |
| 核心入口 | `账号出口` | 防风控单地区洁净出口，默认走所选地区账号 Smart 组，也可直接手锁单个节点 |
| 核心入口 | `兜底` | 未命中规则的流量，默认 `PROXY`，可切 `DIRECT` |
| 业务分流 | `AI` | 默认走 `AI全解锁`（公开模板按日/美/欧洁净地区自动择优），也支持手切账号地区或单节点 |
| 业务分流 | `国际基础服务` | Google、GitHub 登录/API、Microsoft、Cloudflare、PayPal、Notion 等，默认 `账号出口` |
| 业务分流 | `国际媒体` | YouTube、Spotify、Netflix、Disney+、Twitch 等流媒体，与账号出口解耦，默认 `PROXY` |
| 业务分流 | `国际社媒` | Telegram、X、Reddit、Discord 等海外通信与社区，默认 `PROXY` |
| 业务分流 | `Emby` | 默认走亚太低延迟 `Emby自动`（仅含港/新/台/日），支持手切地区、`PROXY` 或 `DIRECT` |
| 业务分流 | `Game` | 游戏平台与海外联机，默认 `PROXY`，支持六大地区与 `DIRECT` |
| 业务分流 | `SpeedTest` | 默认 `DIRECT` 直连测速，也可在组内直接手选任意单节点测速 |

## 分流顺序

Surge 的 `pre-matching` 拦截优先执行，其余规则按配置顺序匹配：

1. 国内加密 DNS IP 直连、已知 App 自带 DoH 拦截、恶意 IP 拦截、海外核心站点 QUIC（UDP 443）优雅拦截与广告拦截；
2. 局域网/私网、邮件端口、NTP 授时、APNs 与中国区 Apple 直连；
3. AI 服务（`AI`）；
4. 国际媒体：YouTube、Spotify、Netflix、Disney+、Twitch（`国际媒体`）；
5. 大流量静态资源与下载 CDN 减负：`static.microsoft`、`objects/release-assets/raw/codeload.githubusercontent.com`、`storage.googleapis.com`、`dl.google.com` 等提前分流至高速 `PROXY`；
6. Google 全家桶生态（`国际基础服务`）；
7. 测速（`SpeedTest`）与开发/国际基础设施（GitHub、Cloudflare、PayPal、Notion、Wikipedia、Dropbox、AOL → `国际基础服务`）；
8. 海外通信与国际社媒（`国际社媒`）；
9. Apple / OneDrive / 中国区 Microsoft / 国内游戏直连，国际 Microsoft 走 `国际基础服务`，海外游戏走 `Game`；
10. 通用海外域名表（`PROXY`）；
11. 中国大陆域名与指定直连服务（`DIRECT`）；
12. 平衡模式国内 ASN / GeoIP 直连兜底与最终 `FINAL` 兜底。

公共规则快照保存在 `rules/source/`；Mihomo 和 Egern 使用各自原生格式规则文件；Quantumult X 使用带策略名称的 `routing.list`。规则来源记录在 [rules/sources.json](rules/sources.json)。

## 维护

公共分流源为 [surge/Surge.conf](surge/Surge.conf)。修改它后，在仓库根目录运行：

```sh
python3 scripts/generate.py
```

需要 Python 3.9+ 和 Ruby；脚本仅使用标准库。此命令会同步更新全部 6 个客户端配置、Mihomo 覆写和原生规则文件。

刷新上游规则快照：

```sh
python3 scripts/generate.py --refresh-rules
```

从本地按章节拆分的 Surge 配置和 Loon 基础配置导入：

```sh
python3 scripts/generate.py \
  --source '根配置/Surge/Surge.conf' \
  --loon-source '根配置/Loon/loon.lcf' \
  --refresh-rules
```

`根配置/` 和 `private-backup/` 已加入 Git 忽略。公开配置不包含订阅地址、占位节点、本机控制接口和 MITM 证书。

校验导入逻辑、幂等性与 Mihomo 原生规则加载：

```sh
python3 -m unittest discover -s tests
python3 scripts/check-native.py /path/to/mihomo
```

已有 `Country.mmdb` 和 `ASN.mmdb` 时，可追加 `--geodata-dir /path/to/geodata` 使用本地数据库。

## 已知差异与原生适配

- **订阅容器与代理集差异**：Surge 需要通过 `[Proxy Group]` 中的 `机场合集`/`账号合集` 挂载 `policy-path`；Mihomo、Shadowrocket、Quantumult X 和 Loon 均在顶层原生管理订阅/代理集，因此**不生成多余的 `机场合集` 与 `账号合集` 策略组**，改由各客户端原生过滤机制直接从订阅池筛选节点。Egern 因通过策略组 `urls` 挂载订阅，仅保留 1 个隐藏的 `机场合集` 挂载点（移除 `账号合集`），且仅在叶子组启用 `flatten`。
- **账号出口与 AI 稳定策略**：Surge 使用支持站点粘性的 Smart 组；Mihomo、Shadowrocket、Loon、Egern 对 `账号-*` 与 `AI全解锁` 采用原生 `fallback`（Quantumult X 采用原生 `available`），保证账号/AI 固定首台健康节点不因延迟抖动乱跳 IP、仅在失效时自动容灾；日常地区组、`Auto`、`Emby自动` 仍按延迟择优（Egern 使用原生 Smart）。
- **正则精准筛选**：Mihomo 使用原生 `filter` + `exclude-filter`（无前瞻嵌套）；所有非 Surge 客户端的 `账号出口` 与 `AI` 均自动剔除香港、澳门、中国回国、俄罗斯、`ikuuu` 及套餐信息行，同时不误杀 `广港IEPL 日本` 等中转前缀节点，并支持自动识别 `GPT`/`Gemini`/`Claude`/`AI`/`家宽`/`住宅`/`原生`/`ISP` 节点。
- **QUIC 拦截规则**：Surge 使用 `PROTOCOL,UDP/QUIC` + `REJECT-NO-DROP`，Mihomo 自动转换为 `NETWORK,UDP` + `REJECT`，Egern 使用原生 `protocol: udp/quic` + `REJECT`，Shadowrocket/Loon 转换为 `PROTOCOL,UDP` + `REJECT`。
- **规则类型支持范围**：Mihomo 不支持 `URL-REGEX` 与 `USER-AGENT`（快照中省略 41 条 URL 与 15 条 UA 规则，详见 [rules/unsupported.json](rules/unsupported.json)）；Quantumult X 不支持逻辑规则（`AND`/`OR`）、进程规则与 URL 规则；Egern 快照不含 120 条进程规则，逻辑规则以原生 `and`/`or` 表达。
- **重写与 MITM**：URL 重写与请求头重写在 Surge、Shadowrocket、Quantumult X 和 Egern 中提供；HTTPS 重写需在客户端内自行创建并信任 MITM 证书。

## 参考与许可

参考的规则组织、客户端格式与订阅模板来源：

- [QuixoticHeart/rule-set](https://github.com/QuixoticHeart/rule-set)
- [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script)
- [dler-io/Rules](https://github.com/dler-io/Rules)
- [Loyalsoldier/surge-rules](https://github.com/Loyalsoldier/surge-rules)
- [fmz200/wool_scripts](https://github.com/fmz200/wool_scripts)

客户端格式说明：[Surge](https://manual.nssurge.com/)、[Mihomo](https://wiki.metacubex.one/)、[Loon](https://nsloon.app/docs/)、[Quantumult X 官方示例](https://github.com/crossutility/Quantumult-X/blob/master/sample.conf)、[Egern](https://egernapp.com/docs/configuration/example/)。

原创配置与脚本采用 [MIT](LICENSE)。上游规则和资源保留各自许可；QuixoticHeart 的规则适用 [GPL-3.0](rules/LICENSE.GPL-3.0)。Loon 基础配置保留 iKeLee / luestr/ProxyResource 的署名与 CC BY-NC-SA 4.0 许可。
