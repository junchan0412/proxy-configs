# 七端代理配置现状与优化清单

2026 年 12 月 27 日，按北京时间记录。Surge 数据来自 Mac 上的活动配置，其余六端按仓库生成结果核对。下文只列策略组和汇总数字，省略私有订阅、节点名称、证书及控制接口。

**切换客户端前，先检查 `账号-日本` 有没有可用节点。** 六端的 `国际基础服务` 默认经 `账号出口` 走这个组。普通日本节点能访问网页，并不代表登录、开发工具和 API 也能连通。无 AI 标签的订阅尤其需要检查这一点。

## Surge 实机快照

Surge 6.13.1 使用 `Surge` 配置，运行在规则模式。增强模式、MITM、重写和脚本已开启，系统代理、HTTP 抓取和数据包抓取关闭。活动配置通过原生校验，52 项外部资源均有可用内容。复查时有两个节点订阅上次刷新超时，仍可使用缓存。共有 26 个策略组，`AI全解锁` 本次读取到 10 个选项。候选数来自节点名称，未对服务逐一登录验证。

### Cloudflare 服务状态

[IPCheck 服务状态](https://ipcheck.ing/tools/servicestatus)通过[服务商状态接口](https://github.com/jason5ng32/MyIP/blob/main/server/service-status-providers.js)汇总信息。12 月 27 日复核时，[Cloudflare 官方状态](https://www.cloudflarestatus.com/api/v2/summary.json)同样显示 WARP、Workers、Queues 性能下降。官方分别记录了[部分 WARP 出口定位错误](https://www.cloudflarestatus.com/incidents/qknwl1v68721)和 [Workers 变更未产生事件订阅通知](https://www.cloudflarestatus.com/incidents/0ocqieaifg7h)。CDN、网络和 DNS 当时正常。

Surge 中状态站、控制台和验证组件均命中 `国际基础服务`。连通性探针返回 204，状态接口与 Turnstile 脚本返回 200。控制台曾出现验证挑战，复测 HEAD 返回 200，未验证登录。保留现有 Cloudflare 分流，测速站仍走 `SpeedTest`。

### 秋风广告规则与例外

新增 [AWAvenue](https://github.com/TG-Twilight/AWAvenue-Ads-Rule) 1.8.0-release 快照，共 1,013 条，含 982 条精确域名、14 条后缀、4 条关键词和 13 条 IPv4 规则。Surge 实机验证 `statsigapi.net` 和 `111.20.26.186` 命中秋风并被拒绝。`api.statsig.com` 同时出现在 AI 和秋风表，七端保留此精确域名的 AI 策略。实机直接订阅上游，公开模板随仓库快照更新。

Quantumult X 展开后有 147,835 条可转换规则。按匹配类型和值去掉 2,648 条重复项，其中 1,272 组匹配条件曾指向多个策略。再去掉 518 条已被前序后缀覆盖的规则，补入 1 条域名兜底规则，最终共 144,670 条，无重复项。微软下载域名沿用较早的代理策略，`edgedl.me.gvt1.com` 仍优先于 `gvt1.com` 媒体规则。

### DNS 泄漏复测

原配置的中国 ASN 和 GeoIP 规则会为未知域名主动查 IP。Surge 的规则解释在 ASN 处记录了本地查询，即使请求最后走代理，解析也已经发生。两条规则现在都带 `no-resolve`。另有一项独立问题，ChinaMax 把 `browserleaks.com` 列为直连，现已在它之前指定代理。随机探针所在的 .org、.net 和 IPLeak 域名没有加专用规则。

| 检查 | 改动前 | 改动后 |
|---|---|---|
| [BrowserLeaks DNS](https://browserleaks.com/dns) | 108 个解析器中 21 个位于中国大陆，网页出口也在大陆 | 两轮分别识别到 77、92 个解析器，大陆均为 0 |
| [IPLeak](https://ipleak.net/) | 网页走境外出口，31 次探测识别到 15 个大陆解析器 | 首轮未识别出解析器。延长观察后，63 次探测识别到 2 个境外解析器 |
| [IPCheck](https://ipcheck.ing/) | 自动化浏览器停在真人验证页 | 内置浏览器 4 个 DNS 和 4 个 WebRTC 探针均显示境外出口，WebRTC 与网页地区不同 |
| 独立域名检查 | 一个未匹配域名在 ASN 规则处等待 DNS 约 83 毫秒 | 20 个新域名均由兜底代理接管，规则解释未出现 DNS 查询，匹配时间中位数约 3.4 毫秒 |

前两项使用同一台 Mac 的独立 Chrome 会话。IPCheck 使用内置浏览器，Surge 的 Applications 模块把该进程送到 AI 组，不能据此判断普通 Chrome 的出口。独立 Chrome 的 [WebRTC 检查](https://browserleaks.com/webrtc)未显示公网候选地址。这些结果不能推断所有应用、节点或双栈网络的表现。直连域名仍使用国内加密 DNS，路由器和内网仍有系统解析例外。

### 当前路由

下表记录活动配置的规则模拟结果。除最后一行外，测试均使用 TCP 443。表中的最后一列表示当时选中的策略组，自动组仍可能切换实际节点。

| 请求场景 | 样例 | 命中策略 | 当前去向 |
|---|---|---|---|
| 国内站点 | `www.taobao.com`、`www.bilibili.com` | DIRECT | 直连 |
| 系统联网与授时 | `www.msftconnecttest.com`、`time.windows.com` | DIRECT | 直连 |
| 字体和 Steam 内容 | `fonts.gstatic.com`、`*.steamcontent.com` | DIRECT | 直连 |
| iCloud 网关 | `gateway.icloud.com` | DIRECT | 直连 |
| AI 和编程助手 | `chatgpt.com`、`claude.ai`、`gemini.google`、`githubcopilot.com` | AI | AI全解锁 |
| 网页、登录和 API | `github.com`、`api.github.com`、`login.microsoftonline.com`、`www.google.com` | 国际基础服务 | 账号出口 → 账号-日本 |
| 软件包下载 | `release-assets.githubusercontent.com`、`edgedl.me.gvt1.com` | PROXY | Auto |
| 视频 | `www.youtube.com` | 国际媒体 | PROXY → Auto |
| Gemini 的 QUIC 443 | `gemini.google` | REJECT-NO-DROP | 拦截该协议 |

`国际社媒`、`Game` 和 `兜底` 当前选中 `PROXY`，`Emby` 选中 `Emby自动`。局域网名称 `*.lan`、`home.arpa`、`*.home.arpa`、`*.localdomain` 使用系统 DNS，并列入真实 IP 例外。

### 模块与配置边界

实机启用 11 个模块。Sub-Store 和 Script Hub 负责订阅与转换，Self-Use Rules、Applications 和 Emby 分流处理自用规则，另外六项涉及 HTTP 下载优化、HTTPDNS 拦截、DNS 缓存清理、HomeKit、游戏主机 STUN 和 Windows 网络状态提示。本次更新了主配置的 6 个章节，未切换策略或修改模块。Surge 仍使用原有账号节点池，不套用其他六端的单项标签门槛。

旧 Loon 根配置的自用规则留给单独的 Loon 插件。生成器从公共源重新构建 [Loon 模板](loon/loon.lcf) 的 107 条本地规则和 41 项远程引用。为保留订阅优先级，`beacons.gvt2.com` 在本地先于 `gvt2.com` 后缀拦截。旧根配置作为导入原件保留，请使用生成后的文件。

## 其他六端怎么选

`账号出口` 接受 GPT、Claude、Gemini 任一独立标签，忽略大小写。五个账号地区组还要求日本、美国、新加坡、欧洲或台湾的对应标识。港澳、回国、俄罗斯、ikuuu 和套餐信息等继续排除。普通地区组不要求标签。

| 节点名示例 | 普通日本组 | 账号日本组 | 完整三项标签 |
|---|---|---|---|
| `日本 01` | 是 | 否 | 否 |
| `日本 02 [GPT]` | 是 | 是 | 否 |
| `[Claude] 日本 03` | 是 | 是 | 否 |
| `日本 04 [Gemini\|GPT]` | 是 | 是 | 否 |
| `日本 05 [GPT\|Gemini\|Claude]` | 是 | 是 | 是 |

单项标签只说明对应服务被标记为可用。比如仅带 GPT 的节点能进账号组，Claude 和 Gemini 仍需分别验证。带完整标签的节点须在同一对方括号内列出三项，顺序不限。

| 配置 | AI 与账号出口 | Sub-Store 和 Script-Hub |
|---|---|---|
| [Mihomo](mihomo/mihomo.yaml) | `AI候选` 从日、美、欧选首个健康节点，无需标签。账号地区组无匹配时回退 `REJECT` | 不依赖模块。主配置与两种覆写使用同一套策略组 |
| [Stash](stash/stash.yaml) | `AI` 默认 `REJECT`，直接列出完整标签节点，也可选择有节点的账号组 | 两个独立覆写地址见文件开头，需在覆写管理中导入 |
| [Shadowrocket](shadowrocket/shadowrocket.conf) | `AI全解锁` 和账号地区组用 fallback，账号出口可选单节点 | 文件开头提供两项模块地址，需单独导入 |
| [Quantumult X](quantumultx/quantumultx.conf) | 使用 available 选择可用节点。分流依赖独立的 `routing.list` | 预置两项远程重写，默认关闭 |
| [Egern](egern/egern.yaml) | `账号出口` 只列五个账号地区组和 `REJECT`，各地区组展开订阅池后筛选 | 预置两项原生模块，默认关闭 |
| [Loon](loon/loon.lcf) | 账号筛选器独立于普通地区组。完整解锁与账号地区使用 fallback | 仅保留并启用这两个插件 |

各端不再从 Surge 复制本地 URL 重写、请求头脚本和 MITM 主机。原来依赖 Google 中国域名跳转、Abema 重写或 GitHub 英文请求头的用户，更新后应按需另配。客户端独立安装的扩展不会随模板更新自动移除。[工具导入地址](README.md#非-surge-客户端的账号筛选与工具)和[规则兼容性清单](rules/unsupported.json)可供核对。

## 中国大陆网络下的优化清单

### 首次导入或订阅更新后

- [ ] **先确认账号地区。** 刷新订阅和规则资源，打开 `账号出口`，检查当前所选地区的成员。日本组为空时换到有节点的账号地区。如可接受普通代理出口，可把 `国际基础服务` 切到 `PROXY`。不希望更换出口时先选 `REJECT`，再修复订阅标签。
- [ ] **分开验证三项 AI 服务。** 在相同出口分别打开服务并完成一次实际请求。把不可用的标记从订阅端去掉。Stash 首次需手选，避免选中空组。Mihomo 用户应同时检查 `AI候选` 与账号组，前者测速通过不代表后者有节点。
- [ ] **检查国内访问和局域网。** 用常用购物、视频站点和家里的 NAS 做一次对照。国内站点看是否直连，NAS 看系统 DNS 是否返回正确的内网地址。若仅公司或家中网络异常，先查该网络的 DNS 和局域网名称例外。

### 日常使用中遇到问题时

- [ ] **网页登录失败但下载正常。** 先看 GitHub API 和 Microsoft 登录是否走预期账号地区。需要稳定地区时优先选择已验证的同一节点。Smart 和 fallback 都可能切换出口。
- [ ] **登录正常但下载慢。** 在请求记录中检查 Release、软件包和下载 CDN 是否命中 `PROXY`，再切换普通地区。保持账号出口不变，避免排查下载时连带切换登录地区。
- [ ] **视频能打开但播放受限。** 只调整 `国际媒体`，先验证地区和播放权限。Wi-Fi 与移动网络分别测试，记录出现问题的时间、域名和所选策略。
- [ ] **启用插件后异常。** 检查该客户端是否同时保留旧重写、模块和自用插件。逐项停用新加的扩展并复测。Loon 本地规则优先级高，若自用插件没有生效，先排查同域名本地规则。

## 验证范围

27 项回归测试与 45 份 YAML 解析通过。Mihomo 1.19.33 原生加载 41 个规则集，10 个模拟节点覆盖 5 组筛选。JS 与 YAML 覆写一致。两种生成入口重复生成的 136 个文件均一致，公开配置凭据扫描通过。活动配置、拆分导入副本和 Surge 公开模板均通过原生校验。

浏览器实测 Google 搜索和地图的三条 HTTP/HTTPS 请求，首次跳转均为 302，保留原路径和查询参数。直连和代理连通性探针均返回 204。GitHub 主页返回 200，匿名 API 测试返回 403，响应头显示匿名额度已耗尽。联网检测按 Windows 使用的 HTTP 地址返回 200，同路径的 HTTPS 证书名称不匹配，仍保留证书验证。

未实机导入其余五款客户端，未逐节点验证 AI 解锁、实际带宽或视频通话。部分 HTTP 请求耗时增加，现有样本无法证明整体网速翻倍。
