#!/usr/bin/env python3
import argparse
import json
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
BASE = 'https://raw.githubusercontent.com/junchan0412/proxy-configs/main/'
CDN = 'https://fastly.jsdelivr.net/gh/junchan0412/proxy-configs@main/'

PUBLIC_AI_REGIONS = '账号-日本, 账号-美国, 账号-欧洲'

SUB_STORE = 'https://raw.githubusercontent.com/sub-store-org/Sub-Store/master/config/'
SCRIPT_HUB = 'https://raw.githubusercontent.com/Script-Hub-Org/Script-Hub/main/modules/script-hub.'


def module_instructions(sub_store_file, script_hub_file):
    # These clients install extensions separately from the base profile.
    return ('# 按需单独导入以下两项，主配置不会自动安装。\n'
            f'# Sub-Store: {SUB_STORE}{sub_store_file}\n'
            f'# Script-Hub: {SCRIPT_HUB}{script_hub_file}\n')


# Semantic node-matching primitives for non-Surge clients (no Surge pool wrapper groups).
JUNK_EXCLUDE = (
    r'官网|套餐|重置|剩余|过期|到期|流量|导航|通知|更新|刷新|付费解锁|免费用户|'
    r'防失联|电报|文档|签到|白嫖网|维护|用户|https?://|'
    r'\.(?:com|org|net|top|co|cn|xyz|cc|io|me)\b'
)
CLEAN_EXCLUDE = r'ikuuu|' + JUNK_EXCLUDE
NON_HK_EXCLUDE = (
    r'🇭🇰|香港|虚通|HKG|\bHK\b|Hong\s?Kong|(?:^|[\s\-_|])港|'
    r'🇲🇴|澳门|澳門|\bMO\b|Macau|'
    r'🇨🇳|中国|中國|回国|'
    r'🇷🇺|俄罗斯|俄羅斯|\bRU\b|Russia|'
    + CLEAN_EXCLUDE
)

REGION_PATTERNS = {
    '香港': r'🇭🇰|香港|虚通|HKG|\bHK\b|Hong\s?Kong|(?:^|[\s\-_|])港',
    '台湾': r'🇹🇼|台湾|臺灣|台北|台中|高雄|\bTW\b|Taipei|Taiwan',
    '新加坡': r'🇸🇬|新加坡|Singapore|\bSG\b|SGP',
    '日本': r'🇯🇵|日本|东京|大阪|埼玉|\bJP\b|Japan',
    '美国': (
        r'🇺🇸|美国|美國|美西|美东|美南|美北|洛杉矶|旧金山|圣何塞|西雅图|'
        r'芝加哥|达拉斯|亚特兰大|硅谷|拉斯维加斯|波特兰|俄勒冈|凤凰城|'
        r'费利蒙|圣克拉拉|United States|\bUSA\b|\bUS\b'
    ),
    '欧洲': (
        r'🇪🇺|🇬🇧|🇩🇪|🇳🇱|🇫🇷|🇨🇭|🇮🇪|🇸🇪|🇫🇮|🇮🇹|🇪🇸|🇵🇱|'
        r'欧洲|歐洲|英国|英國|英格兰|英格蘭|德国|德國|荷兰|荷蘭|法国|法國|瑞士|'
        r'伦敦|法兰克福|阿姆斯特丹|巴黎|Europe|London|United Kingdom|Britain|British|'
        r'Germany|Frankfurt|Netherlands|Amsterdam|France|Paris|'
        r'\bEU\b|\bUK\b|\bGB\b|\bDE\b|\bNL\b|\bFR\b'
    ),
}

# Match one complete Sub-Store result without relying on regex lookaheads.
AI_TAG_PATTERN = r'\[\s*(?:' + '|'.join(
    r'\s*\|\s*'.join(tags)
    for tags in permutations(('GPT', 'Gemini', 'Claude'))
) + r')\s*\]'

SURGE_POOL_GROUPS = {'机场合集', '账号合集'}
ACCOUNT_REGION_GROUPS = {'账号-日本', '账号-美国', '账号-新加坡', '账号-欧洲', '账号-台湾'}


def union_patterns(*patterns):
    return '|'.join(patterns)


AUTO_INCLUDE = union_patterns(*(REGION_PATTERNS[r] for r in ('香港', '台湾', '新加坡', '日本', '美国')))
EMBY_INCLUDE = union_patterns(*(REGION_PATTERNS[r] for r in ('香港', '新加坡', '台湾', '日本')))
AI_MANUAL_REGIONS = union_patterns(*(REGION_PATTERNS[r] for r in ('日本', '美国', '新加坡', '欧洲', '台湾')))
AI_CANDIDATE_INCLUDE = union_patterns(*(REGION_PATTERNS[r] for r in ('日本', '美国', '欧洲')))
AI_UNLOCK_INCLUDE = AI_TAG_PATTERN
AI_ACCOUNT_INCLUDE = r'\b(?:GPT|Claude|Gemini)\b'
AI_SELECT_INCLUDE = union_patterns(AI_MANUAL_REGIONS, AI_TAG_PATTERN)


def combine_regex(include_pat, exclude_pat):
    """Build a single-layer case-insensitive PCRE/ICU regex for clients without separate exclude-filter."""
    if include_pat and exclude_pat:
        return '(?i)^(?!.*(?:' + exclude_pat + ')).*(?:' + include_pat + ')'
    if exclude_pat:
        return '(?i)^(?!.*(?:' + exclude_pat + ')).*'
    return '(?i)(?:' + include_pat + ')'


def both_patterns(first, second):
    """Require both tokens in either order without lookahead (Mihomo/RE2)."""
    return '(?:' + first + ').*(?:' + second + ')|(?:' + second + ').*(?:' + first + ')'


