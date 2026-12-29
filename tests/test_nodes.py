from __future__ import annotations

import csv
import json
import os
import re

import nodes


def test_node_mappings_expose_both_nodes():
    assert nodes.NODE_CLASS_MAPPINGS["StoryboardSplitter"] is nodes.StoryboardSplitter
    assert nodes.NODE_CLASS_MAPPINGS["StoryboardToCSV"] is nodes.StoryboardToCSV
    assert set(nodes.NODE_DISPLAY_NAME_MAPPINGS) == {"StoryboardSplitter", "StoryboardToCSV"}


def test_ui_labels_are_english():
    cjk = re.compile(r"[\u4e00-\u9fff]")
    splitter_inputs = nodes.StoryboardSplitter.INPUT_TYPES()["required"]
    csv_inputs = nodes.StoryboardToCSV.INPUT_TYPES()["required"]
    for name in list(splitter_inputs) + list(csv_inputs):
        assert not cjk.search(name), name
    for option in nodes.STYLE_NAMES:
        assert not cjk.search(option), option
    for label in nodes.NODE_DISPLAY_NAME_MAPPINGS.values():
        assert not cjk.search(label), label


def test_split_paragraphs_drops_blank_lines():
    assert nodes.split_paragraphs("第一段\r\n\r\n  \n第二段") == ["第一段", "第二段"]


def test_balance_quotes_merges_unclosed_quote():
    sents = ["她抬头说「别走", "。」然后关上门。"]
    merged = nodes.balance_quotes(sents)
    assert len(merged) == 1
    assert "别走" in merged[0] and "关上门" in merged[0]


def test_group_shots_respects_min_chars():
    sents = ["短句。", "这是一个明显超过最小字数的完整句子。", "收尾。"]
    shots = nodes.group_shots(sents, min_chars=12)
    assert len(shots) == 2
    assert len(nodes._clean(shots[0])) >= 12


def test_build_scenes_uses_scene_heading_and_auto_scene():
    paras = ["第1场 雨夜街头", "雨水打在路灯下的路面上，行人快步跑过。", "场景：客厅", "她坐在沙发上没有说话。"]
    scenes = nodes.build_scenes(paras, per_scene=4)
    assert [s["title"] for s in scenes] == ["第1场 雨夜街头", "场景：客厅"]
    assert scenes[0]["paras"] == ["雨水打在路灯下的路面上，行人快步跑过。"]
    assert scenes[1]["paras"] == ["她坐在沙发上没有说话。"]


def test_decide_never_repeats_same_size_three_times():
    shoots = ["夜色中的城市街道传来远处的车声。"] * 8
    rows = nodes.decide(shoots)
    assert len(rows) == 8
    for i in range(len(rows) - 2):
        sizes = (rows[i]["size"], rows[i + 1]["size"], rows[i + 2]["size"])
        assert len(set(sizes)) > 1


def test_parse_script_is_deterministic_and_complete():
    script = "第1场 日内 客厅\n林夏冲进客厅，雨水顺着外套滴落。\n她抬头说：「你回来了。」\n顾川站在门口，沉默地看着她，攥紧了手里的钥匙。"
    rows_a = nodes.parse_script(script, per_scene=3, min_chars=20, style_name=nodes.STYLE_NAMES[0])
    rows_b = nodes.parse_script(script, per_scene=3, min_chars=20, style_name=nodes.STYLE_NAMES[0])
    assert rows_a == rows_b
    assert rows_a
    required = {"scene", "size", "cam", "dur", "desc", "line", "src", "prompt", "neg"}
    assert required <= set(rows_a[0])
    assert all(2 <= row["dur"] <= 8 for row in rows_a)
    assert any("你回来了" in row["line"] for row in rows_a)
    assert all("竖屏 9:16" in row["prompt"] for row in rows_a)


