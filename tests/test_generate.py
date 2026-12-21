import importlib.util
import json
import re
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
                'dns-server = 223.5.5.5\n'
                '[Proxy]\nPrivate = snell, example.test, 443, psk=test\n'
                '[Proxy Group]\n'
                '机场合集 = select, Private, REJECT, '
                'policy-path=https://example.test/private-subscription, update-interval=3600\n'
                '账号合集 = select, REJECT, '
                'policy-path=https://example.test/account-subscription, update-interval=-1\n'
                'AI全解锁 = smart, policy-regex-filter=^(?!.*ikuuu).*Gemini.*, include-other-group=账号合集\n'
                '[Rule]\nFINAL,DIRECT\n'
                '[Host]\n'
                '[URL Rewrite]\n'
                '[Header Rewrite]\n'
                '[MITM]\nhostname = g.cn, api.abema.io\nca-p12 = test\nca-passphrase = test\n'
                '[Script]\ntask = type=cron,cronexp=0 0 * * *,script-path=https://example.test/a.js\n')
            with patch.object(generate, 'ROOT', root):
                generate.import_surge(source)
            public = generate.sections(root / 'surge/Surge.conf')
            self.assertEqual(public['General'], ['dns-server = 223.5.5.5'])
            self.assertEqual(public['Proxy'], [])
            self.assertEqual(public['Script'], [])
            parsed = generate.groups(public['Proxy Group'])
            self.assertNotIn('policy-path', parsed['机场合集'][2])
            self.assertEqual(parsed['机场合集'][2]['include-all-proxies'], '1')
            self.assertEqual(parsed['账号合集'][2]['include-other-group'], '机场合集')
            self.assertNotIn('policy-regex-filter', parsed['AI全解锁'][2])
            self.assertEqual(parsed['AI全解锁'][2]['include-other-group'], generate.PUBLIC_AI_REGIONS)
            self.assertEqual(generate.mapping(public['MITM']), {'hostname': 'g.cn, api.abema.io'})


class NonSurgeNativeAdaptationTests(unittest.TestCase):
    def test_semantic_filters_handle_transit_names_ai_tags_and_exclusions(self):
        ai_inc, ai_exc = generate.group_filter_spec('AI全解锁')
        ai_rx = re.compile(generate.combine_regex(ai_inc, ai_exc))
        # Should match JP/US/EU, transit-prefixed JP, and non-HK residential/AI-tagged nodes.
        for name in [
            '🇯🇵 JP-01 飞鸟云',
            '广港IEPL 日本 01',
            '🇺🇸 US-26 Enzonic [GPT|Gemini|Claude]',
            '🇬🇧 Britain 01',
            '🇪🇺 EU-01 Enzonic',
            '🇸🇬 SG-02 家宽',
        ]:
            self.assertRegex(name, ai_rx)
        # Should reject HK (even with residential tag), Taiwan/Dubai (contains 'ai'), CN/MO/RU, ikuuu, junk.
        for name in [
            '🇭🇰 HK-01 良心云',
            '港01 家宽',
            '🇹🇼 Taiwan 01',
            '🇦🇪 Dubai 01',
            '🇸🇬 SG-01 飞鸟云',
            '🇯🇵 JP-19 ikuuu',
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


class RuleSnapshotTests(unittest.TestCase):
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
