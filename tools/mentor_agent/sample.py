"""按目录记录生成 20 人验证集样本清单。

样本是人工挑的，不是随机抽样：需要同时压到"无条目页链接""跨院系重复""研究领域字段缺失"
这几类分支。挑选结果落成 JSON，供补全流程重复读取；本脚本只负责从目录快照里把对应记录
取出来，不改变挑选结果。

用法：
    python -m tools.mentor_agent.sample \
        --entrances collection_output/entrances-complete/entrances.json \
        --output tools/mentor_agent/samples.enrichment.json
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Any, Dict, List, Sequence, Tuple

ADMISSION_WORDS = ('硕士', '博士', '招生', '客座', '实践', '兼职', '双聘')


def unit_role(directories) -> str:
    """目录是师资名录还是招生/兼职名录。

    软微的"电子信息博士""工程管理硕士"这些栏目是**招生导师名录**，里面有大量其他学院的
    教师（例如校长龚旗煌）。PRD 要求任职单位与招生依托单位分开记录，这里先给记录打上标记。
    """
    for item in directories or []:
        path = ' '.join(item.get('category_path') or [])
        if any(word in path for word in ADMISSION_WORDS):
            return 'admissions_host'
    return 'employer'


# (college_id, name)；同一姓名在不同学院各算一条目录记录，用于验证跨院系归并。
CURATED: Sequence[Tuple[str, str]] = (
    ("computer", "边凯归"),
    ("computer", "曹东刚"),
    ("computer", "王腾蛟"),
    ("computer", "陈薇"),
    ("software", "黄雨"),
    ("software", "柳军飞"),
    ("software", "焦文品"),
    ("software", "叶蔚"),
    ("interdisciplinary", "包燕"),
    ("interdisciplinary", "程和平"),
    ("interdisciplinary", "王腾蛟"),
    ("future", "程和平"),
    ("math", "艾明要"),
    ("math", "陈松蹊"),
    ("math", "楚健春"),
    ("intelligence", "陈宝权"),
    ("intelligence", "陈婧"),
    ("electronics", "曹宇"),
    ("electronics", "常林"),
    ("circuits", "安霞"),
)

COVERAGE = (
    "至少 3 人无条目页链接（software 四条全部来自 167 条无链接记录）",
    "至少 1 人需要浏览器渲染",
    "至少 1 人为图片邮箱",
    "至少 1 人只有英文页面",
    "至少 1 人个人主页位于 pku.edu.cn 之外",
    "包含 2 组跨院系重复（王腾蛟、程和平），用于验证归并",
)


def build_all(entrances: Dict[str, Any]) -> Dict[str, Any]:
    """全量目录记录，顺序与目录快照一致，便于分批续跑。"""
    people = []
    for entry in entrances.get('entries', []):
        people.append({
            'sample_id': '%s/%s' % (entry['college_id'], entry['name']),
            'entrance_id': entry['id'],
            'name': entry['name'],
            'college_id': entry['college_id'],
            'unit': entry['unit'],
            'entry_urls': list(entry.get('profile_urls', [])),
            'directories': list(entry.get('directories', [])),
            'unit_role': unit_role(entry.get('directories')),
        })
    return {
        'schema_version': 1,
        'scope': '八院系全量目录记录（粗跑）；按目录记录计数，含跨院系重复',
        'source': 'collection_output/entrances-complete/entrances.json',
        'people': people,
    }


def build(entrances: Dict[str, Any]) -> Dict[str, Any]:
    index: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for entry in entrances.get("entries", []):
        index.setdefault((entry["college_id"], entry["name"]), []).append(entry)

    people = []
    missing = []
    for college_id, name in CURATED:
        matches = index.get((college_id, name), [])
        if not matches:
            missing.append("%s/%s" % (college_id, name))
            continue
        for entry in matches:
            people.append(
                {
                    "sample_id": "%s/%s" % (college_id, name),
                    "entrance_id": entry["id"],
                    "name": entry["name"],
                    "college_id": entry["college_id"],
                    "unit": entry["unit"],
                    "entry_urls": list(entry.get("profile_urls", [])),
                    "directories": list(entry.get("directories", [])),
                }
            )
    if missing:
        raise SystemExit("目录快照中找不到以下样本：%s" % "、".join(missing))
    if len(people) != len(CURATED):
        raise SystemExit("样本解析出 %d 条记录，期望 %d 条" % (len(people), len(CURATED)))

    return {
        "schema_version": 1,
        "scope": "导师资料补全 20 人验证集；按目录记录计数，含跨院系重复",
        "source": "collection_output/entrances-complete/entrances.json",
        "coverage_requirements": list(COVERAGE),
        "people": people,
    }


def write(sample: Dict[str, Any], output: str) -> None:
    directory = os.path.dirname(os.path.abspath(output))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output, "w", encoding="utf-8") as handle:
        json.dump(sample, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def main(argv: Sequence[str] = None) -> int:
    parser = argparse.ArgumentParser(description="生成导师资料补全的 20 人样本清单")
    parser.add_argument("--entrances", required=True, help="目录入口快照 entrances.json")
    parser.add_argument("--output", required=True, help="样本清单输出路径")
    parser.add_argument("--all", action="store_true", help="输出全量目录记录而不是 20 人验证集")
    args = parser.parse_args(argv)

    with open(args.entrances, encoding="utf-8") as handle:
        entrances = json.load(handle)
    sample = build_all(entrances) if args.all else build(entrances)
    write(sample, args.output)
    print("样本 %d 条 → %s" % (len(sample["people"]), args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