def test_splitter_node_respects_max_shots_and_handles_empty_script():
    node = nodes.StoryboardSplitter()
    prompts, table_json, count, total = node.run(
        script="第1场 街头\n" + "人群奔跑，雨越下越大，车灯扫过湿漉漉的路面。" * 12,
        style=nodes.STYLE_NAMES[2],
        min_chars_per_shot=16,
        paragraphs_per_scene=2,
        max_shots=3,
    )
    rows = json.loads(table_json)
    assert count == 3 and len(prompts) == 3 and len(rows) == 3
    assert total == float(sum(row["dur"] for row in rows))

    empty_prompts, empty_table, empty_count, empty_total = node.run(
        "", nodes.STYLE_NAMES[0], 32, 3, 400
    )
    assert empty_prompts == [""]
    assert json.loads(empty_table) == []
    assert empty_count == 0 and empty_total == 0.0


def test_csv_node_writes_utf8_bom_and_rows(tmp_path, monkeypatch):
    class FakeFolderPaths:
        @staticmethod
        def get_output_directory():
            return str(tmp_path)

    monkeypatch.setattr(nodes, "folder_paths", FakeFolderPaths)
    node = nodes.StoryboardToCSV()
    table_json = json.dumps([
        {
            "scene": "第1场", "size": "近景", "cam": "固定", "dur": 4,
            "desc": "她抬头说话", "prompt": "近景，她抬头说话", "line": "你回来了", "neg": "文字水印",
        }
    ], ensure_ascii=False)
    saved = node.run(table_json, "测试分镜")[0]
    assert saved.startswith(str(tmp_path)) and saved.endswith(".csv")
    raw = open(saved, "rb").read()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(open(saved, encoding="utf-8-sig", newline="")))
    assert rows[0] == ["序号", "场次", "景别", "运镜", "时长(秒)", "画面描述", "镜头提示词", "台词", "负面提示词"]
    assert rows[1][0] == "1" and rows[1][1] == "第1场" and rows[1][7] == "你回来了"


def test_csv_node_invalid_json_writes_header_only(tmp_path, monkeypatch):
    class FakeFolderPaths:
        @staticmethod
        def get_output_directory():
            return str(tmp_path)

    monkeypatch.setattr(nodes, "folder_paths", FakeFolderPaths)
    saved = nodes.StoryboardToCSV().run("not-json", "坏数据")[0]
    rows = list(csv.reader(open(saved, encoding="utf-8-sig", newline="")))
    assert len(rows) == 1 and len(rows[0]) == 9


def test_csv_node_keeps_prefix_inside_output_folder(tmp_path, monkeypatch):
    class FakeFolderPaths:
        @staticmethod
        def get_output_directory():
            return str(tmp_path)

    monkeypatch.setattr(nodes, "folder_paths", FakeFolderPaths)
    monkeypatch.setattr(nodes.time, "strftime", lambda fmt: "20260101-000000")
    node = nodes.StoryboardToCSV()
    root = os.path.realpath(str(tmp_path))
    bad_prefixes = [
        "../../escape",
        "..\\..\\escape",
        "/etc/escape",
        "C:\\Windows\\escape",
        "\\\\server\\share\\escape",
        "..",
        "  .  ",
        "CON",
    ]
    for i, prefix in enumerate(bad_prefixes):
        saved = node.run(json.dumps([{"scene": "s%d" % i}]), prefix)[0]
        assert os.path.dirname(saved) == root, prefix
        assert os.path.exists(saved), prefix
        assert os.path.basename(saved).endswith(".csv"), prefix
    assert not (tmp_path.parent / "escape-20260101-000000.csv").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "escape-20260101-000000-1.csv",
        "escape-20260101-000000-2.csv",
        "escape-20260101-000000-3.csv",
        "escape-20260101-000000-4.csv",
        "escape-20260101-000000.csv",
        "storyboard-20260101-000000-1.csv",
        "storyboard-20260101-000000-2.csv",
        "storyboard-20260101-000000.csv",
    ]