def group_filter_spec(name):
    """Return (include_pat, exclude_pat) for a non-Surge dynamic group, or (None, None) if static."""
    if name in REGION_PATTERNS:
        return REGION_PATTERNS[name], CLEAN_EXCLUDE
    if name in ACCOUNT_REGION_GROUPS:
        region = name.removeprefix('账号-')
        return both_patterns(AI_ACCOUNT_INCLUDE, REGION_PATTERNS[region]), NON_HK_EXCLUDE
    if name == 'Auto':
        return AUTO_INCLUDE, CLEAN_EXCLUDE
    if name == 'Emby自动':
        return EMBY_INCLUDE, CLEAN_EXCLUDE
    if name == 'AI全解锁':
        return AI_UNLOCK_INCLUDE, NON_HK_EXCLUDE
    if name == '账号出口':
        return AI_ACCOUNT_INCLUDE, NON_HK_EXCLUDE
    if name == 'AI':
        return AI_SELECT_INCLUDE, NON_HK_EXCLUDE
    if name == 'SpeedTest':
        return None, JUNK_EXCLUDE
    return None, None


def is_sticky_failover_group(name):
    """Account regions and AI全解锁 use failover (fallback/available) on non-Surge clients to keep egress IP sticky."""
    return name in ACCOUNT_REGION_GROUPS or name == 'AI全解锁'


def sections(path):
    result = {}
    current = None
    for raw in path.read_text().splitlines():
        line = re.split(r'\s+//', raw.strip(), maxsplit=1)[0]
        if line.startswith('#!include '):
            included = sections(path.parent / line.removeprefix('#!include '))
            for name, values in included.items():
                result.setdefault(name, []).extend(values)
        elif line.startswith('[') and line.endswith(']'):
            current = line[1:-1]
            result.setdefault(current, [])
        elif current and line and not line.startswith(('#', ';')):
            result[current].append(line)
    return result


def fields(line):
    return [part.strip().strip('"') for part in re.split(r',(?=(?:[^"]*"[^"]*")*[^"]*$)', line)]


def mapping(lines):
    return dict(tuple(part.strip() for part in line.split('=', 1)) for line in lines)


def groups(lines):
    result = {}
    for line in lines:
        name, value = line.split('=', 1)
        parts = fields(value)
        members, attrs = [], {}
        for part in parts[1:]:
            if '=' in part:
                key, value = part.split('=', 1)
                attrs[key.strip()] = value.strip().strip('"')
            else:
                members.append(part)
        result[name.strip()] = (parts[0], members, attrs)
    return result


def profile(data, order):
    return '\n\n'.join('[' + name + ']\n' + '\n'.join(data.get(name, [])) for name in order) + '\n'


def write(path, text):
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def yaml_text(data):
    return subprocess.run(
        ['ruby', '-rjson', '-ryaml', '-e', 'puts JSON.parse(STDIN.read).to_yaml'],
        input=json.dumps(data, ensure_ascii=False), text=True,
        capture_output=True, check=True).stdout.removeprefix('---\n')


def format_attr(key, value):
    if ',' in value or ';' in value:
        return key + '="' + value + '"'
    return key + '=' + value


def import_surge(path):
    data = sections(path)
    data['General'] = [
        line for line in data['General']
        if line.split('=', 1)[0].strip().lower() not in {
            'http-api', 'http-api-mcp', 'http-api-web-dashboard', 'http-api-tls',
            'external-controller-access',
        }
    ]
    data['Proxy'] = []
    source_groups = groups(data['Proxy Group'])
    names = set(source_groups) | {'DIRECT', 'REJECT'}
    public_groups = []
    for name, (kind, members, attrs) in source_groups.items():
        members = [member for member in members if member in names]
        attrs = {k: v for k, v in attrs.items() if k.lower() != 'policy-path'}
        if name == '机场合集':
            attrs['include-all-proxies'] = '1'
            attrs.pop('update-interval', None)
        elif name == '账号合集':
            attrs['include-other-group'] = '机场合集'
            attrs.pop('update-interval', None)
        elif name == 'AI全解锁':
            attrs['policy-regex-filter'] = '(?i).*' + AI_TAG_PATTERN + '.*'
            attrs['include-other-group'] = PUBLIC_AI_REGIONS
        parts = [kind] + members + [format_attr(key, value) for key, value in attrs.items()]
        public_groups.append(name + ' = ' + ', '.join(parts))
    data['Proxy Group'] = public_groups
    # Export behaviour only, never inline keys or keystore references.
    public_mitm = {'hostname', 'hostname-disabled', 'tcp-connection', 'h2', 'skip-server-cert-verify'}
    data['MITM'] = [line for line in data['MITM']
                    if line.split('=', 1)[0].strip().lower() in public_mitm]
    data['Script'] = []
    order = ['General', 'Proxy', 'Proxy Group', 'Rule', 'Host', 'URL Rewrite', 'Header Rewrite', 'MITM', 'Script']
    write('surge/Surge.conf', profile(data, order))


def download(url):
    with urlopen(Request(url, headers={'User-Agent': 'proxy-configs'}), timeout=45) as response:
        return response.read().decode('utf-8-sig')


def active(text):
    return [re.split(r'\s+//', line.strip(), maxsplit=1)[0] for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith(('#', ';', '//'))]


