# proxy-configs

以 Surge 为唯一分流源，通过 `scripts/generate.py` 同步 Surge、Mihomo、Stash、Shadowrocket、Quantumult X、Egern 和 Loon 七个客户端的配置。

当前配置现状、客户端差异和中国大陆用户优化清单见 [配置报告](CONFIG_REPORT.md)。Surge 实机模块保持独立，其他客户端不会同步 Surge 的 `Self-Use Rules` 内容。

这套配置采用**三层精简策略组架构**（面板仅保留 10 个核心可见组），将 AI 服务、账号出口与日常高速代理分开管理，同时将微软/GitHub/Google 的大流量静态下载剥离至高速代理、对海外核心站点优雅拦截 QUIC 防止长时间超时，国内服务与局域网默认直连。所有公开模板均不包含任何占位节点、空代理集或私有订阅，导入后需添加自己的节点或订阅。Stash 首次使用还需手选 AI 出口。

## 配置下载

| 客户端 | 配置 | 使用方式 |
|---|---|---|
| Surge | [Surge.conf](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/surge/Surge.conf) | 从 URL 下载配置 |
| Mihomo | [mihomo.yaml](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/mihomo/mihomo.yaml) | 完整配置，补充节点或 `proxy-providers` |
| Mihomo YAML 覆写 | [mihomo-override.yaml](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/mihomo/mihomo-override.yaml) | 用于支持 YAML 覆写的客户端 |
| Mihomo JavaScript 覆写 | [mihomo-override.js](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/mihomo/mihomo-override.js) | 用于支持 `main(config)` 的客户端 |
| Stash 5.1+ | [stash.yaml](https://raw.githubusercontent.com/junchan0412/proxy-configs/main/stash/stash.yaml) | 导入独立配置，添加订阅后在 `AI` 组选择节点 |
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

普通地区组按节点名称筛选，节点备注需包含常见地区标识（如 `香港`/`HK`、`台湾`/`TW`、`新加坡`/`SG`、`日本`/`JP`、`美国`/`US`、`欧洲`/`EU`/`英国`/`GB`/`德国`/`荷兰` 等）。Surge 的账号组沿用 `账号合集` 和地区筛选，不要求单项 AI 标签。

公开模板的 `AI全解锁` 只从日本、美国和欧洲三个账号组中筛选带完整 `[GPT|Gemini|Claude]` 标签的节点。三项须在同一对方括号中，顺序、大小写和空格不限。检测由 Sub-Store 等订阅端工具完成。没有完整标签时，请在 `AI` 中手选有节点的 `账号出口` 或账号地区。[Smart 权重](https://manual.nssurge.com/policy-groups/smart.html)会影响选点，无法保证出口固定。需要固定节点时，请在 `账号出口` 中直接选择单个节点。

局域网域名 `*.lan`、`home.arpa`、`*.home.arpa` 和 `*.localdomain` 使用[系统 DNS](https://manual.nssurge.com/dns/local-dns-mapping.html)，并加入 `always-real-ip`。请确保当前网络的系统 DNS 能解析这些名称。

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

策略组使用 `include-all: true` 读取配置中的节点和所有 provider，再按地区筛选。建议使用 Mihomo v1.19.33 或更新版本，支持 DNS 规则模式和 `empty-fallback`。

`AI` 默认走 `AI候选`。它从普通订阅中按名称筛选日本、美国和欧洲节点，按顺序使用首个健康节点，无需 Sub-Store 或解锁标签。`账号出口` 和各 `账号-地区` 组仅收录名称带 GPT、Claude 或 Gemini 任一标签的节点，并排除港澳、回国、俄罗斯及套餐信息。没有匹配节点时，`AI候选` 和各账号地区组回退到 `REJECT`。也可以在 `AI` 中手选日本、美国、欧洲、新加坡或台湾的普通节点。健康检查只验证连通性，不能确认各 AI 服务是否可用。

已有订阅配置时，推荐使用 JavaScript 覆写。它保留原配置的节点、provider、监听端口、控制器和 TUN 设置，替换 DNS、策略组、分流规则和 geodata 下载地址。YAML 覆写由客户端按顶层字段合并。

### Stash 5.1+

导入 [stash/stash.yaml](stash/stash.yaml)，在本地副本中添加顶层 `proxies` 或 `proxy-providers`。使用 Sub-Store 时，填入已运行解锁检测脚本的 Stash 或 Clash 格式订阅地址，并保留检测标签。示例中的地址需替换为自己的订阅。

```yaml
proxy-providers:
  订阅:
    url: https://example.com/your-stash-subscription
    interval: 3600
```

**首次使用请打开 `AI` 组手选节点。** 默认选中 `REJECT`，避免缺少标签时因空组而直连。订阅更新后，组内会自动列出带完整 `[GPT|Gemini|Claude]` 标签的节点，允许顺序、大小写和空格不同。单项标签、家宽或原生等备注不会单独入选。模板只读取标签，检测由订阅端完成，实际可用性可能随时间变化。

缺少完整标签时，可选已有单项标签节点的 `账号出口` 或账号地区组。Stash 空组可能直连。无任何标签时，保留 `AI` 的 `REJECT`，并检查 `国际基础服务` 是否需要手选 `PROXY`。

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

普通地区组按地区展开订阅池。`账号出口` 只列出五个账号地区组和 `REJECT`，地区组从订阅池筛选同时符合地区和 AI 标签的节点。

### Loon

在 `[Remote Proxy]` 添加自己的 Loon 订阅。`[Plugin]` 只保留 Sub-Store 和 Script-Hub。自用分流请另加 Loon 插件，避免重复写入 `[Rule]`。使用加密 DNS 时，请在 App 内关闭「加密 DNS 失败回落到普通 DNS」。

Loon 使用 [原生订阅规则](https://nsloon.app/docs/Loon/config-example) 章节 `[Remote Rule]`，订阅引用只指定策略、标签和启用状态。`no-resolve` 保留在单条 IP 规则上。按 [Loon 3.0.3+ 规则优先级](https://nsloon.app/docs/Rule/)，域名请求先匹配域名，再解析并匹配 IP。本地规则优先于插件和订阅，所有规则未命中时才使用 `FINAL`。生成器会把订阅中优先级更高的具体域名放在有冲突的本地后缀规则前，例如 `gemini.google` 仍走 `AI`。

## 非 Surge 客户端的账号筛选与工具

`账号出口` 只接收带有独立 GPT、Claude 或 Gemini 标签的节点，大小写不限。`账号-日本` 等五个账号地区组还要求地区匹配。`日本 01` 只进入普通地区组，`日本 01 [GPT]` 同时进入普通日本组和账号日本组。`AI全解锁` 仍要求同一方括号中有三项完整标签。建议保留方括号或在标签两侧留空格。

**无标签订阅**仍可用于普通地区组和 Mihomo 的 `AI候选`。`国际基础服务` 默认走 `账号出口`，请先确认选中的账号地区有节点。若可接受普通代理出口，可将 `国际基础服务` 手选为 `PROXY`。

| 客户端 | Sub-Store 和 Script-Hub 的使用方式 |
|---|---|
| Loon | `[Plugin]` 已启用这两个插件。重新导入旧模板时不继承原插件、脚本、重写、MITM 或本地分流规则。 |
| Egern | `modules` 预置两项，默认关闭，按需启用。[模块格式](https://egernapp.com/docs/configuration/modules/) |
| Stash | 在[覆写](https://stash.wiki/configuration/override)中分别导入 [Sub-Store](https://raw.githubusercontent.com/sub-store-org/Sub-Store/master/config/Stash.stoverride) 和 [Script-Hub](https://raw.githubusercontent.com/Script-Hub-Org/Script-Hub/main/modules/script-hub.stash.stoverride)。 |
| Shadowrocket | 在模块管理中单独导入 [Sub-Store](https://raw.githubusercontent.com/sub-store-org/Sub-Store/master/config/Surge-Noability.sgmodule) 和 [Script-Hub](https://raw.githubusercontent.com/Script-Hub-Org/Script-Hub/main/modules/script-hub.rocket.module)。 |
| Quantumult X | 在 `[rewrite_remote]` 预置两项远程重写，默认关闭，按需启用。 |
| Mihomo | 保留原生订阅和筛选机制，无需安装模块。 |

以上模板不再内置 Surge 的 URL 重写、请求头脚本或 MITM 主机。升级后若仍看到旧插件，请检查客户端单独保存的模块和覆写。工具来源见 [Sub-Store 配置说明](https://github.com/sub-store-org/Sub-Store/blob/master/config/README.md) 与 [Script-Hub 模块目录](https://github.com/Script-Hub-Org/Script-Hub/tree/main/modules)。

## 策略组架构

Surge 面板显示 **10 个顶层策略组**，隐藏节点池、自动组和六个地区组（香港、台湾、新加坡、日本、美国、欧洲）。地区筛选依据节点名称，无法核验实际出口位置或线路质量。

| 层级 | 策略组 | 用途与默认选择 |
|---|---|---|
| 核心入口 | `PROXY` | 日常高速代理入口，默认走隐藏自动组 `Auto`，可随时手切 6 大地区 |
| 核心入口 | `账号出口` | 默认走 `账号-日本`。Egern 通过地区组选择，其他客户端还可手选组内单个节点 |
| 核心入口 | `兜底` | 未命中规则的流量，默认 `PROXY`，可切 `DIRECT` |
| 业务分流 | `AI` | Mihomo 默认走 `AI候选`，Stash 默认 `REJECT`，其他客户端默认走 `AI全解锁`。可手选账号地区或单节点 |
| 业务分流 | `国际基础服务` | Google、GitHub 登录/API、Microsoft、Cloudflare、PayPal、Notion 等，默认 `账号出口` |
| 业务分流 | `国际媒体` | YouTube、Spotify、Netflix、Disney+、Twitch 等流媒体，与账号出口解耦，默认 `PROXY` |
| 业务分流 | `国际社媒` | Telegram、X、Reddit、Discord 等海外通信与社区，默认 `PROXY` |
| 业务分流 | `Emby` | 默认走亚太低延迟 `Emby自动`（仅含港/新/台/日），支持手切地区、`PROXY` 或 `DIRECT` |
| 业务分流 | `Game` | 游戏平台与海外联机，默认 `PROXY`，支持六大地区与 `DIRECT` |
| 业务分流 | `SpeedTest` | 默认 `DIRECT` 直连测速，也可在组内直接手选任意单节点测速 |

## DNS 与隐私

保持规则模式、增强模式或 VPN 接管，并让 `兜底` 选择 `PROXY`。域名先按服务和大陆域名表匹配。未知域名直接交给兜底策略，国内 ASN 和 GeoIP 只检查已经取得的 IP。代价是未收录的国内域名可能走代理。需要直连时，在通用海外规则之前添加已核实的精确域名。

- **Surge** 接管进入虚拟接口的 53 端口查询。直连站点共用阿里和腾讯两路 DoH。局域网管理域名保留系统 DNS，代理域名优先由节点解析。保留加密 DNS 证书校验。代理服务器自身如果用域名，需要本地解析，直接把所有 DNS 改成跟随代理可能触发循环。详见 [Surge 加密 DNS](https://manual.nssurge.com/dns/encrypted-dns.html) 和 [IP 规则](https://manual.nssurge.com/rules/ip.html)。
- **真实 IP 例外**限于系统联网检测、常用授时、游戏主机和内网管理等场景。Google STUN 不再指定系统 DNS，Twilio STUN/TURN 不再要求真实地址。普通浏览器访问指定公共中继时使用代理，节点须支持 UDP。视频通话仍需按应用验证。
- **HTTPS 解密**仅保留 Google 中国域名跳转和 Abema 接口所需的 7 个主机，排除 iCloud、Apple 登录和指定支付入口。GitHub 保留客户端语言。独立模块可以增加主机，启用模块后应查看生效列表。[Surge MITM 文档](https://manual.nssurge.com/http/mitm.html)说明了排除项顺序。
- **复测**先在 [BrowserLeaks](https://browserleaks.com/dns) 和 [IPLeak](https://ipleak.net/) 对比公网地址和解析器，再用 [IPCheck](https://ipcheck.ing/) 单独核对 WebRTC。自动组可能按站点选择不同地区，零解析器代表缺少样本。测试结果只适用于当时的浏览器、网络和节点。切换网络、更新订阅或更改模块后请重新检查。

## 分流顺序

Surge 的 `pre-matching` 拦截优先执行，其余规则按配置顺序匹配：

1. 国内加密 DNS IP 直连，拦截指定的应用内 DoH 和恶意 IP。Google Fonts 两个精确域名直连，随后限制 `gemini.google` 等站点的 UDP/QUIC 443 流量。
2. 先匹配 AdBlock，再将 `api.statsig.com` 交给 `AI`，随后用秋风规则拦截广告。联网探测、局域网、邮件端口、NTP 授时、APNs 和中国区 Apple 直连。
3. 在 AI 规则集之前指定 `gateway.icloud.com` 直连、`api.github.com` 走 `国际基础服务`。其余匹配 AI 规则的请求走 `AI`。
4. 将 `edgedl.me.gvt1.com` 及其子域优先分配给 `PROXY`，避免被 YouTube 的 `gvt1.com` 后缀规则覆盖。`redirector.gvt1.com` 等媒体请求仍走 `国际媒体`。
5. GitHub 发布包、对象和容器层，VS Code 扩展、NuGet、Microsoft 软件包、Google 下载、Python 包及 Kubernetes 下载等静态资源走 `PROXY`，减少账号出口的下载流量。
6. Google 全家桶生态（`国际基础服务`）；
7. 测速（`SpeedTest`）与开发/国际基础设施（GitHub、Cloudflare、PayPal、Notion、Wikipedia、Dropbox、AOL → `国际基础服务`）；
8. 海外通信与国际社媒（`国际社媒`）；
9. Apple、OneDrive、中国区 Microsoft、Steam 内容下载和国内游戏直连。国际 Microsoft 走 `国际基础服务`，海外游戏走 `Game`。
10. 通用海外域名表（`PROXY`）；
11. 中国大陆域名与指定直连服务（`DIRECT`）；
12. 国内 ASN 和 GeoIP 只匹配已有 IP。未知域名由 `FINAL` 交给 `兜底`，默认走代理。

公共规则快照保存在 `rules/source/`。Stash 直接读取其中含 `URL-REGEX` 或 `USER-AGENT` 的 8 个规则集，其余与 Mihomo 共用 `rules/mihomo/` 下的 classical 文本规则集。Egern 使用原生 YAML 规则集。Quantumult X 使用带策略名称的 `routing.list`。规则来源记录在 [rules/sources.json](rules/sources.json)。

### 秋风广告规则

七端使用 [AWAvenue 官方 Surge 规则集](https://github.com/TG-Twilight/AWAvenue-Ads-Rule/blob/main/Filters/AWAvenue-Ads-Rule-Surge-RULE-SET.list) 及其转换结果。原始 Adblock 文本不能直接作为 Surge 的 `RULE-SET` 使用。精确域名和后缀分别保留，例如 `statsigapi.net` 被拦截，子域 `events.statsigapi.net` 仍按 AI 规则处理。IP 条目不主动触发 DNS 查询。

更新时请同时刷新主配置和规则资源。若应用登录或内容加载异常，先在请求记录中确认拒绝请求命中的规则集，再在该规则集之前给必要的精确域名指定策略。避免放行整个父域。Quantumult X 用户应重新加载 `Surge规则`，单独更新主配置不会替换已缓存的展开列表。

## 维护

公共分流源为 [surge/Surge.conf](surge/Surge.conf)。修改它后，在仓库根目录运行：

```sh
python3 scripts/generate.py
```

需要 Python 3.9+ 和 Ruby；脚本仅使用标准库。此命令会同步更新全部 7 个客户端配置、Mihomo 覆写和原生规则文件。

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

- **订阅容器与代理集差异**：Surge 需要通过 `[Proxy Group]` 中的 `机场合集`/`账号合集` 挂载 `policy-path`；Mihomo、Stash、Shadowrocket、Quantumult X 和 Loon 均在顶层原生管理订阅/代理集，因此**不生成多余的 `机场合集` 与 `账号合集` 策略组**，改由各客户端原生过滤机制直接从订阅池筛选节点。Egern 因通过策略组 `urls` 挂载订阅，仅保留 1 个隐藏的 `机场合集` 挂载点（移除 `账号合集`），且仅在叶子组启用 `flatten`。
- **自动选点**。Stash 使用 [Smart 策略组](https://stash.wiki/proxy-protocols/smart-group) 处理日常地区、`Auto` 和 `Emby自动`，后两组沿用 Surge 权重。手选组关闭递归测速。Mihomo 使用 `url-test`，保留 TUN、GeoData 下载地址和 DNS 规则模式。Stash 单独配置节点域名解析、局域网系统 DNS 和 Fake IP 例外。
- **六端账号筛选**要求至少一个 AI 标签，排除香港、澳门、回国、俄罗斯、`ikuuu` 和套餐信息行。`广港IEPL 日本 [GPT]` 等中转名称可保留。Surge 单独沿用原有节点池。
- **AI 选点**。Mihomo 的 `AI候选` 只看地区和连通性。Surge 在三个账号地区中匹配完整标签并使用 Smart。Stash 在 `AI` 手选组中直接列出完整标签节点。Shadowrocket、Loon、Egern 和 Quantumult X 保留 `AI全解锁`，前三者使用 `fallback`，Quantumult X 使用 `available`。
- **Quantumult X** 按源顺序展开订阅。同类型、同匹配值只保留首条，跳过已被前面后缀完整覆盖的域名规则。较早的精确域名例外仍优先于后面的后缀。按[官方示例](https://github.com/crossutility/Quantumult-X/blob/master/sample.conf)在域名规则后放置 `host-keyword, ., 兜底`，之后才匹配 IP、ASN 和 GeoIP。该规则随 `routing.list` 更新，勿将它单独提到订阅前。
- **IP 规则集**。Stash 和 Loon 读取的 IP 子规则各自携带 `no-resolve`。Egern 规则文件使用 `no_resolve: true`。Mihomo 完整配置与覆写都单独指定节点域名的加密 DNS。更新主配置后也需刷新相应的规则订阅。
- **QUIC 拦截规则**：Surge 和 Stash 使用 `PROTOCOL,UDP/QUIC` + `REJECT-NO-DROP`，Mihomo 自动转换为 `NETWORK,UDP` + `REJECT`，Egern 使用原生 `protocol: udp/quic` + `REJECT`，Shadowrocket/Loon 转换为 `PROTOCOL,UDP` + `REJECT`。
- **Stash 规则**保留 `pre-matching` 和含 URL、User-Agent 的规则集。[HTTP 规则](https://stash.wiki/rules/rule-types)与重写分开管理，HTTPS 内容匹配还需对应主机的 MITM。
- **规则差异**见 [rules/unsupported.json](rules/unsupported.json)。Mihomo 省略 41 条 URL 和 15 条 User-Agent 规则。Quantumult X 省略逻辑、进程和 URL 规则。Egern 省略 114 条进程规则，逻辑规则以原生 `and`/`or` 表达。

## 参考与许可

参考的规则组织、客户端格式与订阅模板来源：

- [QuixoticHeart/rule-set](https://github.com/QuixoticHeart/rule-set)
- [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script)
- [dler-io/Rules](https://github.com/dler-io/Rules)
- [TG-Twilight/AWAvenue-Ads-Rule](https://github.com/TG-Twilight/AWAvenue-Ads-Rule)（[上游许可](https://github.com/TG-Twilight/AWAvenue-Ads-Rule/blob/main/LICENSE)）
- [Loyalsoldier/surge-rules](https://github.com/Loyalsoldier/surge-rules)
- [fmz200/wool_scripts](https://github.com/fmz200/wool_scripts)

客户端格式说明：[Surge](https://manual.nssurge.com/)、[Mihomo](https://wiki.metacubex.one/)、[Stash](https://stash.wiki/proxy-protocols/proxy-groups)、[Loon](https://nsloon.app/docs/)、[Quantumult X 官方示例](https://github.com/crossutility/Quantumult-X/blob/master/sample.conf)、[Egern](https://egernapp.com/docs/configuration/example/)。

原创配置与脚本采用 [MIT](LICENSE)。上游规则和资源保留各自许可。QuixoticHeart 和 AWAvenue 规则及对应转换内容适用 [GPL-3.0](rules/LICENSE.GPL-3.0)。2026 年 12 月 27 日引入秋风 Surge 快照，整理注释并转换为 Mihomo、Egern 和 Quantumult X 格式，转换代码见 [生成器](scripts/generate.py)。Loon 基础配置保留 iKeLee / luestr/ProxyResource 的署名与 CC BY-NC-SA 4.0 许可。
