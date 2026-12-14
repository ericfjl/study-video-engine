#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一致性测试套件：把「标准」变成可执行断言，而不是一份 README。

基座自检：
    python conformance/run.py
第三方学科包自证兼容（构建后）：
    python conformance/run.py --subject ../dist/study-video-english

断言分四组：契约与校验器 / 拒绝清单（默认关装饰等）/ 经验参数溯源 /
产物与自包含。任何一条挂，都说明「可复现 + 可依赖」的承诺不成立。
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))

import adapter  # noqa: E402
import contract  # noqa: E402
import jsonschema_lite  # noqa: E402
import manifest as manifest_mod  # noqa: E402
import recall  # noqa: E402
import timeline  # noqa: E402

RESULTS = []


def check(name, fn):
    try:
        detail = fn()
        RESULTS.append((True, name, detail or ''))
    except Exception as e:  # noqa: BLE001
        RESULTS.append((False, name, f'{type(e).__name__}: {e}'))


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)
    return msg


def read(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def text(path):
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


# ---------------------------------------------------------------- 契约与校验器
def schemas_present():
    for name in contract.SCHEMAS.values():
        p = os.path.join(ROOT, 'schemas', name)
        expect(os.path.isfile(p), f'缺 {p}')
        read(p)
    return f'{len(contract.SCHEMAS)} 个 schema 可解析'


def lite_validator_self_test():
    s = {'type': 'object', 'required': ['a'],
         'properties': {'a': {'const': 1}, 'b': {'type': 'string', 'maxLength': 3}},
         'additionalProperties': False}
    expect(jsonschema_lite.validate({'a': 1}, s) == [], '正例应通过')
    expect(jsonschema_lite.validate({'a': 2, 'b': 'toolong', 'c': 1}, s),
           '负例应被拦下（const/type/maxLength/additionalProperties）')
    return 'const / type / maxLength / required / additionalProperties 均生效'


def golden_contract():
    case = read(os.path.join(ROOT, 'conformance', 'cases', 'expected.json'))
    rel = lambda p: os.path.join(ROOT, p)  # noqa: E731
    docs = contract.load_contract(rel(case['inputs']['content']),
                                  rel(case['inputs']['lesson']),
                                  rel(case['inputs']['profile']))
    contract.fill_defaults(docs['lesson'], docs['profile'])
    exp = case['expected']
    expect(len(docs['content']['items']) == exp['items'], 'items 数不符')
    t = docs['lesson']['teaching']
    p = docs['profile']
    expect(t['mode'] == exp['mode'], 'mode 不符')
    expect(t['review_schedule'] == exp['review_schedule'], 'review_schedule 不符')
    expect(p['voice']['main']['voice'] == exp['voice.main.voice'], '主项音色不符')
    expect(p['voice']['main']['tempo'] == exp['voice.main.tempo'], '主项 tempo 不符')
    expect(p['voice']['meaning']['tempo'] == exp['voice.meaning.tempo'], '释义 tempo 不符')
    expect(p['timing']['mode'] == exp['timing.mode'], 'timing.mode 不符')
    expect(p['timing']['gap'] == exp['timing.gap'], 'gap 不符')
    expect(p['loudness']['mux_gain'] == exp['loudness.mux_gain'], 'mux_gain 不符')
    expect(p['theme']['particles'] == exp['theme.particles'], 'particles 不符')
    expect(p['theme']['progress'] == exp['theme.progress'], 'progress 不符')
    return f'golden {case["case"]} 全字段吻合'


def schemas_reject_bad_docs():
    s = os.path.join(ROOT, 'schemas', 'content.schema.json')
    bad = {'contract': 2, 'subject': 'english', 'title': 'x', 'items': [{'main': 'a'}]}
    expect(jsonschema_lite.validate(bad, read(s)), 'contract=2 应被 const 拦下')
    bad2 = {'contract': 1, 'subject': 'English', 'title': 'x', 'items': [{'main': 'a'}]}
    expect(jsonschema_lite.validate(bad2, read(s)), 'subject 大写应被 pattern 拦下')
    return 'schema 能拦下错误契约版本与非法标识'


# ---------------------------------------------------------------- 拒绝清单
def all_profiles_clean():
    d = os.path.join(ROOT, 'profiles')
    names = sorted(f for f in os.listdir(d) if f.endswith('.json'))
    expect(names, '没有 profile')
    for n in names:
        p = read(os.path.join(d, n))
        errs = contract.validate_doc('profile', p)
        expect(not errs, f'{n} 不符合 profile schema: {errs}')
        expect(p['theme']['particles'] == 0, f'{n}: particles 必须为 0')
        expect(p['theme']['progress'] is False, f'{n}: progress 必须为 false')
        expect(p.get('usage', {}).get('enabled', False) is False,
               f'{n}: 反馈采集默认必须关')
    return f'{len(names)} 个 profile 均关装饰、关采集'


def engine_defaults_clean():
    src = text(os.path.join(ROOT, 'engine', 'make_study_video.py'))
    m = re.search(r'def make_particles\(seed=7,\s*n=(\d+)\)', src)
    expect(m, '找不到 make_particles 默认参数')
    expect(int(m.group(1)) == 0, f'引擎默认粒子数 {m.group(1)}，应为 0')
    theme = read(os.path.join(ROOT, 'assets', 'theme_default.json'))
    expect(theme['particles'] == 0 and theme['progress'] is False,
           'assets/theme_default.json 仍有装饰')
    return '引擎代码与主题默认值均为 particles=0 / progress=false'


def no_runtime_dependency():
    src = text(os.path.join(ROOT, 'scripts', 'render.py'))
    expect('skills/study-video-engine' not in src, 'render.py 出现基座路径依赖')
    expect('check_base' not in src, 'render.py 仍有运行时基座自检')
    sk = read(os.path.join(ROOT, 'skills.json'))
    expect('dependencies' not in sk and 'requires' not in sk,
           'skills.json 仍声明运行时依赖字段')
    return '无运行时依赖；skills.json 仅作构建清单'


def adr_complete():
    d = os.path.join(ROOT, 'docs', 'decisions')
    files = sorted(f for f in os.listdir(d) if f.endswith('.md'))
    expect(len(files) >= 6, f'ADR 少于 6 条（{len(files)}）')
    for f in files:
        t = text(os.path.join(d, f))
        for kw in ('决策', '理由', '检查'):
            expect(kw in t, f'{f} 缺「{kw}」段')
    return f'{len(files)} 条 ADR 结构完整'


# ---------------------------------------------------------------- 经验参数溯源
def provenance_recorded():
    p = read(os.path.join(ROOT, 'profiles', 'english.json'))
    expect(p.get('derived_from'), 'english profile 缺 derived_from')
    prov = p.get('extra', {}).get('parameter_provenance', {})
    for k in ('voice.main.voice', 'voice.main.eq', 'timing.mode', 'loudness'):
        expect(k in prov, f'缺参数来源说明: {k}')
    return f'{len(prov)} 项黄金参数均有来源轮次'


def loudness_chain_complete():
    for name in ('general', 'english'):
        l = read(os.path.join(ROOT, 'profiles', f'{name}.json'))['loudness']
        expect(l['boost_db'] > 0, f'{name}: 缺 boost 步（两步链会低 1.8dB）')
        expect(0 < l['boost_limit'] < 1, f'{name}: boost-limit 异常')
        expect(l['mux_gain'] < 0, f'{name}: mux 未留 AAC 峰值余量')
        expect(l['target_lufs'] == -11.0, f'{name}: loudnorm 目标偏离实战值')
    return 'general/english 两步响度链齐备'


def shuffle_requires_seed():
    s = os.path.join(ROOT, 'schemas', 'lesson.schema.json')
    plan = {'contract': 1, 'teaching': {'mode': 'highlight', 'order': 'shuffle'}}
    contract.fill_defaults(plan, {'voice': {'main': {'voice': 'x'}, 'meaning': {'voice': 'y'}},
                                  'timing': {}, 'loudness': {}, 'theme': {}})
    try:
        adapter.order_items([{'main': 'a'}, {'main': 'b'}], plan['teaching'])
    except ValueError:
        return 'shuffle 无 seed 被正确拒绝（不可复现即报错）'
    raise AssertionError('shuffle 无 seed 竟被允许，会破坏可复现性')


def adapter_roundtrip():
    case = read(os.path.join(ROOT, 'conformance', 'cases', 'expected.json'))
    c = read(os.path.join(ROOT, case['inputs']['content']))
    l = read(os.path.join(ROOT, case['inputs']['lesson']))
    contract.fill_defaults(l, {'voice': {'main': {'voice': 'x'}, 'meaning': {'voice': 'y'}},
                               'timing': {}, 'loudness': {}, 'theme': {}})
    out = os.path.join(ROOT, 'conformance', 'cases', '_tmp_roundtrip.tsv')
    n = adapter.to_tsv(c, l['teaching'], out)
    sys.path.insert(0, os.path.join(ROOT, 'engine'))
    import make_study_video as msv
    cards = msv.load_cards(out)
    os.remove(out)
    expect(n == len(cards) == 10, 'to_tsv 与 load_cards 条数不一致')
    expect(cards[0]['main'] == 'come' and cards[-1]['main'] == 'sky', '首末条目错')
    return 'content → TSV → cards 往返一致（10 条）'


def plan_defaults():
    l = read(os.path.join(ROOT, 'assets', 'example_lesson.json'))
    contract.fill_defaults(l, {'voice': {'main': {'voice': 'x'}, 'meaning': {'voice': 'y'}},
                               'timing': {}, 'loudness': {}, 'theme': {}})
    plan = timeline.build_plan(l, 10)
    expect(plan['scenes'] == ['intro', 'list_highlight', 'outro'], '默认场景序列不符')
    expect(plan['review_schedule'] == [1, 2, 4, 7, 14, 30], '复习排期不符')
    expect(not plan['unimplemented_scenes'], '默认序列含未实现场景')
    return '默认序列与复习排期符合教学设计'


# ---------------------------------------------------------------- v0.2.0 教学编排
def _recall_docs():
    c = read(os.path.join(ROOT, 'assets', 'example_content.json'))
    l = read(os.path.join(ROOT, 'assets', 'example_lesson_recall.json'))
    p = read(os.path.join(ROOT, 'profiles', 'english.json'))
    contract.fill_defaults(l, p)
    return c, l, p


def recall_scene_implemented():
    _, l, _ = _recall_docs()
    plan = timeline.build_plan(l, 10)
    expect('recall' in timeline.IMPLEMENTED, 'recall 仍被列为未实现原语')
    expect(plan['recall_active'], 'mixed 模式未激活 recall 段')
    expect(not plan['unimplemented_scenes'], f'仍有未实现场景 {plan["unimplemented_scenes"]}')
    expect(plan['scenes'] == ['intro', 'list_highlight', 'recall', 'outro'],
           'mixed 默认序列不符')
    expect(plan['review_days'] == 6, '复习日计数不符')
    return 'recall 原语已实现，mixed 序列无缺口'


def recall_three_phase_plan():
    c, l, p = _recall_docs()
    plan = recall.build_recall_plan(c, l['teaching'], p)
    expect(plan['contract'] == contract.CONTRACT, 'recall_plan 契约版本不符')
    expect(plan['items'] == 10 and len(plan['units']) == 10, '单元数不符')
    expect(plan['hint_policy'] == 'meaning', '提示策略不符')
    think_total = 0.0
    for u in plan['units']:
        types = [ph['type'] for ph in u['phases']]
        expect(types == list(recall.PHASES), f"第 {u['index']} 条三段式顺序错: {types}")
        think = u['phases'][1]
        expect(think['duration'] == l['teaching']['recall']['prompt_seconds'],
               '回想停顿时长未取契约值')
        expect(u['prompt_display'] != u['main'], '提示泄露了答案 main')
        # 停顿段必须静音：不得有任何 cue 起点落在 think 区间
        bad = [q['key'] for q in plan['cues']
               if think['at'] <= q['at'] < think['at'] + think['duration']]
        expect(not bad, f'回想段不是静音，落入 cue: {bad}')
        expect(u['phases'][0]['at'] < think['at'] < u['phases'][2]['at'],
               '三段时间戳不递进')
        think_total += think['duration']
    expect(abs(think_total - 25.0) < 1e-6, '总回想时长不符')
    keys = {q['key'] for q in plan['cues']}
    expect('0:prompt' in keys and '0:main' in keys and '0:meaning' in keys,
           '提示 / 主项 / 释义语音缺项')
    expect(len(plan['cues']) == 30, 'cue 数应为 10 条 × 3 段')
    return f'{plan["items"]} 个三段式单元 · {len(plan["cues"])} cue · 停顿合计 {think_total:g}s'


def recall_no_answer_leak_in_prompt():
    """hint_policy=first_letter / none 时提示更不能出现完整 main。"""
    c, l, p = _recall_docs()
    for policy in ('none', 'first_letter', 'meaning'):
        t = json.loads(json.dumps(l['teaching']))
        t['recall']['hint_policy'] = policy
        plan = recall.build_recall_plan(c, t, p)
        for u in plan['units']:
            expect(u['main'] not in u['prompt_display'],
                   f'{policy}: 提示含完整答案 {u["main"]}')
        if policy == 'none':
            expect(all(not u['prompt_read'] for u in plan['units']),
                   'none 策略不应朗读提示')
        if policy == 'first_letter':
            expect(plan['units'][0]['prompt_display'].startswith('c'),
                   '首字母线索不符')
            expect(all(not u['prompt_read'] for u in plan['units']),
                   '首字母线索不应朗读（会泄露读音）')
    return '3 种提示策略均不泄露答案'


def review_schedule_deterministic():
    c, l, _ = _recall_docs()
    order = adapter.order_indices(c['items'], l['teaching'])
    s = recall.build_review_schedule(c, l['teaching'], order)
    s2 = recall.build_review_schedule(c, l['teaching'], order)
    expect(s == s2, '同输入两次排期不一致（破坏可复现）')
    expect(s['schedule_days'] == l['teaching']['review_schedule'], '排期天数未取契约值')
    expect(s['total_items'] == 10, '条目总数不符')
    counts = [d['item_count'] for d in s['days']]
    expect(counts == sorted(counts), '复习覆盖量未随天数递增')
    expect(s['days'][-1]['item_count'] == 10, '最后复习日未覆盖全部条目')
    expect(sorted(s['days'][-1]['item_indices']) == list(range(10)), '末日索引不全')
    expect('不上传' in s['privacy'], '缺隐私边界声明')
    return f'{len(s["days"])} 个复习日 · 覆盖 {counts} · 确定性成立'


def order_shared_across_outputs():
    """跟读片 / 回忆片 / 复习排期必须共用同一编排顺序。"""
    c, l, _ = _recall_docs()
    t = json.loads(json.dumps(l['teaching']))
    t['order'] = 'shuffle'
    t['seed'] = 42
    idx = adapter.order_indices(c['items'], t)
    items = adapter.order_items(c['items'], t)
    expect([x['main'] for x in items] == [c['items'][i]['main'] for i in idx],
           'order_indices 与 order_items 不一致')
    plan = recall.build_recall_plan(c, t, read(os.path.join(ROOT, 'profiles', 'english.json')), idx)
    expect([u['main'] for u in plan['units']] == [c['items'][i]['main'] for i in idx],
           'recall 单元顺序未沿用教学编排')
    s = recall.build_review_schedule(c, t, idx)
    expect(s['order'] == idx, '复习排期顺序未沿用教学编排')
    return f'shuffle(seed=42) 三处顺序一致: {idx}'


def recall_no_decorations():
    src = text(os.path.join(ROOT, 'engine', 'recall_render.py'))
    expect('make_particles' not in src, 'recall 渲染调用了粒子背景')
    expect('soft_bgm' not in src, 'recall 渲染加入了无关 BGM')
    expect('progress' not in src, 'recall 渲染引入进度条')
    c, l, p = _recall_docs()
    plan = recall.build_recall_plan(c, l['teaching'], p)
    expect(plan['decorations'] == {'particles': 0, 'progress': False},
           'recall_plan 装饰开关不符')
    return 'recall 遵守一致性原则：无粒子 / 无进度条 / 无 BGM'


def manifest_teaching_outputs():
    """新增可选字段不升 contract，但必须被 manifest schema 允许且稳定。"""
    c, l, p = _recall_docs()
    docs = {'content': c, 'lesson': l, 'profile': p,
            'paths': {'content': os.path.join(ROOT, 'assets', 'example_content.json'),
                      'lesson': os.path.join(ROOT, 'assets', 'example_lesson_recall.json'),
                      'profile': os.path.join(ROOT, 'profiles', 'english.json')}}
    plan = timeline.build_plan(l, 10)
    to = {'recall_plan_sha256': 'a' * 64, 'review_schedule_sha256': 'b' * 64,
          'units': 10, 'cues': 30, 'think_seconds': 2.5,
          'hint_policy': 'meaning', 'review_days': [1, 2, 4, 7, 14, 30],
          'outputs': ['recall.mp4']}
    mf = manifest_mod.build('engine-v0.2.0', os.path.join(ROOT, 'engine'),
                            docs, plan, '/nonexistent/recall.mp4', teaching_outputs=to)
    errs = contract.validate_doc('manifest', mf)
    expect(not errs, f'teaching_outputs 不被 manifest schema 接受: {errs}')
    expect(mf['teaching_outputs'] == to, 'teaching_outputs 写入失真')
    expect(mf['contract'] == 1, '新增可选字段不应升 contract')
    return 'manifest 接受 teaching_outputs 且 contract 仍为 1'


# ---------------------------------------------------------------- 产物与自包含
def manifest_shape():
    case = read(os.path.join(ROOT, 'conformance', 'cases', 'expected.json'))
    rel = lambda p: os.path.join(ROOT, p)  # noqa: E731
    docs = contract.load_contract(rel(case['inputs']['content']),
                                  rel(case['inputs']['lesson']),
                                  rel(case['inputs']['profile']))
    contract.fill_defaults(docs['lesson'], docs['profile'])
    plan = timeline.build_plan(docs['lesson'], 10)
    mf = manifest_mod.build('engine-v0.1.0', os.path.join(ROOT, 'engine'),
                            docs, plan, '/nonexistent/final.mp4')
    errs = contract.validate_doc('manifest', mf)
    expect(not errs, f'manifest 不符合 schema: {errs}')
    expect(mf['inputs']['content'] == manifest_mod.sha256_file(rel(case['inputs']['content'])),
           '输入哈希不稳')
    again = manifest_mod.build('engine-v0.1.0', os.path.join(ROOT, 'engine'),
                               docs, plan, '/nonexistent/final.mp4')
    expect(again['inputs'] == mf['inputs'] and again['resolved'] == mf['resolved'],
           '同输入两次构建 manifest 不一致')
    return 'manifest 形状合法且同输入稳定'


def engine_self_contained(engine_dir):
    required = ('av_utils.py', 'make_study_video.py', 'make_study_v2.py',
                'check_env.py', 'contract.py', 'adapter.py', 'timeline.py',
                'manifest.py', 'jsonschema_lite.py', 'recall.py', 'recall_render.py')
    missing = [f for f in required if not os.path.isfile(os.path.join(engine_dir, f))]
    expect(not missing, f'engine/ 缺文件: {missing}')
    return f'{len(required)} 个引擎文件齐备'


def subject_compat(subject_dir):
    """第三方/构建产物自证兼容：engine 哈希一致 + profile 合法 + 包名一致。"""
    eng = os.path.join(subject_dir, 'engine')
    expect(os.path.isdir(eng), f'{subject_dir} 无 engine/，不是自包含包')
    engine_self_contained(eng)
    base_hash = manifest_mod.sha256_dir(os.path.join(ROOT, 'engine'))
    got_hash = manifest_mod.sha256_dir(eng)
    expect(base_hash == got_hash, '包内 engine 与基座哈希不一致，需 build.py --all 重建')
    name = os.path.basename(os.path.normpath(subject_dir))
    skill = text(os.path.join(subject_dir, 'SKILL.md'))
    m = re.search(r'^name:\s*(\S+)', skill, re.M)
    expect(m and m.group(1) == name, f'SKILL.md name 与目录名不一致（{name}）')
    pf = os.path.join(subject_dir, 'profiles')
    for f in (x for x in os.listdir(pf) if x.endswith('.json')):
        errs = contract.validate_doc('profile', read(os.path.join(pf, f)))
        expect(not errs, f'{f} 不合规: {errs}')
    return f'{name}: engine 哈希一致、包名对齐、profile 合法'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--subject', default='', help='要自证兼容的学科包目录')
    args = ap.parse_args()

    check('schema 齐备可解析', schemas_present)
    check('零依赖校验器自检', lite_validator_self_test)
    check('schema 能拦下错误契约', schemas_reject_bad_docs)
    check('golden 契约全字段吻合', golden_contract)
    check('所有 profile 关装饰 / 关采集', all_profiles_clean)
    check('引擎代码与主题默认值关装饰', engine_defaults_clean)
    check('无运行时依赖', no_runtime_dependency)
    check('ADR 拒绝清单完整', adr_complete)
    check('黄金参数可溯源', provenance_recorded)
    check('两步响度链齐备', loudness_chain_complete)
    check('shuffle 必须有 seed', shuffle_requires_seed)
    check('content → TSV → cards 往返', adapter_roundtrip)
    check('教学计划默认值', plan_defaults)
    check('recall 原语已实现', recall_scene_implemented)
    check('三段式时间轴与静音回想', recall_three_phase_plan)
    check('提示不泄露答案', recall_no_answer_leak_in_prompt)
    check('复习排期确定性', review_schedule_deterministic)
    check('三处产物共用编排顺序', order_shared_across_outputs)
    check('recall 遵守一致性原则', recall_no_decorations)
    check('manifest 接受教学产物指纹', manifest_teaching_outputs)
    check('manifest 形状与确定性', manifest_shape)
    check('基座 engine 自包含', lambda: engine_self_contained(os.path.join(ROOT, 'engine')))
    if args.subject:
        check(f'学科包兼容: {args.subject}', lambda: subject_compat(os.path.abspath(args.subject)))

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    for ok, name, detail in RESULTS:
        print(f'[{"PASS" if ok else "FAIL"}] {name}' + (f' — {detail}' if detail and ok else ''))
        if not ok:
            print(f'        {detail}')
    print(f'\n{passed} passed, {failed} failed  (contract {contract.CONTRACT})')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
