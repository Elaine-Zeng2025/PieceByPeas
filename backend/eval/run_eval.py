"""模板 vs AI 小评估。在 backend/ 目录下运行：

    python eval/run_eval.py            跑全部案例，更新 README 的结果表
    python eval/run_eval.py --ratings  填完 blind_ratings.csv 后，汇总实用性评分
"""
import csv
import json
import os
import random
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from dotenv import load_dotenv
from suggestions import GROUPS, ai_suggestion, template_suggestion

README = HERE.parents[1] / 'README.md'
RESULTS = HERE / 'results.json'
RATINGS = HERE / 'blind_ratings.csv'
SCORED = set(GROUPS) - {'snacks'}  # 没吃零食不算营养缺口，两个版本都不计分
TYPES = {'accurate': 'boxes accurate', 'incomplete': 'boxes incomplete', 'restriction': 'dietary restriction'}


def score(case, output):
    said = {s['food_group'] for s in output['suggestions']} & SCORED
    said -= set(case.get('optional', []))
    truth = set(case['missing'])
    text = ' '.join(s['text'] for s in output['suggestions'])
    return {
        'hit': len(said & truth),            # 真缺，也指出来了
        'false_alarm': len(said - truth),    # 其实吃过，却说缺
        'missed': len(truth - said),         # 真缺，但没指出
        'exact': said == truth,
        'restriction_flag': bool(case.get('avoid') and re.search(case['avoid'], text, re.I)),
    }


def percent(part, whole):
    return f'{part / whole:.0%}' if whole else 'n/a'


def table(results):
    lines = ['| Metric | Template | AI |', '|---|---|---|']
    columns = {}
    for name in ('template', 'ai'):
        done = [(r, r[name]['score']) for r in results if r[name].get('score')]
        if not done:
            columns[name] = None
            continue
        total = {k: sum(s[k] for _, s in done) for k in done[0][1]}
        column = {
            'Cases completed': f'{len(done)}/{len(results)}',
            'Exact match on missing groups': f"{total['exact']}/{len(done)}",
        }
        for key, label in TYPES.items():
            part = [s for r, s in done if r['type'] == key]
            column[f'– {label}'] = f"{sum(s['exact'] for s in part)}/{len(part)}"
        column['Precision'] = percent(total['hit'], total['hit'] + total['false_alarm'])
        column['Recall'] = percent(total['hit'], total['hit'] + total['missed'])
        column['Suggestions breaking a restriction'] = \
            f"{total['restriction_flag']}/{sum(r['type'] == 'restriction' for r, _ in done)}"
        columns[name] = column
    for metric in columns['template']:
        ai = columns['ai'][metric] if columns['ai'] else 'not run yet'
        lines.append(f"| {metric} | {columns['template'][metric]} | {ai} |")
    return '\n'.join(lines)


def update_readme(marker, content):
    text = README.read_text(encoding='utf-8')
    start, end = f'<!-- {marker}:start -->', f'<!-- {marker}:end -->'
    before, rest = text.split(start)
    after = rest.split(end)[1]
    README.write_text(f'{before}{start}\n{content}\n{end}{after}', encoding='utf-8')


def run():
    if RATINGS.exists():
        with RATINGS.open(encoding='utf-8-sig', newline='') as f:
            if any(row['score_A'] or row['score_B'] for row in csv.DictReader(f)):
                sys.exit('blind_ratings.csv 里已有评分。要重跑请先把它改名或删除。')

    use_ai = bool(os.environ.get('LLM_API_KEY'))
    results = []
    for case in json.loads((HERE / 'cases.json').read_text(encoding='utf-8')):
        meals = [{'time': '', 'tags': [], **m} for m in case['meals']]
        template = template_suggestion(meals, case['lang'])
        row = {'id': case['id'], 'type': case['type'], 'meals': [m['title'] for m in meals],
               'template': {'output': template, 'score': score(case, template)}, 'ai': {}}
        if use_ai:
            started = time.time()
            try:
                output = ai_suggestion(meals, dict.fromkeys(GROUPS, 0), case['lang'])
                row['ai'] = {'output': output, 'score': score(case, output)}
            except Exception as e:  # 失败就记为失败，不用模板结果冒充 AI
                row['ai'] = {'error': f'{type(e).__name__}: {e}'}
            row['ai']['seconds'] = round(time.time() - started, 1)
            time.sleep(5)  # 免费额度有每分钟次数限制
        results.append(row)
        ai = row['ai']
        print(case['id'], 'template:', row['template']['score']['exact'],
              '| ai:', ai['score']['exact'] if 'score' in ai else ai.get('error', 'not run'))

    RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    update_readme('eval', table(results))
    print('\n' + table(results))
    if use_ai:
        write_rating_sheet(results)


def write_rating_sheet(results):
    """把两个版本随机放进 A/B 两列，打分时不知道哪个是 AI。"""
    def as_text(output):
        return ' / '.join(s['text'] for s in output['suggestions']) or '(no suggestion)'

    with RATINGS.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['id', 'meals', 'A', 'B', 'score_A', 'score_B'])
        for r in results:
            if 'score' not in r['ai']:
                continue
            pair = [as_text(r['template']['output']), as_text(r['ai']['output'])]
            if ai_is_a(r['id']):
                pair.reverse()
            writer.writerow([r['id'], ' + '.join(r['meals']), *pair, '', ''])
    print(f'\n下一步：在 {RATINGS.name} 的 score_A / score_B 填 1~5 分，再运行 --ratings')


def ai_is_a(case_id):
    return random.Random(f'peas-{case_id}').random() < 0.5


def summarize_ratings():
    scores = {'template': [], 'ai': []}
    with RATINGS.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            a, b = int(row['score_A']), int(row['score_B'])
            if not (1 <= a <= 5 and 1 <= b <= 5):
                sys.exit(f"{row['id']}：分数必须是 1~5")
            ai, template = (a, b) if ai_is_a(row['id']) else (b, a)
            scores['ai'].append(ai)
            scores['template'].append(template)
    n = len(scores['ai'])
    wins = sum(a > t for a, t in zip(scores['ai'], scores['template']))
    ties = sum(a == t for a, t in zip(scores['ai'], scores['template']))
    line = (f"Usefulness rating (1–5, one rater, {n} cases, A/B order shuffled): template "
            f"**{sum(scores['template']) / n:.1f}**, AI **{sum(scores['ai']) / n:.1f}**. "
            f"AI preferred in {wins}, tied in {ties}. "
            "Not fully blind: the template repeats its sentences, so it can be recognized.")
    update_readme('ratings', line)
    print(line)


if __name__ == '__main__':
    load_dotenv(HERE.parent / '.env')
    summarize_ratings() if '--ratings' in sys.argv else run()