"""Keep upstream Pro_cn verbatim except rules/providers and requested IPv6 and proxy-group edits."""
import copy
import hashlib
import re
import subprocess
import yaml


def fetch_template(download):
    commit = subprocess.check_output(['git', 'ls-remote', '--exit-code',
        'https://github.com/666OS/YYDS.git', 'refs/heads/main'], text=True, timeout=60).split()[0]
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Invalid Pro_cn commit')
    base = f'https://raw.githubusercontent.com/666OS/YYDS/{commit}/'
    text = download(base + 'mihomo/config/cn/Pro_cn.yaml').decode('utf-8-sig')
    license_text = download(base + 'LICENSE.txt')
    return text, license_text, {'repository': '666OS/YYDS', 'commit': commit,
        'url': base + 'mihomo/config/cn/Pro_cn.yaml',
        'sha256': hashlib.sha256(text.encode()).hexdigest(),
        'changes': ['remove 广告拦截 group', 'rules', 'rule-providers', 'ipv6=false', 'dns.ipv6=false', '故障转移.proxies=香港,台湾,日本,狮城,韩国,美国']}


def render_template(text, generated):
    original = yaml.safe_load(text)
    # Keep all original non-routing bytes, including comments, anchors and icons.
    prefix, separator, _ = text.partition('# 规则路由')
    if not separator:
        raise ValueError('Pro_cn rules boundary changed; manual review required')
    prefix = re.sub(r'(?m)^(\s*ipv6:)\s*(?:true|false)\s*$', r'\1 false', prefix)
    prefix = re.sub(r'(?m)^[ \t]*-[ \t]*\{[ \t]*name:[ \t]*广告拦截[ \t]*,[^\n]*\}[ \t]*(?:#[^\n]*)?\n', '', prefix)
    order = ['香港策略', '台湾策略', '日本策略', '狮城策略', '韩国策略', '美国策略']
    groups = [g for g in original['proxy-groups'] if g['name'] == '故障转移']
    if len(groups) != 1 or groups[0].get('type') != 'fallback':
        raise ValueError('Expected exactly one 故障转移 fallback group')
    if sorted(groups[0].get('proxies', [])) != sorted(order):
        raise ValueError('Unexpected 故障转移 members; manual review required')
    prefix, count = re.subn(
        r'(?m)^(\s*-\s*\{\s*name:\s*故障转移\s*,[^\n]*?\bproxies:\s*)\[[^\]\n]*\]',
        lambda match: match[1] + '[' + ', '.join(order) + ']', prefix)
    if count != 1:
        raise ValueError('Pro_cn fallback layout changed; manual review required')
    rules = [rule.replace(',国内媒体', ',国内流量') for rule in generated['rules']]
    providers = copy.deepcopy(generated['rule-providers'])
    rendered = prefix + '# 规则路由：仅规则来源改为自建仓库；IPv6 默认关闭以兼容当前网络\n'
    rendered += yaml.safe_dump({'rules': rules, 'rule-providers': providers},
                               allow_unicode=True, sort_keys=False)
    parsed = yaml.safe_load(rendered)
    expected = copy.deepcopy(original)
    expected['proxy-groups'] = [g for g in expected['proxy-groups'] if g['name'] != '广告拦截']
    expected['ipv6'] = False
    expected['dns']['ipv6'] = False
    next(g for g in expected['proxy-groups'] if g['name'] == '故障转移')['proxies'] = order
    expected['rules'] = rules
    expected['rule-providers'] = providers
    if parsed != expected:
        raise ValueError('Unexpected change outside permitted routing and proxy-group edits')
    groups = {g['name'] for g in parsed['proxy-groups']} | {'DIRECT', 'REJECT', 'REJECT-DROP'}
    for rule in rules:
        target = rule.split(',')[-2] if rule.endswith(',no-resolve') else rule.split(',')[-1]
        if target not in groups:
            raise ValueError('Unknown original Pro_cn policy: ' + target)
    return rendered
