import importlib.util
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    'generate', Path(__file__).resolve().parents[1] / 'scripts/generate.py')
generate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generate)


class SourceImportTests(unittest.TestCase):
    def test_included_hosts_strip_comments_and_keep_https(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'Surge.conf').write_text('#!include Host.conf\n')
            (root / 'Host.conf').write_text(
                '[Host]\nrouter.local = server:system // Router\n'
                '*.example.com = server:https://223.5.5.5/dns-query // DoH\n')
            hosts = generate.mapping(generate.sections(root / 'Surge.conf')['Host'])
            self.assertEqual(hosts, {
                'router.local': 'server:system',
                '*.example.com': 'server:https://223.5.5.5/dns-query',
            })

    def test_import_removes_private_data_placeholders_and_adapts_public_pools(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'private.conf'
            source.write_text(
                '[General]\nhttp-api = test@127.0.0.1:6171\n'
                'http-api-mcp = true\nhttp-api-tls = true\n'
                'http-api-web-dashboard = true\nexternal-controller-access = test\n'
                'HTTP-API = secret\ndns-server = 223.5.5.5\n'
                '[Proxy]\nPrivate = snell, example.test, 443, psk=test\n'
                '[Proxy Group]\n'
                '机场合集 = select, Private, REJECT, '
                'Policy-Path=https://example.test/private-subscription, update-interval=3600\n'
                '账号合集 = select, REJECT, '
                'policy-path=https://example.test/account-subscription, update-interval=-1\n'
                'AI全解锁 = smart, policy-regex-filter=^(?!.*ikuuu).*Gemini.*, include-other-group=账号合集\n'
                '[Rule]\nFINAL,DIRECT\n'
                '[Host]\n'
                '[URL Rewrite]\n'
                '[Header Rewrite]\n'
                '[MITM]\nhostname = g.cn, api.abema.io\nca-p12 = test\nca-passphrase = test\n'
                'CA-P12 = test\nca-keystore-name = private\nserver-certificates = private\n'
                '[Script]\ntask = type=cron,cronexp=0 0 * * *,script-path=https://example.test/a.js\n')
            with patch.object(generate, 'ROOT', root):
                generate.import_surge(source)
            public = generate.sections(root / 'surge/Surge.conf')
            self.assertNotIn('private-subscription', (root / 'surge/Surge.conf').read_text())
            self.assertEqual(public['General'], ['dns-server = 223.5.5.5'])
            self.assertEqual(public['Proxy'], [])
            self.assertEqual(public['Script'], [])
            parsed = generate.groups(public['Proxy Group'])
            self.assertNotIn('policy-path', parsed['机场合集'][2])
            self.assertEqual(parsed['机场合集'][2]['include-all-proxies'], '1')
            self.assertEqual(parsed['账号合集'][2]['include-other-group'], '机场合集')
            self.assertEqual(
                parsed['AI全解锁'][2]['policy-regex-filter'],
                '(?i).*' + generate.AI_TAG_PATTERN + '.*')
            self.assertEqual(parsed['AI全解锁'][2]['include-other-group'], generate.PUBLIC_AI_REGIONS)
            self.assertEqual(generate.mapping(public['MITM']), {'hostname': 'g.cn, api.abema.io'})


class NonSurgeNativeAdaptationTests(unittest.TestCase):
    def test_semantic_filters_handle_transit_names_ai_tags_and_exclusions(self):
        ai_inc, ai_exc = generate.group_filter_spec('AI全解锁')
        ai_rx = re.compile(generate.combine_regex(ai_inc, ai_exc))
        # Only complete unlock tags qualify, regardless of their order or case.
        for name in [
            '🇺🇸 US-26 Enzonic [GPT|Gemini|Claude]',
            '🇯🇵 JP-34 [claude | GPT | gemini]',
            '🇬🇧 Britain 01 [Gemini|Claude|GPT]',
            '🇸🇬 SG-02 家宽 [Claude|Gemini|GPT]',
        ]:
            self.assertRegex(name, ai_rx)
        # Region, residential wording, or partial tags alone prove no service is unlocked.
        for name in [
            '🇯🇵 JP-01 飞鸟云',
            '广港IEPL 日本 01',
            '🇬🇧 Britain 01',
            '🇪🇺 EU-01 Enzonic',
            '🇸🇬 SG-02 家宽',
            '🇯🇵 JP-02 [GPT|Gemini]',
        ]:
            self.assertNotRegex(name, ai_rx)
        # Excluded regions and subscription metadata stay out even with a full tag.
        for name in [
            '🇭🇰 HK-01 [GPT|Gemini|Claude]',
            '港01 家宽',
            '🇹🇼 Taiwan 01',
            '🇦🇪 Dubai 01',
            '🇸🇬 SG-01 ikuuu [GPT|Gemini|Claude]',
            '🇯🇵 JP-19 [GPT|Gemini|Claude] ikuuu',
            '🇲🇴 澳门 01',
            '🇨🇳 回国 01',
            '🇷🇺 俄罗斯 01',
            '剩余流量：100 GB',
        ]:
            self.assertNotRegex(name, ai_rx)

        hk_inc, hk_exc = generate.group_filter_spec('香港')
        hk_rx = re.compile(generate.combine_regex(hk_inc, hk_exc))
        self.assertRegex('🇭🇰 HK-01 良心云', hk_rx)
        self.assertRegex('港01 良心云', hk_rx)
        self.assertNotRegex('广港IEPL 日本 01', hk_rx)
        self.assertNotRegex('深港专线 新加坡 01', hk_rx)

    def test_sticky_failover_classification(self):
        self.assertTrue(generate.is_sticky_failover_group('AI全解锁'))
        self.assertTrue(generate.is_sticky_failover_group('账号-日本'))
        self.assertFalse(generate.is_sticky_failover_group('日本'))
        self.assertFalse(generate.is_sticky_failover_group('Auto'))
        self.assertFalse(generate.is_sticky_failover_group('Emby自动'))

    def test_account_filters_require_ai_label_and_region(self):
        for name, region in [('账号-日本', '日本'), ('账号-美国', 'US')]:
            inc, exc = generate.group_filter_spec(name)
            rx = re.compile(generate.combine_regex(inc, exc))
            self.assertRegex('GPT ' + region, rx)
            self.assertRegex(region + ' [Claude]', rx)
            self.assertNotRegex(region, rx)
            self.assertNotRegex('GPT 香港 ' + region, rx)


class ClientProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = generate.sections(generate.ROOT / 'surge/Surge.conf')
        cls.loon = generate.sections(generate.ROOT / 'loon/loon.lcf')
        cls.shadowrocket = generate.sections(generate.ROOT / 'shadowrocket/shadowrocket.conf')
        cls.mihomo, cls.stash, cls.override, cls.egern = json.loads(subprocess.check_output([
            'ruby', '-ryaml', '-rjson', '-e', 'puts ARGV.map { |p| YAML.load_file(p) }.to_json',
            'mihomo/mihomo.yaml', 'stash/stash.yaml', 'mihomo/mihomo-override.yaml', 'egern/egern.yaml',
        ], cwd=generate.ROOT))

    @staticmethod
    def matches(group, node):
        return re.search(group['filter'], node) and not re.search(group['exclude-filter'], node)

    def test_surge_pools_and_smart_priorities(self):
        groups = generate.groups(self.source['Proxy Group'])
        ai = groups['AI全解锁'][2]
        self.assertEqual(ai['policy-regex-filter'], '(?i).*' + generate.AI_TAG_PATTERN + '.*')
        self.assertEqual(ai['include-other-group'], '账号-日本, 账号-美国, 账号-欧洲')
        account = groups['账号合集'][2]['policy-regex-filter']
        self.assertRegex('广港IEPL 日本 01', account)
        for name in ['香港 日本', 'jp IKUUU', 'US 到期', 'RU-01', '澳门 02']:
            self.assertNotRegex(name, account)
        hk = groups['香港'][2]['policy-regex-filter']
        self.assertRegex('hk-01', hk)
        self.assertNotRegex('深港专线 新加坡', hk)
        self.assertNotRegex('广港IEPL 日本', hk)

        stash = {g['name']: g for g in self.stash['proxy-groups']}
        egern = {g['smart']['name']: g['smart'] for g in self.egern['policy_groups'] if 'smart' in g}
        for name in ('Auto', 'Emby自动', 'AI全解锁'):
            priority = groups[name][2]['policy-priority']
            weights = {k: float(v) for k, v in (s.rsplit(':', 1) for s in priority.split(';'))}
            if name != 'AI全解锁':
                self.assertEqual(stash[name]['policy-priority'], priority)
                self.assertEqual(egern[name]['priorities'], weights)
            self.assertFalse(any(re.search(rx, 'Australia') for rx in weights))
            if name == 'Auto':
                for node, weight in [('广港IEPL 日本', 0.95), ('sg-02', 0.80)]:
                    self.assertEqual([v for rx, v in weights.items() if re.search(rx, node)], [weight])

    def test_local_dns_and_fake_ip_exceptions(self):
        qx = (generate.ROOT / 'quantumultx/quantumultx.conf').read_text().splitlines()
        real_ip = generate.fields(generate.mapping(self.source['General'])['always-real-ip'])
        for host in ('*.lan', 'home.arpa', '*.home.arpa', '*.localdomain'):
            self.assertIn(host, real_ip)
            for profile in (self.source, self.loon, self.shadowrocket):
                self.assertEqual(generate.mapping(profile['Host'])[host], 'server:system')
            self.assertIn(f'server = /{host}/system', qx)
            self.assertIn(host, self.egern['real_ip_domains'])
            self.assertIn({'domain_wildcard': {'match': host, 'value': 'system'}}, self.egern['dns']['forward'])
            self.assertEqual(self.stash['dns']['nameserver-policy'][host], 'system')
            self.assertEqual(self.stash['dns']['fake-ip-filter'].count(host), 1)
            self.assertEqual(self.mihomo['dns']['nameserver-policy'][host], 'system://')
        self.assertEqual(self.mihomo['dns'], self.override['dns'])
        filters = self.mihomo['dns']['fake-ip-filter']
        for suffix in ('lan', 'local', 'localdomain', 'home.arpa'):
            self.assertEqual(filters.count(f'DOMAIN-SUFFIX,{suffix},real-ip'), 1)
        self.assertNotIn('DOMAIN,home.arpa,real-ip', filters)
        self.assertEqual(filters[-1], 'MATCH,fake-ip')

    def test_unknown_domains_do_not_require_ip_lookup(self):
        for rules in (self.source['Rule'], self.shadowrocket['Rule'], self.mihomo['rules'],
                      self.override['rules'], self.stash['rules'], self.loon['Rule']):
            self.assertEqual(rules[-2], 'GEOIP,CN,DIRECT,no-resolve')
            self.assertIn(',兜底', rules[-1])
            for line in rules:
                if line.startswith(('IP-CIDR,', 'IP-CIDR6,', 'IP-ASN,')):
                    self.assertIn('no-resolve', generate.fields(line))
        for rules in (self.source['Rule'], self.shadowrocket['Rule'], self.mihomo['rules']):
            self.assertTrue(next(r for r in rules if 'asn.china' in r).endswith(',DIRECT,no-resolve'))
        for folder in ('source', 'mihomo'):
            for path in (generate.ROOT / 'rules' / folder).glob('*.list'):
                for line in generate.active(path.read_text()):
                    if line.startswith(('IP-CIDR,', 'IP-CIDR6,', 'IP-ASN,')):
                        self.assertIn('no-resolve', generate.fields(line), (path, line))
        self.assertTrue(self.egern['rules'][-2]['geoip']['no_resolve'])
        self.assertTrue((generate.ROOT / 'rules/egern/asn.china.yaml').read_text().startswith('no_resolve: true'))

    def test_dns_and_real_ip_scope(self):
        general = generate.mapping(self.source['General'])
        real = generate.fields(general['always-real-ip'])
        self.assertEqual(general['hijack-dns'], '*:53')
        self.assertEqual(general['allow-dns-svcb'], 'false')
        self.assertEqual(general['encrypted-dns-skip-cert-verification'], 'false')
        self.assertEqual(general['proxy-test-url'], 'https://cp.cloudflare.com/generate_204')
        for pattern in ('time.*.com', 'ntp.*.com', '*.stun.twilio.com', '*.turn.twilio.com'):
            self.assertNotIn(pattern, real)
        for host in ('captive.apple.com', 'time.windows.com', 'router.asus.com', 'tplogin.cn'):
            self.assertIn(host, real)
        hosts = generate.mapping(self.source['Host'])
        self.assertFalse(any('google.com' in name for name in hosts))
        self.assertEqual(self.loon['Host'], self.source['Host'])
        self.assertEqual(self.shadowrocket['Host'], self.source['Host'])
        doh = generate.fields(general['encrypted-dns-server'])
        self.assertEqual(len(doh), 2)
        for cfg in (self.stash, self.mihomo):
            self.assertEqual(cfg['dns']['nameserver'], doh)
            self.assertEqual(cfg['dns']['proxy-server-nameserver'], doh)
            self.assertEqual(set(cfg['dns']['nameserver-policy']), set(hosts))
        qx = generate.sections(generate.ROOT / 'quantumultx/quantumultx.conf')
        self.assertEqual(generate.mapping(qx['general'])['dns_exclusion_list'], general['always-real-ip'])
        self.assertIn('no-system', qx['dns'])
        self.assertEqual(self.egern['dns']['upstreams']['默认DNS'], doh)
        self.assertEqual(generate.mapping(self.shadowrocket['General'])['dns-fallback-system'], 'false')

    def test_qx_domain_fallback_precedes_only_ip_rules(self):
        config = generate.sections(generate.ROOT / 'quantumultx/quantumultx.conf')
        rules = (generate.ROOT / 'quantumultx/routing.list').read_text().splitlines()
        self.assertEqual(config['filter_local'], ['final, 兜底'])
        guard = 'host-keyword, ., 兜底'
        self.assertEqual(rules.count(guard), 1)
        index = rules.index(guard)
        self.assertTrue(all(r.startswith(('host', 'user-agent,')) for r in rules[:index]))
        self.assertTrue(all(r.startswith(('ip-cidr,', 'ip6-cidr,', 'ip-asn,', 'geoip,'))
                            for r in rules[index+1:]))
        self.assertIn('ip-cidr, 192.168.0.0/16, direct', rules[index+1:])
        self.assertEqual(rules[-1], 'geoip, CN, direct')

    def test_qx_first_match_across_subscriptions(self):
        rules = ['DOMAIN,login.example.com,AI', 'RULE-SET,https://example.com/a.list,REJECT',
                 'RULE-SET,https://example.com/b.list,DIRECT', 'FINAL,兜底']
        sets = {
            'a': ('a', ['DOMAIN-SUFFIX,example.com', 'DOMAIN,ads.test', 'IP-CIDR,192.0.2.1/32']),
            'b': ('b', ['DOMAIN,ADS.test', 'DOMAIN,ad.example.com', 'DOMAIN-SUFFIX,sub.example.com',
                        'DOMAIN-SUFFIX,EXAMPLE.COM', 'DOMAIN,notexample.com', 'IP-CIDR,192.0.2.1/32']),
        }
        with tempfile.TemporaryDirectory() as directory, patch.object(generate, 'ROOT', Path(directory)):
            generate.quantumultx(self.source, rules, sets)
            lines = (Path(directory) / 'quantumultx/routing.list').read_text().splitlines()
        self.assertEqual(lines, [
            'host, login.example.com, AI', 'host-suffix, example.com, reject', 'host, ads.test, reject',
            'host, notexample.com, direct', 'host-keyword, ., 兜底', 'ip-cidr, 192.0.2.1/32, reject',
        ])

    def test_awavenue_and_statsig_exception_across_clients(self):
        slug = 'awavenue-ads-rule-surge-rule-set'
        url = generate.BASE + f'rules/source/{slug}.list'
        exception = 'DOMAIN,api.statsig.com,AI'
        for rules in (self.source['Rule'], self.shadowrocket['Rule'], self.mihomo['rules'],
                      self.override['rules'], self.stash['rules']):
            ads = [r for r in rules if slug in r]
            self.assertEqual(len(ads), 1)
            self.assertEqual(generate.fields(ads[0])[2], 'REJECT')
            self.assertLess(rules.index(exception), rules.index(ads[0]))
        self.assertIn(exception, self.loon['Rule'])
        self.assertIn(f'{url},policy=REJECT,tag={slug},enabled=true', self.loon['Remote Rule'])
        egern = self.egern['rules']
        self.assertLess(egern.index({'domain': {'match': 'api.statsig.com', 'policy': 'AI'}}),
                        egern.index({'rule_set': {'match': generate.BASE + f'rules/egern/{slug}.yaml',
                                                 'policy': 'REJECT'}}))
        lines = (generate.ROOT / 'quantumultx/routing.list').read_text().splitlines()
        keys = [line.rsplit(', ', 1)[0].lower() for line in lines]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn('host, api.statsig.com, AI', lines)
        self.assertIn('host, statsigapi.net, reject', lines)
        self.assertIn('host-suffix, download.microsoft.com, PROXY', lines)
        self.assertNotIn('host, download.microsoft.com, direct', lines)

    def test_direct_and_proxy_overrides(self):
        qx = (generate.ROOT / 'quantumultx/routing.list').read_text().splitlines()
        for kind, host, target in [('DOMAIN-SUFFIX', 'steamcontent.com', 'DIRECT'),
                                   ('DOMAIN-SUFFIX', 'msftconnecttest.com', 'DIRECT'),
                                   ('DOMAIN-SUFFIX', 'browserleaks.com', 'PROXY'),
                                   ('DOMAIN', 'time.windows.com', 'DIRECT'),
                                   ('DOMAIN', 'stun.voip.blackberry.com', 'PROXY'),
                                   ('DOMAIN', 'fonts.gstatic.com', 'DIRECT'),
                                   ('DOMAIN', 'fonts.googleapis.com', 'DIRECT')]:
            rule = ','.join([kind, host, target])
            for rules in (self.source['Rule'], self.shadowrocket['Rule'], self.loon['Rule'],
                          self.stash['rules'], self.mihomo['rules']):
                self.assertIn(rule, rules)
                if host.startswith('fonts.'):
                    self.assertLess(rules.index(rule), next(i for i, r in enumerate(rules) if 'gemini.google)' in r))
            key = 'host' if kind == 'DOMAIN' else 'host-suffix'
            prefix = f'{key}, {host}, '
            self.assertEqual([r for r in qx if r.startswith(prefix)],
                             [prefix + ('direct' if target == 'DIRECT' else target)])
            self.assertIn({kind.lower().replace('-', '_'): {'match': host, 'policy': target}}, self.egern['rules'])

    def test_surge_rewrite_boundaries_and_mitm(self):
        self.assertFalse(self.source['Header Rewrite'])
        mitm = generate.mapping(self.source['MITM'])
        self.assertEqual(mitm['skip-server-cert-verify'], 'false')
        hosts = generate.fields(mitm['hostname'])
        self.assertIn('-*.icloud.com.cn', hosts)
        self.assertIn('-pay.weixin.qq.com', hosts)
        self.assertEqual([h for h in hosts if not h.startswith('-')],
                         ['g.cn', 'www.g.cn', 'google.cn', 'www.google.cn', 'ditu.google.cn',
                          'maps.google.cn', 'api.abema.io'])
        search, maps, check = [re.compile(r.split()[0].strip('"')) for r in self.source['URL Rewrite']]
        self.assertEqual(search.fullmatch('https://www.google.cn/search?q=a%2Bb').group(1), '/search?q=a%2Bb')
        self.assertEqual(maps.fullmatch('https://maps.google.cn:443?q=1').group(1), '?q=1')
        self.assertIsNone(search.match('https://google.cn.example.org/'))
        self.assertTrue(check.match('https://api.abema.io/v12/ip/check?x=1'))
        self.assertIsNone(check.match('https://api.abema.io/v1/ip/checkout'))

    def test_download_and_account_exceptions(self):
        exceptions = ['DOMAIN,gateway.icloud.com,DIRECT', 'DOMAIN,api.github.com,国际基础服务']
        edge = 'DOMAIN-SUFFIX,edgedl.me.gvt1.com,PROXY'
        downloads = [r for r in self.source['Rule'] if r.startswith(('DOMAIN,', 'DOMAIN-SUFFIX,'))
                     and r.endswith(',PROXY')]
        self.assertIn(edge, downloads)
        self.assertIn('DOMAIN,files.pythonhosted.org,PROXY', downloads)
        self.assertIn('DOMAIN,packages.microsoft.com,PROXY', downloads)
        for rules in (self.source['Rule'], self.shadowrocket['Rule'], self.mihomo['rules'],
                      self.stash['rules'], self.loon['Rule']):
            self.assertFalse(set(exceptions + downloads) - set(rules))
            block = next(r for r in rules if r.startswith('AND,') and 'DOMAIN-SUFFIX,gemini.google' in r)
            self.assertIn('PORT,443', block)
            self.assertIn('UDP', block)
            self.assertIn(',REJECT', block)
            self.assertLess(rules.index(block), rules.index(exceptions[0]))
            if rules is not self.loon['Rule']:
                for policy, entries in [('AI', exceptions), ('国际媒体', [edge])]:
                    pos = next(i for i, r in enumerate(rules) if r.startswith('RULE-SET,')
                               and generate.fields(r)[2] == policy)
                    for entry in entries:
                        self.assertLess(rules.index(entry), pos)

        qx = (generate.ROOT / 'quantumultx/routing.list').read_text().splitlines()
        egern = self.egern['rules']
        for rule in exceptions + downloads:
            kind, host, policy = rule.split(',')
            key = 'host' if kind == 'DOMAIN' else 'host-suffix'
            target = 'direct' if policy == 'DIRECT' else policy
            line = f'{key}, {host}, {target}'
            self.assertIn(line, qx)
            if key == 'host':
                self.assertEqual([r for r in qx if r.startswith(f'host, {host}, ')], [line])
            native = {kind.lower().replace('-', '_'): {'match': host, 'policy': policy}}
            self.assertIn(native, egern)
            if rule in exceptions or rule == edge:
                group = '国际媒体' if rule == edge else 'AI'
                pos = next(i for i, r in enumerate(egern) if r.get('rule_set', {}).get('policy') == group)
                self.assertLess(egern.index(native), pos)
        self.assertLess(qx.index('host-suffix, edgedl.me.gvt1.com, PROXY'),
                        qx.index('host-suffix, gvt1.com, 国际媒体'))
        self.assertLess(qx.index('host, gateway.icloud.com, direct'),
                        qx.index('host-suffix, gateway.icloud.com, AI'))

    def test_mihomo_candidates_work_without_tags(self):
        groups = {g['name']: g for g in self.mihomo['proxy-groups']}
        self.assertEqual(self.mihomo['proxy-groups'], self.override['proxy-groups'])
        self.assertNotIn('AI全解锁', groups)
        self.assertEqual(groups['AI']['proxies'][0], 'AI候选')
        candidates = groups['AI候选']
        for name in generate.ACCOUNT_REGION_GROUPS | {'AI候选'}:
            self.assertEqual(groups[name]['type'], 'fallback')
            self.assertEqual(groups[name]['empty-fallback'], 'REJECT')
        for node in ['广港IEPL 日本 01', 'US-02', '伦敦 03']:
            self.assertTrue(self.matches(candidates, node), node)
        for node in ['SG-02 家宽', '台湾 01']:
            self.assertFalse(self.matches(candidates, node), node)
            self.assertTrue(self.matches(groups['AI'], node), node)
        for node in ['Dubai [GPT|Gemini|Claude]', '住宅 ISP', '香港 日本', 'US 到期', 'JP ikuuu']:
            self.assertFalse(self.matches(candidates, node), node)
            self.assertFalse(self.matches(groups['AI'], node), node)

    def test_stash_only_adds_complete_unlock_tags_to_ai(self):
        ai = next(g for g in self.stash['proxy-groups'] if g['name'] == 'AI')
        self.assertEqual(ai['proxies'][0], 'REJECT')
        self.assertIn('账号出口', ai['proxies'])
        self.assertTrue(ai['include-all'])
        for node in ['广港IEPL 日本 01 [GPT|Gemini|Claude]', 'SG [claude | GPT | gemini]']:
            self.assertTrue(self.matches(ai, node), node)
        for node in ['日本 原生 AI', '美国 [GPT|Gemini]', 'SG [GPT|GPT|Claude]',
                     'JP [GPT] [Gemini] [Claude]', 'JP [GPT|Gemini|Claude] 流量',
                     '香港 [GPT|Gemini|Claude]', 'RU [GPT|Gemini|Claude]']:
            self.assertFalse(self.matches(ai, node), node)

    def test_stash_native_settings_and_references(self):
        groups = {g['name']: g for g in self.stash['proxy-groups']}
        self.assertEqual(sum(not g['hidden'] for g in groups.values()), 10)
        self.assertNotIn('AI全解锁', groups)
        for group in groups.values():
            self.assertFalse(set(group.get('proxies', [])) - groups.keys() - {'DIRECT', 'REJECT'})
            if group['type'] == 'select':
                self.assertEqual(group['interval'], -1)
            elif group['name'] in generate.ACCOUNT_REGION_GROUPS:
                self.assertEqual(group['type'], 'fallback')
                self.assertTrue(group['lazy'])
            else:
                self.assertEqual(group['type'], 'smart')
                self.assertFalse({'proxies', 'interval', 'lazy', 'tolerance'} & group.keys())
        self.assertIn('policy-priority', groups['Auto'])
        self.assertFalse({'tun', 'geox-url', 'proxies', 'proxy-providers'} & self.stash.keys())
        self.assertEqual(self.stash['dns']['nameserver-policy']['myrouter.local'], 'system')
        self.assertIn('*.lan', self.stash['dns']['fake-ip-filter'])
        self.assertEqual(self.stash['http']['mitm'], [])
        self.assertEqual(self.stash['http']['header-rewrite'], [])
        self.assertEqual(self.stash['http']['url-rewrite'], [])
        rules = self.stash['rules']
        self.assertEqual([r for r in rules if ',pre-matching' in r],
                         [r for r in self.source['Rule'] if ',pre-matching' in r])
        self.assertFalse(any(',pre-matching' in r for r in self.mihomo['rules']))
        self.assertEqual(rules[-1], 'MATCH,兜底')
        self.assertTrue(any('PROTOCOL,QUIC' in r and r.endswith(',REJECT-NO-DROP') for r in rules))
        refs = [r.split(',') for r in rules if r.startswith('RULE-SET,')]
        self.assertTrue(all(len(parts) == 3 for parts in refs))
        self.assertEqual({r[1] for r in refs}, self.stash['rule-providers'].keys())
        for name, provider in self.stash['rule-providers'].items():
            snapshot = f'rules/source/{name}.list'
            entries = generate.active((generate.ROOT / snapshot).read_text())
            if any(r.startswith(('URL-REGEX,', 'USER-AGENT,')) for r in entries):
                self.assertEqual(provider['url'], generate.CDN + snapshot)
            else:
                self.assertEqual(provider['url'], self.mihomo['rule-providers'][name]['url'])
            self.assertFalse({'type', 'path', 'proxy'} & provider.keys())
        omissions = json.loads((generate.ROOT / 'rules/unsupported.json').read_text())
        self.assertEqual(omissions['Stash'], {})

    def test_loon_remote_rules_keep_policy_order_and_local_ip_flags(self):
        loon = self.loon
        expected = [generate.fields(r)[1:3] for r in self.source['Rule'] if r.startswith('RULE-SET,')]
        self.assertEqual(loon['Remote Rule'], [
            f'{url},policy={policy},tag={Path(url).stem},enabled=true' for url, policy in expected])
        local = loon['Rule']
        self.assertFalse(any(r.startswith('RULE-SET,') for r in local))
        self.assertEqual(local[-1], 'FINAL,兜底')
        self.assertCountEqual([r for r in local if r.startswith('IP-CIDR,')], [
            r.replace(',pre-matching', '') for r in self.source['Rule'] if r.startswith('IP-CIDR,')])
        self.assertLess(local.index('DOMAIN-SUFFIX,gemini.google,AI'),
                        local.index('DOMAIN-SUFFIX,google,国际基础服务'))
        self.assertLess(local.index('DOMAIN-SUFFIX,yt3.ggpht.com,国际媒体'),
                        local.index('DOMAIN-SUFFIX,ggpht.com,国际基础服务'))

    def test_loon_account_filters_exclude_mixed_regions(self):
        filters = generate.mapping(self.loon['Remote Filter'])
        groups = generate.mapping(self.loon['Proxy Group'])
        for name in generate.ACCOUNT_REGION_GROUPS:
            key = name + '节点'
            self.assertIn(key, generate.fields(groups[name]))
            rx = json.loads(filters[key].split('FilterKey = ', 1)[1])
            region = name.removeprefix('账号-')
            self.assertRegex('GPT ' + region, rx)
            self.assertNotRegex('广港IEPL ' + region, rx)
            self.assertNotRegex('GPT 香港 ' + region, rx)
            self.assertNotRegex('GPT ' + region + ' IKUUU', rx)

    def test_loon_reimport_discards_private_rules_and_plugins(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / 'old.lcf'
            template.write_text(
                '[Rule]\nDOMAIN-SUFFIX,legacy.test,PROXY\nRULE-SET,Self-Use Rules,DIRECT\n'
                '[Remote Rule]\nhttps://legacy.test/custom.list,policy=PROXY\n'
                '[Host]\nlegacy.test = server:system\n[Plugin]\nhttps://legacy.test/Sub-Store.lpx, enabled=true\n'
                'https://legacy.test/extra.lpx, enabled=true\n'
                '[Mitm]\nhostname = legacy.test\n[Rewrite]\nlegacy.test\n[Script]\nlegacy.test\n')
            with patch.object(generate, 'ROOT', root):
                generate.loon(self.source, ['FINAL,兜底'], {}, template)
            output = root / 'loon/loon.lcf'
            self.assertNotIn('legacy.test', output.read_text())
            clean = generate.sections(output)
            self.assertEqual(clean['Rule'], ['DEST-PORT,53,REJECT', 'FINAL,兜底'])
            self.assertEqual(clean['Remote Rule'], [])
            self.assertEqual(clean['Plugin'], self.loon['Plugin'])

    def test_non_surge_rewrite_cleanup_and_modules(self):
        for section in ('Mitm', 'Rewrite', 'Script'):
            self.assertEqual(self.loon[section], [])
        self.assertEqual([line.split(',', 1)[0] for line in self.loon['Plugin']], [
            'https://kelee.one/Tool/Loon/Lpx/Sub-Store.lpx',
            'https://kelee.one/Tool/Loon/Lpx/Script-Hub.lpx',
        ])
        self.assertEqual(self.egern['url_rewrites'], [])
        self.assertEqual(self.egern['header_rewrites'], [])
        self.assertEqual(self.egern['mitm']['hostnames'], {'includes': [], 'excludes': []})
        self.assertEqual([(m['name'], m['url'], m['enabled']) for m in self.egern['modules']], [
            ('Sub-Store', generate.SUB_STORE + 'Egern.yaml', False),
            ('Script-Hub', generate.SCRIPT_HUB + 'egern.yaml', False),
        ])
        qx = generate.sections(generate.ROOT / 'quantumultx/quantumultx.conf')
        self.assertEqual(qx['rewrite_remote'], [
            generate.SUB_STORE + 'QX.snippet, tag=Sub-Store, enabled=false',
            generate.SCRIPT_HUB + 'qx.conf, tag=Script-Hub, enabled=false',
        ])
        for section in ('rewrite_local', 'task_local', 'mitm'):
            self.assertEqual(qx[section], [])
        for section in ('URL Rewrite', 'Script'):
            self.assertEqual(self.shadowrocket[section], [])
        self.assertNotIn('hostname', generate.mapping(self.shadowrocket['MITM']))
        for path, sub, hub in [('stash/stash.yaml', 'Stash.stoverride', 'stash.stoverride'),
                               ('shadowrocket/shadowrocket.conf', 'Surge-Noability.sgmodule', 'rocket.module')]:
            text = (generate.ROOT / path).read_text()
            self.assertIn('# Sub-Store: ' + generate.SUB_STORE + sub, text)
            self.assertIn('# Script-Hub: ' + generate.SCRIPT_HUB + hub, text)

    def test_account_policy_filters_use_any_ai_tag_across_clients(self):
        qx = generate.sections(generate.ROOT / 'quantumultx/quantumultx.conf')['policy']
        qx_filters = {line.split(' = ')[1].split(',')[0]: line.split('server-tag-regex=')[1].split(',')[0]
                      for line in qx if 'server-tag-regex=' in line}
        sr = generate.groups(self.shadowrocket['Proxy Group'])
        loon = generate.mapping(self.loon['Remote Filter'])
        eg = {v['name']: v for group in self.egern['policy_groups'] for v in group.values()}
        self.assertCountEqual(eg['账号出口']['policies'], generate.ACCOUNT_REGION_GROUPS | {'REJECT'})
        for name in sorted(generate.ACCOUNT_REGION_GROUPS | {'账号出口'}):
            region = name.removeprefix('账号-') if name != '账号出口' else '日本'
            key = '账号节点' if name == '账号出口' else name + '节点'
            patterns = {
                'Loon': json.loads(loon[key].split('FilterKey = ')[1]),
                'Shadowrocket': sr[name][2]['policy-regex-filter'],
                'Quantumult X': qx_filters[name],
            }
            if name != '账号出口':
                patterns['Egern'] = eg[name]['filter']
            cases = [(region + ' [gpt]', True), ('Claude ' + region, True),
                     (region + ' [Gemini|GPT]', True), (region + ' Gemini', True),
                     (region, False), (region + ' GPTPlus', False), (region + ' GPT 到期', False),
                     ('香港 ' + region + ' [GPT]', False), (region + ' RU Gemini', False)]
            if name != '账号出口':
                cases.append(('美国 GPT' if region == '日本' else '日本 GPT', False))
            for node, expected in cases:
                for client, pattern in patterns.items():
                    with self.subTest(client=client, group=name, node=node):
                        self.assertEqual(bool(re.search(pattern, node)), expected)
                for client, profile in [('Mihomo', self.mihomo), ('Stash', self.stash)]:
                    with self.subTest(client=client, group=name, node=node):
                        group = next(g for g in profile['proxy-groups'] if g['name'] == name)
                        self.assertEqual(bool(self.matches(group, node)), expected)

    def test_loon_preserves_overlapping_subscription_domains(self):
        first, second = 'https://example.org/a.list', 'https://example.org/b.list'
        sets = {
            first: ('a', ['DOMAIN-SUFFIX,safe.example', 'DOMAIN-SUFFIX,covered.test']),
            second: ('b', ['DOMAIN,bad.safe.example', 'DOMAIN-SUFFIX,media.example', 'DOMAIN,other.org']),
        }
        local, _ = generate.loon_rules([
            f'RULE-SET,{first},DIRECT,no-resolve', f'RULE-SET,{second},PROXY',
            'DOMAIN-SUFFIX,example,DIRECT', 'DOMAIN,child.covered.test,AI',
            'IP-CIDR,192.0.2.1/32,DIRECT,no-resolve', 'FINAL,兜底',
        ], sets)
        self.assertLess(local.index('DOMAIN-SUFFIX,safe.example,DIRECT'),
                        local.index('DOMAIN,bad.safe.example,PROXY'))
        self.assertLess(local.index('DOMAIN-SUFFIX,media.example,PROXY'),
                        local.index('DOMAIN-SUFFIX,example,DIRECT'))
        self.assertNotIn('DOMAIN,child.covered.test,AI', local)
        self.assertNotIn('DOMAIN,other.org,PROXY', local)
        self.assertEqual(local[-2:], ['IP-CIDR,192.0.2.1/32,DIRECT,no-resolve', 'FINAL,兜底'])


class RuleSnapshotTests(unittest.TestCase):
    def test_refresh_and_cache_keep_no_resolve_on_ip_entries_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            url = 'https://example.org/test.list'
            source = {'Rule': [f'RULE-SET,{url},DIRECT,no-resolve']}
            data = ('IP-ASN,4134\nIP-CIDR,10.0.0.0/8,no-resolve\n'
                    'IP-CIDR6,fc00::/7\nDOMAIN,example.org\n')
            expected = ['IP-ASN,4134,no-resolve', 'IP-CIDR,10.0.0.0/8,no-resolve',
                        'IP-CIDR6,fc00::/7,no-resolve', 'DOMAIN,example.org']
            with patch.object(generate, 'ROOT', root), patch.object(
                    generate, 'download', return_value=data) as download:
                self.assertEqual(generate.source_sets(source, True)[url][1], expected)
                path = root / 'rules/source/test.list'
                path.write_text(data.replace('4134', '4134 // comment'))
                for _ in range(2):
                    self.assertEqual(generate.source_sets(source, False)[url][1], expected)
                self.assertIn('4134,no-resolve // comment', path.read_text())
                download.assert_called_once_with(url)

    def test_changed_upstream_refreshes_snapshot_and_removes_obsolete_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old_url = 'https://old.example/douyin.list'
            new_url = 'https://new.example/douyin.list'
            for folder, suffix in [('source', '.list'), ('mihomo', '.list'), ('egern', '.yaml')]:
                target = root / 'rules' / folder
                target.mkdir(parents=True)
                (target / ('obsolete' + suffix)).write_text('old\n')
            (root / 'rules/source/douyin.list').write_text('DOMAIN,old.example\n')
            (root / 'rules/sources.json').write_text(json.dumps([
                {'name': 'douyin', 'url': old_url, 'type': 'RULE-SET'},
                {'name': 'obsolete', 'url': 'https://old.example/obsolete.list', 'type': 'RULE-SET'},
            ]))
            source = {'Rule': ['RULE-SET,' + new_url + ',DIRECT']}
            with patch.object(generate, 'ROOT', root), patch.object(
                    generate, 'download', return_value='DOMAIN,new.example\n') as download:
                result = generate.source_sets(source, False)
                download.assert_called_once_with(new_url)
                self.assertEqual(result[new_url], ('douyin', ['DOMAIN,new.example']))
                download.reset_mock()
                generate.source_sets(source, False)
                download.assert_not_called()
            for folder, suffix in [('source', '.list'), ('mihomo', '.list'), ('egern', '.yaml')]:
                self.assertFalse((root / 'rules' / folder / ('obsolete' + suffix)).exists())

    def test_udp_quic_rule_translation(self):
        rule = 'AND,((OR,((PROTOCOL,UDP), (PROTOCOL,QUIC))), (DEST-PORT,443), (DOMAIN-SUFFIX,google.com)),REJECT-NO-DROP'
        self.assertEqual(
            generate.translate_udp_rule(rule, 'NETWORK,UDP', 'REJECT').replace('DEST-PORT,', 'DST-PORT,'),
            'AND,((NETWORK,UDP), (DST-PORT,443), (DOMAIN-SUFFIX,google.com)),REJECT',
        )
        self.assertEqual(
            generate.translate_udp_rule(rule, 'PROTOCOL,UDP', 'REJECT'),
            'AND,((PROTOCOL,UDP), (DEST-PORT,443), (DOMAIN-SUFFIX,google.com)),REJECT',
        )


if __name__ == '__main__':
    unittest.main()
