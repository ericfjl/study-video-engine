# -*- coding: utf-8 -*-
"""english 学科 adapter：解释 content.items[].extra 并做学科专属校验。

引擎不解释 extra 语义，这是学科的领地（见 references/extension.md）。
v0.1.0 只做校验，不做数据变换；IPA 补全由引擎 fill_ipa.py 承担。
"""
import re

IPA_HINT = re.compile(r'^/[^/]+/$')


def validate(content):
    """返回警告列表（不阻断渲染）；硬错误抛 ValueError。"""
    warnings = []
    for i, it in enumerate(content.get('items', [])):
        main = it.get('main', '')
        if not re.search(r'[A-Za-z]', main):
            warnings.append(f'items[{i}].main 不含拉丁字母: {main!r}')
        hint = it.get('hint', '')
        if hint and not IPA_HINT.match(hint):
            warnings.append(f'items[{i}].hint 不像 IPA（应形如 /kʌm/）: {hint!r}')
        extra = it.get('extra', {})
        if 'ipa_source' in extra:
            warnings.append(f'items[{i}].extra.ipa_source 未使用，请走 fill_ipa.py')
    return warnings


def prepare(content):
    """v0.1.0 不改写内容；预留给学科专属预处理。"""
    return content
