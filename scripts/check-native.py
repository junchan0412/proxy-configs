#!/usr/bin/env python3
import argparse
import json
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def check_group_members(groups, samples):
    expected = {
        '账号-日本': {1, 2, 3, 9},
        '账号-美国': {6},
        '账号出口': {1, 2, 3, 6, 9},
        '日本': {0, 1, 2, 3, 4, 5, 9},
        'AI候选': {0, 1, 2, 3, 5, 6, 9},
    }
    for name, indices in expected.items():
        actual = set(groups[name]['all']).intersection(samples)
        wanted = {samples[i] for i in indices}
        if actual != wanted:
            raise AssertionError(f'{name}: missing {wanted - actual}, unexpected {actual - wanted}')
    print(f'{len(expected)} native group filters checked with {len(samples)} sample nodes')


root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser()
parser.add_argument('core')
parser.add_argument('--geodata-dir', type=Path, help='Use local Country.mmdb and ASN.mmdb databases')
args = parser.parse_args()
with tempfile.TemporaryDirectory(prefix='proxy-configs-') as directory:
    work = Path(directory)
    if args.geodata_dir:
        for name in ('Country.mmdb', 'ASN.mmdb'):
            shutil.copyfile(args.geodata_dir / name, work / name)
    config = json.loads(subprocess.run(
        ['ruby', '-ryaml', '-rjson', '-e', 'puts YAML.load_file(ARGV[0]).to_json', str(root / 'mihomo/mihomo.yaml')],
        capture_output=True, text=True, check=True).stdout)
    for name, provider in config['rule-providers'].items():
        path = work / (name + '.list')
        shutil.copyfile(root / 'rules/mihomo' / (name + '.list'), path)
        provider['type'] = 'file'
        provider['path'] = str(path)
        provider.pop('url')
    (work / 'config.json').write_text(json.dumps(config, ensure_ascii=False))
    subprocess.run([args.core, '-t', '-d', str(work), '-f', str(work / 'config.json')], check=True)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    config['tun']['enable'] = False
    config['mixed-port'] = 0
    # Exercise real regex matching without contacting a subscription or a proxy.
    samples = ['JP-01', 'JP-02 [GPT]', '[cLaude] 日本', '日本 Gemini', '香港 JP GPT',
               'JP GPTPlus', 'US-01 [Gemini]', 'JP GPT 到期', 'SG-01', '日本 [GPT|Gemini|Claude]']
    config['proxies'] = [dict(name=node, type='http', server='127.0.0.1', port=1) for node in samples]
    config['dns']['enable'] = False
    for group in config['proxy-groups']:
        if 'url' in group:
            group['url'] = 'http://127.0.0.1:1/test'
    config['external-controller'] = '127.0.0.1:' + str(port)
    expected = {name: len((work / (name + '.list')).read_text().splitlines())
                for name in config['rule-providers']}
    (work / 'config.json').write_text(json.dumps(config, ensure_ascii=False))
    core = subprocess.Popen([args.core, '-d', str(work), '-f', str(work / 'config.json')],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for attempt in range(80):
            if core.poll() is not None:
                raise RuntimeError(core.stdout.read())
            try:
                with urlopen('http://127.0.0.1:' + str(port) + '/providers/rules', timeout=1) as response:
                    providers = json.load(response)['providers'] or {}
                counts = {name: provider['ruleCount'] for name, provider in providers.items()}
                if set(counts) == set(expected) and all(counts.values()):
                    assert counts == expected, {name: (expected[name], counts[name])
                                                for name in expected if counts[name] != expected[name]}
                    with urlopen('http://127.0.0.1:' + str(port) + '/proxies', timeout=1) as response:
                        check_group_members(json.load(response)['proxies'], samples)
                    print(str(len(counts)) + ' native rule providers loaded completely')
                    break
            except URLError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError('Native rule providers did not finish loading')
    finally:
        core.terminate()
        output = core.communicate(timeout=5)[0]
        if core.returncode:
            print(output)