def source_sets(source, refresh):
    manifest_path = ROOT / 'rules/sources.json'
    previous = {entry['name']: entry for entry in json.loads(manifest_path.read_text())} if manifest_path.exists() else {}
    entries = []
    no_resolve = set()
    for line in source['Rule']:
        if line.startswith(('RULE-SET,', 'DOMAIN-SET,')):
            kind, url = fields(line)[:2]
            slug = unquote(urlsplit(url).path.rsplit('/', 1)[-1]).rsplit('.', 1)[0].lower().replace(' ', '-')
            upstream = previous[slug]['url'] if url.startswith(BASE) else url
            kind = previous[slug]['type'] if url.startswith(BASE) else kind
            entries.append((url, upstream, kind, slug))
            if 'no-resolve' in fields(line):
                no_resolve.add(slug)
    entries = list(dict.fromkeys(entries))
    urls = [upstream for _, upstream, kind, slug in entries
            if refresh or not (ROOT / 'rules' / 'source' / (slug + '.list')).exists()
            or previous.get(slug) != {'name': slug, 'url': upstream, 'type': kind}]
    with ThreadPoolExecutor(max_workers=8) as pool:
        payloads = dict(zip(urls, pool.map(download, urls)))
    result = {}
    manifest = []
    for url, upstream, kind, slug in entries:
        path = 'rules/source/' + slug + '.list'
        if upstream in payloads:
            text = payloads[upstream]
            if kind == 'DOMAIN-SET':
                text = '\n'.join(('DOMAIN-SUFFIX,' + line[1:] if line.startswith('.') else 'DOMAIN,' + line)
                                 for line in active(text)) + '\n'
            write(path, '# Source: ' + upstream + '\n' + '\n'.join(active(text)) + '\n')
        snapshot = (ROOT / path).read_text()
        if slug in no_resolve:
            # Loon subscriptions and Stash classical providers need the flag
            # on each IP entry. Preserve upstream comments in cached snapshots.
            normalized = re.sub(
                r'^(IP-(?:CIDR6?|ASN),[^,\s]+)(?=[ \t]*(?://|$))',
                r'\1,no-resolve', snapshot, flags=re.MULTILINE)
            if normalized != snapshot:
                write(path, normalized)
                snapshot = normalized
        result[url] = (slug, active(snapshot))
        manifest.append({'name': slug, 'url': upstream, 'type': kind})
    write('rules/sources.json', json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    for slug in previous.keys() - {entry['name'] for entry in manifest}:
        for folder, suffix in [('source', '.list'), ('mihomo', '.list'), ('egern', '.yaml')]:
            (ROOT / 'rules' / folder / (slug + suffix)).unlink(missing_ok=True)
    return result


def ordered_rules(source, sets, *, keep_pre_matching=False):
    pre, regular = [], []
    ignored = {'extended-matching', 'dns-failed'}
    if not keep_pre_matching:
        ignored.add('pre-matching')
    for line in source['Rule']:
        parts = fields(line)
        target = pre if 'pre-matching' in parts else regular
        parts = [part for part in parts if part not in ignored and not part.startswith('update-interval=')]
        if parts[0] in {'RULE-SET', 'DOMAIN-SET'}:
            parts[0] = 'RULE-SET'
            parts[1] = BASE + 'rules/source/' + sets[parts[1]][0] + '.list'
        target.append(','.join(parts))
    return pre + regular


def expanded_rules(rules, sets):
    by_slug = {slug: lines for slug, lines in sets.values()}
    for line in rules:
        parts = fields(line)
        if parts[0] == 'RULE-SET':
            slug = parts[1].rsplit('/', 1)[1].removesuffix('.list')
            for entry in by_slug[slug]:
                fields_ = fields(entry)
                yield fields_[0], fields_[1], parts[2], 'no-resolve' in parts or 'no-resolve' in fields_
        elif parts[0] in {'OR', 'AND'}:
            yield parts[0], line, None, False
        elif parts[0] == 'FINAL':
            yield 'FINAL', None, parts[1], False
        else:
            yield parts[0], parts[1], parts[2], 'no-resolve' in parts


def translate_udp_rule(line, network_token, reject_policy):
    updated = re.sub(
        r'\(OR,\(\(PROTOCOL,UDP\),\s*\(PROTOCOL,QUIC\)\)\)',
        '(' + network_token + ')',
        line,
    )
    updated = updated.replace('(PROTOCOL,QUIC)', '(' + network_token + ')')
    if network_token != 'PROTOCOL,UDP':
        updated = updated.replace('(PROTOCOL,UDP)', '(' + network_token + ')')
    if updated.endswith(',REJECT-NO-DROP'):
        updated = updated.removesuffix(',REJECT-NO-DROP') + ',' + reject_policy
    return updated


def clash_groups(source, *, stash):
    """Keep explicit choices ahead of filtered nodes in both YAML clients."""
    general = mapping(source['General'])
    spec = groups(source['Proxy Group'])
    node_groups = []
    for name, (kind, members, attrs) in spec.items():
        if name in SURGE_POOL_GROUPS or (stash and name == 'AI全解锁'):
            continue
        members = [m for m in members if m not in SURGE_POOL_GROUPS]
        if is_sticky_failover_group(name):
            kind = 'fallback'
        elif kind == 'smart' and not stash:
            kind = 'url-test'
        if name == 'AI':
            if stash:
                # An empty Stash group becomes DIRECT. Keep a safe first choice even without tags.
                members = ['REJECT'] + [m for m in members if m not in {'AI全解锁', 'REJECT'}]
                inc_pat, exc_pat = AI_UNLOCK_INCLUDE, NON_HK_EXCLUDE
            else:
                members = ['AI候选' if m == 'AI全解锁' else m for m in members]
                inc_pat, exc_pat = AI_MANUAL_REGIONS, NON_HK_EXCLUDE
        elif name == 'AI全解锁':
            name = 'AI候选'
            inc_pat, exc_pat = AI_CANDIDATE_INCLUDE, NON_HK_EXCLUDE
        else:
            inc_pat, exc_pat = group_filter_spec(name)
        group = {'name': name, 'type': kind}
        if members:
            group['proxies'] = members
        if inc_pat is not None or exc_pat is not None:
            group['include-all'] = True
            if inc_pat:
                group['filter'] = '(?i)(' + inc_pat + ')'
            if exc_pat:
                group['exclude-filter'] = '(?i)(' + exc_pat + ')'
        if stash:
            if kind == 'select':
                group['interval'] = -1  # Avoid recursively probing every child on mobile.
            elif kind == 'fallback':
                group.update(interval=600, lazy=True)
            elif kind == 'smart' and 'policy-priority' in attrs:
                group['policy-priority'] = attrs['policy-priority']
        elif kind != 'select':
            group.update(
                url=general['proxy-test-url'],
                interval=int(attrs.get('interval', '300')),
                lazy=True,
            )
            if kind == 'fallback':
                group['empty-fallback'] = 'REJECT'
            if kind == 'url-test':
                group['tolerance'] = int(attrs.get('tolerance', '50'))
        icon = attrs.get('icon-url', '')
        if icon.startswith('https://'):
            group['icon'] = icon
        group['hidden'] = attrs.get('hidden') == '1'
        node_groups.append(group)
    return node_groups


def classical_providers(sets):
    """Write the shared text rules once. Each client adds its own provider options."""
    providers = {}
    supported = {'DOMAIN', 'DOMAIN-SUFFIX', 'DOMAIN-KEYWORD', 'DOMAIN-WILDCARD', 'IP-CIDR', 'IP-CIDR6', 'IP-ASN', 'PROCESS-NAME'}
    omitted = Counter()
    for slug, lines in sets.values():
        translated = []
        for line in lines:
            parts = fields(line)
            if parts[0] not in supported:
                omitted[parts[0]] += 1
                continue
            if parts[0] == 'DOMAIN-WILDCARD':
                parts[0] = 'DOMAIN-REGEX'
                parts[1] = '^' + re.escape(parts[1]).replace(r'\*', '.*').replace(r'\?', '.') + '$'
            translated.append(','.join(parts))
        write('rules/mihomo/' + slug + '.list', '\n'.join(translated) + '\n')
        providers[slug] = {
            'behavior': 'classical', 'format': 'text', 'interval': 43200,
            'url': CDN + 'rules/mihomo/' + slug + '.list',
        }
    return providers, dict(omitted)


def clash_rules(rules, *, stash):
    translated = []
    for line in rules:
        parts = fields(line)
        if parts[0] == 'RULE-SET':
            parts[1] = parts[1].rsplit('/', 1)[1].removesuffix('.list')
            if stash:
                # Stash classical providers carry no-resolve on the individual IP rules.
                parts = [part for part in parts if part != 'no-resolve']
            line = ','.join(parts)
        elif parts[0] == 'FINAL':
            parts[0] = 'MATCH'
            line = ','.join(parts)
        if not stash:
            line = translate_udp_rule(line, 'NETWORK,UDP', 'REJECT')
        translated.append(line.replace('DEST-PORT,', 'DST-PORT,'))
    return translated


def clash_real_ip_domains(general):
    return list(dict.fromkeys(fields(general['always-real-ip']) + ['*.local', '*.lan', 'localhost']))


def mihomo_ip_filter(general):
    domains = clash_real_ip_domains(general)
    suffixes = {key for key in ('local', 'lan', 'localdomain', 'home.arpa') if '*.' + key in domains}
    rules = []
    for item in domains:
        if item in suffixes:
            continue  # DOMAIN-SUFFIX also covers the apex.
        if item.startswith('*.') and item[2:] in suffixes:
            rules.append('DOMAIN-SUFFIX,' + item[2:] + ',real-ip')
        elif '*' not in item and '?' not in item:
            rules.append('DOMAIN,' + item + ',real-ip')
        else:
            pattern = re.escape(item).replace(r'\*', '.*').replace(r'\?', '.')
            rules.append('DOMAIN-REGEX,^' + pattern + '$,real-ip')
    return rules + ['MATCH,fake-ip']


def mihomo(source, rules, classical):
    general = mapping(source['General'])
    providers = {slug: {'type': 'http', **provider, 'path': './rules/' + slug + '.list', 'proxy': 'DIRECT'}
                 for slug, provider in classical.items()}
    dns = {
        'enable': True, 'ipv6': False, 'enhanced-mode': 'fake-ip', 'fake-ip-range': '198.18.0.1/16',
        'default-nameserver': [item.strip() for item in general['dns-server'].split(',')],
        'nameserver': [item.strip() for item in general['encrypted-dns-server'].split(',')],
        'proxy-server-nameserver': fields(general['encrypted-dns-server']),
        'nameserver-policy': {
            host: 'system://' if value == 'server:system' else value.removeprefix('server:')
            for host, value in mapping(source['Host']).items()
        },
        'fake-ip-filter-mode': 'rule',
        'fake-ip-filter': mihomo_ip_filter(general),
    }
    override = {
        'dns': dns, 'proxy-groups': clash_groups(source, stash=False),
        'rule-providers': providers, 'rules': clash_rules(rules, stash=False),
        'geox-url': {
            'mmdb': 'https://fastly.jsdelivr.net/gh/Loyalsoldier/geoip@release/Country.mmdb',
            'asn': 'https://fastly.jsdelivr.net/gh/MetaCubeX/meta-rules-dat@release/GeoLite2-ASN.mmdb',
        },
    }
    full = {
        'mixed-port': 7890, 'allow-lan': False, 'mode': 'rule', 'log-level': 'warning', 'ipv6': False,
        'profile': {'store-selected': True, 'store-fake-ip': True},
        'tun': {
            'enable': True, 'stack': 'mixed', 'auto-route': True, 'auto-detect-interface': True,
            'dns-hijack': ['any:53', 'tcp://any:53'],
        },
    }
    full.update(override)
    write('mihomo/mihomo.yaml', yaml_text(full))
    write('mihomo/mihomo-override.yaml', yaml_text(override))
    write('mihomo/mihomo-override.js', 'function main(config) {\n  return Object.assign(config, ' +
          json.dumps(override, ensure_ascii=False, indent=2) + ');\n}\n')


def stash(source, sets, classical):
    general = mapping(source['General'])
    rules = ordered_rules(source, sets, keep_pre_matching=True)
    providers = classical.copy()
    for slug, entries in sets.values():
        # Stash can read HTTP rules in place, preserving their order in the original list.
        if any(entry.startswith(('URL-REGEX,', 'USER-AGENT,')) for entry in entries):
            providers[slug] = {**classical[slug], 'url': CDN + 'rules/source/' + slug + '.list'}
    doh = fields(general['encrypted-dns-server'])
    dns = {
        'ipv6': False, 'default-nameserver': fields(general['dns-server']),
        'nameserver': doh, 'proxy-server-nameserver': doh,
        'nameserver-policy': {host: value.removeprefix('server:')
                              for host, value in mapping(source['Host']).items()},
        'fake-ip-filter': clash_real_ip_domains(general),
    }
    http = {'mitm': [], 'url-rewrite': [], 'header-rewrite': []}
    config = {
        'mode': 'rule', 'log-level': 'warning', 'dns': dns, 'http': http,
        'proxy-groups': clash_groups(source, stash=True),
        'rule-providers': providers, 'rules': clash_rules(rules, stash=True),
    }
    write('stash/stash.yaml', '# Stash 5.1+，添加订阅后请在 AI 组手选带完整标签的节点，默认 REJECT。\n'
          + module_instructions('Stash.stoverride', 'stash.stoverride') + yaml_text(config))


def shadowrocket(source, rules):
    """Generate native Shadowrocket config: no Surge pool groups, fallback for sticky accounts, single-layer regexes."""
    general = mapping(source['General'])
    spec = groups(source['Proxy Group'])
    sr_rules = [translate_udp_rule(line, 'PROTOCOL,UDP', 'REJECT') for line in rules]
    data = {
        'General': [
            'ipv6 = false',
            'dns-server = ' + general['encrypted-dns-server'],
            'dns-fallback-system = false',
            'dns-direct-system = false',
            'skip-proxy = localhost, *.local',
            'hijack-dns = *:53',
            'udp-policy-not-supported-behaviour = REJECT',
        ],
        'Proxy': [],
        'Proxy Group': [],
        'Rule': sr_rules,
        'Host': source['Host'],
        'URL Rewrite': [],
        'Script': [],
        'MITM': [
            'enable = false',
            'skip-server-cert-verify = false',
        ],
    }
    for name, (kind, members, attrs) in spec.items():
        if name in SURGE_POOL_GROUPS:
            continue
        inc_pat, exc_pat = group_filter_spec(name)
        if kind == 'select':
            sr_kind = 'select'
        elif is_sticky_failover_group(name):
            sr_kind = 'fallback'
        else:
            sr_kind = {'smart': 'url-test'}.get(kind, kind)
        clean_members = [m for m in members if m not in SURGE_POOL_GROUPS]
        parts = [sr_kind] + clean_members
        if inc_pat is not None or exc_pat is not None:
            parts.append('policy-regex-filter=' + combine_regex(inc_pat, exc_pat))
        if sr_kind != 'select':
            parts += [
                'url=' + general['proxy-test-url'],
                'interval=' + attrs.get('interval', '300'),
                'timeout=' + general['test-timeout'],
            ]
            if sr_kind == 'url-test':
                parts.append('tolerance=' + attrs.get('tolerance', '50'))
        data['Proxy Group'].append(name + ' = ' + ', '.join(parts))
    write('shadowrocket/shadowrocket.conf',
          module_instructions('Surge-Noability.sgmodule', 'rocket.module') + profile(data, data))


def quantumultx(source, rules, sets):
    """Generate native Quantumult X config: no Surge pool groups, available for sticky accounts, direct server_remote filtering."""
    general = mapping(source['General'])
    spec = groups(source['Proxy Group'])
    builtin = lambda name: {'DIRECT': 'direct', 'REJECT': 'reject', 'REJECT-NO-DROP': 'reject'}.get(name, name)
    policies = []
    for name, (kind, members, attrs) in spec.items():
        if name in SURGE_POOL_GROUPS:
            continue
        inc_pat, exc_pat = group_filter_spec(name)
        if kind == 'select':
            policy_kind = 'static'
        elif is_sticky_failover_group(name) or kind == 'fallback':
            policy_kind = 'available'
        else:
            policy_kind = 'url-latency-benchmark'
        clean_members = [builtin(m) for m in members if m not in SURGE_POOL_GROUPS]
        parts = [name] + clean_members
        if inc_pat is not None or exc_pat is not None:
            parts += ['resource-tag-regex=.*', 'server-tag-regex=' + combine_regex(inc_pat, exc_pat)]
        if policy_kind == 'url-latency-benchmark':
            parts += ['check-interval=' + attrs.get('interval', '300'), 'tolerance=' + attrs.get('tolerance', '50')]
        icon = attrs.get('icon-url', '')
        if icon.startswith('https://'):
            parts.append('img-url=' + icon)
        policies.append(policy_kind + ' = ' + ', '.join(parts))

    types = {
        'DOMAIN': 'host', 'DOMAIN-SUFFIX': 'host-suffix', 'DOMAIN-KEYWORD': 'host-keyword',
        'DOMAIN-WILDCARD': 'host-wildcard', 'IP-CIDR': 'ip-cidr', 'IP-CIDR6': 'ip6-cidr',
        'IP-ASN': 'ip-asn', 'GEOIP': 'geoip', 'USER-AGENT': 'user-agent',
    }
    result, ip_rules, omitted, final = [], [], Counter(), None
    # A flattened subscription can repeat a key across multiple providers.
    # Preserve the first policy and keep exact names distinct from suffixes.
    seen = set()
    for kind, value, policy, _ in expanded_rules(rules, sets):
        if kind == 'FINAL':
            final = builtin(policy)
        elif kind in types:
            key = (kind, value if kind == 'USER-AGENT' else value.lower())
            if key in seen:
                continue
            if kind in {'DOMAIN', 'DOMAIN-SUFFIX'}:
                # A later, more specific rule must not undo an earlier suffix
                # (e.g. a DIRECT download host under a PROXY suffix).
                domain = key[1]
                while domain and ('DOMAIN-SUFFIX', domain) not in seen:
                    domain = domain.partition('.')[2]
                if domain:
                    continue
            seen.add(key)
            target = ip_rules if kind in {'IP-CIDR', 'IP-CIDR6', 'IP-ASN', 'GEOIP'} else result
            target.append(', '.join([types[kind], value, builtin(policy)]))
        else:
            omitted[kind] += 1
    # Quantumult X sample.conf uses a last host-keyword to avoid resolving
    # unmatched domains. Keep this inside the remote list, after domain rules.
    if ('DOMAIN-KEYWORD', '.') not in seen:
        result.append('host-keyword, ., ' + final)
    result.extend(ip_rules)
    write('quantumultx/routing.list', '\n'.join(result) + '\n')

    dns_servers = ['server = ' + item.strip() for item in general['dns-server'].split(',') if item.strip()]
    data = {
        'general': [
            'network_check_url = ' + general['internet-test-url'],
            'server_check_url = ' + general['proxy-test-url'],
            'server_check_timeout = ' + str(int(general['test-timeout']) * 1000),
            'dns_exclusion_list = ' + general['always-real-ip'],
        ],
        'dns': ['no-ipv6', 'no-system'] + dns_servers + [
            'doh-server = ' + general['encrypted-dns-server'],
        ] + [
            ('server = /' + host + '/system' if value == 'server:system' else
             'doh-server = /' + host + '/' + value.removeprefix('server:'))
            for host, value in mapping(source['Host']).items()
        ],
        'server_local': [],
        'server_remote': [],
        'policy': policies,
        'filter_remote': [BASE + 'quantumultx/routing.list, tag=Surge规则, enabled=true'],
        'filter_local': ['final, ' + final],
        'rewrite_remote': [
            SUB_STORE + 'QX.snippet, tag=Sub-Store, enabled=false',
            SCRIPT_HUB + 'qx.conf, tag=Script-Hub, enabled=false',
        ],
        'rewrite_local': [],
        'task_local': [],
        'mitm': [
            ';请在客户端内创建并信任自己的证书。',
        ],
    }
    write('quantumultx/quantumultx.conf', profile(data, data))
    return dict(omitted)


def split_top(text):
    parts, start, depth = [], 0, 0
    for index, char in enumerate(text):
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
        elif char == ',' and depth == 0:
            parts.append(text[start:index].strip())
            start = index + 1
    return parts + [text[start:].strip()]


EGERN_TYPES = {
    'DOMAIN': 'domain', 'DOMAIN-SUFFIX': 'domain_suffix', 'DOMAIN-KEYWORD': 'domain_keyword',
    'DOMAIN-WILDCARD': 'domain_wildcard', 'IP-CIDR': 'ip_cidr', 'IP-CIDR6': 'ip_cidr6',
    'IP-ASN': 'asn', 'GEOIP': 'geoip', 'URL-REGEX': 'url_regex', 'USER-AGENT': 'user_agent',
    'DEST-PORT': 'dest_port', 'PROTOCOL': 'protocol', 'RULE-SET': 'rule_set',
}


def egern_condition(text):
    if text.startswith('(') and text.endswith(')'):
        text = text[1:-1]
    kind, value = split_top(text)[:2]
    if kind in {'AND', 'OR'}:
        value = [egern_condition(part) for part in split_top(value[1:-1])]
        return {kind.lower(): {'match': value}}
    if kind == 'PROTOCOL':
        value = value.lower()
    return {EGERN_TYPES[kind]: {'match': value}}


def egern(source, rules, sets):
    """Generate native Egern config: single hidden subscription mount (no 账号合集), flatten only on leaf groups, fallback for sticky accounts."""
    general = mapping(source['General'])
    spec = groups(source['Proxy Group'])
    policy_groups = []
    for name, (kind, members, attrs) in spec.items():
        if name == '账号合集':
            continue
        inc_pat, exc_pat = group_filter_spec(name)
        if name == '机场合集':
            eg_kind = 'select'
            entry = {
                'name': '机场合集',
                'policies': ['REJECT'],
                'filter': combine_regex(None, JUNK_EXCLUDE),
                'hidden': True,
                'icon': 'globe',
                'latency_test_url': general['proxy-test-url'],
            }
            policy_groups.append({eg_kind: entry})
            continue

        if kind == 'select':
            eg_kind = 'select'
            clean_members = [m for m in members if m not in SURGE_POOL_GROUPS]
            if name == 'SpeedTest':
                # In Egern, avoid flatten:true on select groups that contain sub-groups (it flattens ALL sub-groups).
                clean_members = ['DIRECT', 'PROXY', '香港', '台湾', '新加坡', '日本', '美国', '欧洲', 'REJECT']
            entry = {'name': name, 'policies': clean_members, 'hidden': attrs.get('hidden') == '1'}
        else:
            eg_kind = 'fallback' if is_sticky_failover_group(name) else kind
            entry = {
                'name': name,
                'policies': ['机场合集'],
                'flatten': True,
                'filter': combine_regex(inc_pat, exc_pat),
                'hidden': attrs.get('hidden') == '1',
            }
            if eg_kind == 'fallback':
                entry['interval'] = int(attrs.get('interval', '300'))
            if eg_kind == 'smart' and attrs.get('policy-priority'):
                entry['priorities'] = dict(
                    (item.rsplit(':', 1)[0], float(item.rsplit(':', 1)[1]))
                    for item in attrs['policy-priority'].split(';')
                )

        entry['latency_test_url'] = general['proxy-test-url']
        icon = attrs.get('icon-url', '')
        if icon.startswith('https://'):
            entry['icon'] = icon
        elif icon.startswith('EMOJI::'):
            entry['icon'] = 'globe'
        policy_groups.append({eg_kind: entry})

    omitted = Counter()
    for slug, entries in sets.values():
        native = {'no_resolve': True}
        for line in entries:
            parts = fields(line)
            if parts[0] not in EGERN_TYPES:
                omitted[parts[0]] += 1
                continue
            native.setdefault(EGERN_TYPES[parts[0]] + '_set', []).append(parts[1])
        write('rules/egern/' + slug + '.yaml', yaml_text(native))

    native_rules = []
    for line in rules:
        parts = split_top(line)
        if parts[0] in {'AND', 'OR'}:
            entry = egern_condition(','.join(parts[:2]))
            policy = 'REJECT' if parts[2] == 'REJECT-NO-DROP' else parts[2]
            entry[parts[0].lower()]['policy'] = policy
        elif parts[0] == 'FINAL':
            entry = {'default': {'policy': parts[1]}}
        else:
            kind, value, policy = parts[:3]
            if policy == 'REJECT-NO-DROP':
                policy = 'REJECT'
            if kind == 'RULE-SET':
                value = value.replace('rules/source/', 'rules/egern/').removesuffix('.list') + '.yaml'
            settings = {'match': value, 'policy': policy}
            if 'no-resolve' in parts and kind in {'IP-CIDR', 'IP-CIDR6', 'IP-ASN', 'GEOIP'}:
                settings['no_resolve'] = True
            entry = {EGERN_TYPES[kind]: settings}
        native_rules.append(entry)

    forward = []
    for host, value in mapping(source['Host']).items():
        forward.append({'domain_wildcard': {'match': host, 'value': value.removeprefix('server:')}})
    forward.append({'domain_wildcard': {'match': '*', 'value': '默认DNS'}})

    config = {
        'ipv6': False, 'allow_external_connections': False, 'hijack_dns': ['*'],
        'geoip_db_url': general['geoip-maxmind-url'],
        'proxy_latency_test_url': general['proxy-test-url'],
        'direct_latency_test_url': general['internet-test-url'],
        'real_ip_domains': [item.strip() for item in general['always-real-ip'].split(',')],
        'dns': {
            'bootstrap': [item.strip() for item in general['dns-server'].split(',')],
            'upstreams': {'默认DNS': [item.strip() for item in general['encrypted-dns-server'].split(',')]},
            'forward': forward,
        },
        'policy_groups': policy_groups,
        'rules': native_rules,
        'url_rewrites': [],
        'header_rewrites': [],
        'mitm': {'hostnames': {'includes': [], 'excludes': []}},
        'modules': [
            {'name': 'Sub-Store', 'url': SUB_STORE + 'Egern.yaml', 'enabled': False},
            {'name': 'Script-Hub', 'url': SCRIPT_HUB + 'egern.yaml', 'enabled': False},
        ],
    }
    write('egern/egern.yaml', yaml_text(config))
    return dict(omitted)


def loon_groups(source):
    """Keep account exclusions separate from ordinary Loon region filters."""
    spec = groups(source['Proxy Group'])
    filter_defs = {
        **{name + '节点': combine_regex(*group_filter_spec(name))
           for name in spec if name in REGION_PATTERNS or name in ACCOUNT_REGION_GROUPS},
        '账号节点': combine_regex(*group_filter_spec('账号出口')),
        'AI节点': combine_regex(AI_UNLOCK_INCLUDE, NON_HK_EXCLUDE),
        '全部节点': combine_regex(None, JUNK_EXCLUDE),
    }

    result = []
    for name, (kind, members, attrs) in spec.items():
        if name in SURGE_POOL_GROUPS:
            continue
        if kind == 'select':
            loon_kind = 'select'
        elif is_sticky_failover_group(name):
            loon_kind = 'fallback'
        else:
            loon_kind = {'smart': 'url-test'}.get(kind, kind)

        expanded = [m for m in members if m not in SURGE_POOL_GROUPS]
        if name in REGION_PATTERNS or name in ACCOUNT_REGION_GROUPS:
            expanded.append(name + '节点')
        elif name == 'Auto':
            expanded += ['香港节点', '台湾节点', '新加坡节点', '日本节点', '美国节点']
        elif name == 'Emby自动':
            expanded += ['香港节点', '新加坡节点', '台湾节点', '日本节点']
        elif name == 'AI全解锁':
            expanded.append('AI节点')
        elif name == '账号出口':
            expanded.append('账号节点')
        elif name == 'AI':
            expanded.append('AI节点')
        elif name == 'SpeedTest':
            expanded.append('全部节点')

        parts = [loon_kind] + expanded
        if loon_kind != 'select':
            parts.append('interval = ' + attrs.get('interval', '300'))
            if loon_kind == 'url-test':
                parts.append('tolerance = ' + attrs.get('tolerance', '50'))
        icon = attrs.get('icon-url', '')
        if icon.startswith('https://'):
            parts.append('img-url = ' + icon)
        result.append(name + ' = ' + ','.join(parts))

    remote_filters = [
        fname + ' = NameRegex, FilterKey = ' + json.dumps(pattern, ensure_ascii=False)
        for fname, pattern in filter_defs.items()
    ]
    return result, remote_filters


def loon_rules(rules, sets):
    by_slug = {slug: lines for slug, lines in sets.values()}
    local, remote = ['DEST-PORT,53,REJECT'], []
    earlier_domains = {}
    last_domain = max((i for i, r in enumerate(rules) if r.startswith(('DOMAIN,', 'DOMAIN-SUFFIX,'))), default=-1)
    for index, line in enumerate(rules):
        if line.startswith('RULE-SET,'):
            _, url, policy, *_ = fields(line)
            tag = Path(urlsplit(url).path).stem
            remote.append(f'{url},policy={policy},tag={tag},enabled=true')
            if index > last_domain:
                continue
            for entry in by_slug[tag]:
                if entry.startswith(('DOMAIN,', 'DOMAIN-SUFFIX,')):
                    kind, host, *_ = entry.split(',')
                    earlier_domains.setdefault((kind, host), policy)
            continue
        # Local rules outrank subscriptions in Loon. Preserve earlier specific
        # matches (e.g. gemini.google before the local .google catch-all).
        if line.startswith(('DOMAIN,', 'DOMAIN-SUFFIX,')):
            kind, host, policy, *_ = fields(line)
            children = []
            for (match, domain), target in earlier_domains.items():
                if (match == 'DOMAIN-SUFFIX' and (host == domain or host.endswith('.' + domain))) or (
                        kind == 'DOMAIN' and domain == host):
                    # Leave the full subtree to the subscriptions in their original order.
                    break
                if kind == 'DOMAIN-SUFFIX' and (domain == host or domain.endswith('.' + host)):
                    children.append((match, domain, target))
            else:
                # A same-policy child may shield its own children from a later exception.
                while children and children[-1][2] == policy:
                    children.pop()
                local.extend(','.join(child) for child in children)
                local.append(line)
            continue
        local.append(translate_udp_rule(line, 'PROTOCOL,UDP', 'REJECT'))
    return list(dict.fromkeys(local)), remote


def loon(source, rules, sets, template_path):
    data = sections(template_path)
    groups_, filters = loon_groups(source)
    general = mapping(source['General'])

    data['General'] = [
        line for line in data.get('General', [])
        if line.split('=', 1)[0].strip() not in {'wifi-access-http-port', 'wifi-access-socks5-port'}
    ]
    synced_general = []
    for line in data['General']:
        key = line.split('=', 1)[0].strip()
        if key == 'dns-server':
            synced_general.append('dns-server = ' + general['dns-server'].replace(', ', ','))
        elif key == 'doh-server':
            synced_general.append('doh-server = ' + general['encrypted-dns-server'].replace(', ', ','))
        elif key == 'internet-test-url':
            synced_general.append('internet-test-url = ' + general['internet-test-url'])
        elif key == 'proxy-test-url':
            synced_general.append('proxy-test-url = ' + general['proxy-test-url'])
        else:
            synced_general.append(line)
    data['General'] = synced_general
    data['Proxy'] = []
    data['Remote Proxy'] = []
    data['Remote Filter'] = filters
    data['Proxy Group'] = groups_
    data['Rule'], data['Remote Rule'] = loon_rules(rules, sets)

    # The prior output is also the default template. Merging it back would
    # restore stale DNS overrides and could publish private host mappings.
    data['Host'] = list(source['Host'])

    data['Mitm'] = []
    data['Rewrite'] = []
    data['Script'] = []
    # Rebuild from a fixed list instead of copying plugin URLs or arguments from a local export.
    data['Plugin'] = [
        f'https://kelee.one/Tool/Loon/Lpx/{name}.lpx, policy=PROXY, pin=true, enabled=true'
        for name in ('Sub-Store', 'Script-Hub')
    ]

    order = ['General', 'Proxy', 'Remote Proxy', 'Remote Filter', 'Proxy Group', 'Rule', 'Remote Rule',
             'Host', 'Rewrite', 'Script', 'Plugin', 'Mitm']
    write('loon/loon.lcf', '# 基础配置参考 iKeLee / luestr/ProxyResource（CC BY-NC-SA 4.0）。\n' + profile(data, order).rstrip() + '\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path)
    parser.add_argument('--loon-source', type=Path)
    parser.add_argument('--refresh-rules', action='store_true')
    args = parser.parse_args()
    if args.source:
        import_surge(args.source.resolve())
    source = sections(ROOT / 'surge/Surge.conf')
    sets = source_sets(source, args.refresh_rules)
    rules = ordered_rules(source, sets)
    classical, skipped = classical_providers(sets)
    mihomo(source, rules, classical)
    stash(source, sets, classical)
    omitted = {
        'Mihomo': skipped,
        'Stash': {kind: count for kind, count in skipped.items() if kind not in {'USER-AGENT', 'URL-REGEX'}},
        'Quantumult X': quantumultx(source, rules, sets),
        'Egern': egern(source, rules, sets),
    }
    shadowrocket(source, rules)
    loon_template = args.loon_source.resolve() if args.loon_source else (ROOT / 'loon/loon.lcf')
    loon(source, rules, sets, loon_template)
    for index, line in enumerate(source['Rule']):
        parts = fields(line)
        if parts[0] in {'RULE-SET', 'DOMAIN-SET'}:
            parts[0] = 'RULE-SET'
            parts[1] = BASE + 'rules/source/' + sets[parts[1]][0] + '.list'
            source['Rule'][index] = ','.join(parts)
    write('surge/Surge.conf', profile(source, source))
    write('rules/unsupported.json', json.dumps(omitted, ensure_ascii=False, indent=2) + '\n')
    print('Surge, Mihomo, Stash, Shadowrocket, Quantumult X, Egern, Loon configurations ready')


if __name__ == '__main__':
    main()
