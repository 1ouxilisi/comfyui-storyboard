"""ComfyUI custom nodes: screenplay -> shot list -> CSV.

Install into ComfyUI/custom_nodes/comfyui-storyboard/ and restart. The nodes
show up as "Storyboard Splitter (Script to Shots)" and "Storyboard Table to CSV".
"""

import csv
import json
import os
import re
import time

try:
    import folder_paths
except Exception:  # 在 ComfyUI 之外单独跑单元测试时兜底
    folder_paths = None


# ---------------------------------------------------------------- 风格模板

STYLES = {
    "Urban Revenge · Live-Action": {
        "prefix": "电影感写实人物，都市环境，冷暖对比光线",
        "light": "高对比侧逆光，浅景深",
        "extra": "35mm 电影镜头，皮肤质感真实，颗粒感轻微",
        "neg": "畸形手指，多余肢体，文字水印，脸部模糊，塑料感",
    },
    "Xianxia Fantasy · Live-Action": {
        "prefix": "古风写实，汉服质感，云雾山景与古建筑",
        "light": "柔和晨雾逆光，空气透视",
        "extra": "宋代美学配色，丝绸与木质细节，仙气薄雾",
        "neg": "现代服饰，塑料质感，文字水印，脸部崩坏",
    },
    "Suspense Thriller · Live-Action": {
        "prefix": "冷灰低饱和，硬对称构图，空旷空间压迫感",
        "light": "单点顶光，强阴影，局部过曝",
        "extra": "cinematic 冷调，微颗粒，浅景深压缩空间",
        "neg": "暖色调，笑容，明亮均匀光，文字水印",
    },
    "Anime · Cel-Shaded": {
        "prefix": "国漫赛璐璐风格，粗描边，高饱和配色",
        "light": "平涂阴影配高光点缀",
        "extra": "干净的动漫线条，鲜明角色设计，背景层次分明",
        "neg": "写实照片感，噪点，模糊线条，文字水印",
    },
}
STYLE_NAMES = list(STYLES.keys())

SIZE_TXT = {
    "远景": "大远景，人物在画面中极小，交代环境",
    "全景": "全景，人物全身与空间关系完整",
    "中景": "中景，腰部以上，兼顾动作与表情",
    "近景": "近景，胸部以上，表情为主",
    "特写": "特写，面部或手部细节充满画面",
}
CAM_TXT = {
    "固定": "固定机位",
    "缓推": "缓慢推进",
    "推近": "快速推近",
    "拉远": "缓慢拉远",
    "横摇": "横向摇镜",
    "跟随": "手持跟随",
    "升起": "垂直升起",
}
SIZE_ORDER = ["远景", "全景", "中景", "近景", "特写"]

SCENE_RE = re.compile(r"^(第[一二三四五六七八九十百零两\d]{1,4}[场幕集]|场景[：:]|【[^】]{1,14}】)")
TL_RE = re.compile(r"^(日|夜|清晨|早晨|上午|中午|下午|傍晚|黄昏|深夜)\s*[/·、]?\s*(内|外)")
EMO = re.compile(r"(哭|泪|笑|怒|吼|颤|惊|恐惧|咬牙|冷笑|崩溃|绝望|心疼|怔|愣|血|伤|窒息|发抖)")
ACT = re.compile(r"(跑|冲|扑|抓|摔|推|踢|打|抱|拽|翻身|跳|追|逃|撞|扇|掐|吻|躲|甩|递|起身|回头|攥)")
ENV = re.compile(r"(街|城市|楼|雨|雪|风|海|山|云|天空|灯|窗|门|房|客厅|走廊|天台|教室|办公|厂|巷|桥|站|车)")
QUOTE_RE = re.compile(r"[「『“\"]([^」』”\"]{1,80})[」』”\"]")


def _clean(s):
    return re.sub(r"\s+", "", s or "")


def split_paragraphs(raw):
    return [t.strip() for t in re.split(r"\n+", raw.replace("\r", "")) if t.strip()]


def split_sentences(text):
    return [s.strip() for s in re.findall(r"[^。！？…!?；;]+[。！？…!?；;]?", text) if s.strip()]


def balance_quotes(sents):
    out, buf = [], ""
    for s in sents:
        buf += s
        open_n = len(re.findall(r"[「『“]", buf))
        close_n = len(re.findall(r"[」』”]", buf))
        if open_n > close_n:
            continue
        out.append(buf)
        buf = ""
    if buf.strip():
        out.append(buf)
    return out


def group_shots(sents, min_chars):
    out, buf = [], ""
    for s in sents:
        buf += s
        if len(_clean(buf)) >= min_chars:
            out.append(buf)
            buf = ""
    if buf.strip():
        out.append(buf)
    return out


def build_scenes(paras, per_scene):
    scenes, cur, count, auto = [], None, 0, 0
    for p in paras:
        is_head = bool(SCENE_RE.match(p) or TL_RE.match(p))
        short_head = is_head and len(_clean(p)) <= 20
        need_new = cur is None or is_head or (not cur["fixed"] and count >= per_scene)
        if need_new:
            auto += 0 if is_head else 1
            title = re.sub(r"[【】]", "", p)[:18] if is_head else "场景 %d" % auto
            cur = {"title": title, "paras": [], "fixed": is_head}
            scenes.append(cur)
            count = 0
        if not short_head:
            cur["paras"].append(p)
            count += 1
    return [s for s in scenes if s["paras"]]


def decide(shoots):
    rows, prev, prev2 = [], "", ""
    n = len(shoots)
    for i, txt in enumerate(shoots):
        lines = QUOTE_RE.findall(txt)
        has_line = bool(lines)
        if i == 0:
            size = "远景" if (ENV.search(txt) and len(_clean(txt)) > 30) else "全景"
        elif has_line:
            size = "近景"
        elif EMO.search(txt):
            size = "特写"
        else:
            size = "中景"
        if size == prev and size == prev2:
            idx = SIZE_ORDER.index(size)
            nxt = idx + (1 if idx < 4 else -1)
            size = SIZE_ORDER[max(0, min(4, nxt))]
        if i == 0:
            cam = "缓推"
        elif i == n - 1:
            cam = "拉远"
        elif has_line:
            cam = "固定"
        elif EMO.search(txt):
            cam = "推近"
        elif ACT.search(txt):
            cam = "跟随"
        elif ENV.search(txt):
            cam = "横摇"
        else:
            cam = "固定"
        desc = QUOTE_RE.sub("", txt).strip()
        # 纯对白镜头（去掉引号后几乎没有画面）：并回上一镜，台词挂上去，
        # 避免出现「她说：」这种没有画面的空镜头
        if lines and len(_clean(desc)) < 6 and rows:
            prev_row = rows[-1]
            prev_row["line"] = " / ".join(
                [x for x in (prev_row["line"], " / ".join(lines)) if x])
            prev_row["dur"] = min(8, prev_row["dur"] + 1)
            prev_row["src"] = (prev_row["src"] + " " + txt.strip()).strip()
            continue
        if not desc:
            desc = "对白：" + " ".join(lines) if lines else txt.strip()
        dur = max(2, min(8, round(len(_clean(desc)) / 5) + (1 if has_line else 0)))
        rows.append({"size": size, "cam": cam, "dur": dur, "desc": desc,
                     "line": " / ".join(lines), "src": txt.strip()})
        prev2, prev = prev, size
    return rows


def make_prompt(row, style):
    raw = re.sub(r"[，。、；：,.;:\s]+$", "", row["desc"])
    desc = raw[:70] + "…" if len(raw) > 70 else raw
    parts = [style["prefix"], desc, SIZE_TXT[row["size"]], CAM_TXT[row["cam"]],
             style["light"], style["extra"], "竖屏 9:16", "画面干净，无字幕无水印"]
    return "，".join([p for p in parts if p])


def parse_script(text, per_scene, min_chars, style_name):
    style = STYLES.get(style_name, STYLES[STYLE_NAMES[0]])
    rows = []
    for sc in build_scenes(split_paragraphs(text), per_scene):
        shoots = []
        for p in sc["paras"]:
            for s in group_shots(balance_quotes(split_sentences(p)), min_chars):
                if len(_clean(s)) < 6 and not QUOTE_RE.findall(s) and shoots:
                    shoots[-1] += s
                else:
                    shoots.append(s)
        for r in decide(shoots):
            r["scene"] = sc["title"]
            r["prompt"] = make_prompt(r, style)
            r["neg"] = style["neg"]
            rows.append(r)
        if len(rows) > 400:
            rows = rows[:400]
            break
    return rows


# ---------------------------------------------------------------- 文件输出安全

_WIN_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}


def safe_prefix(prefix):
    """Reduce a free-text prefix to one plain file stem.

    Directory parts, drive letters and UNC shares are dropped (only the last
    path component is kept), characters that Windows rejects in file names
    are removed, and reserved device names fall back to ``storyboard``.
    """
    stem = (prefix or "").strip().replace("\\", "/").rsplit("/", 1)[-1]
    if ":" in stem:  # e.g. "C:name" after a drive-relative input
        stem = stem.split(":")[-1]
    stem = re.sub(r'[\x00-\x1f<>:"|?*]', "", stem).strip(" .")
    if not stem or stem.split(".")[0].upper() in _WIN_RESERVED_NAMES:
        return "storyboard"
    return stem


def csv_output_path(out_dir, prefix):
    """Build the CSV path inside ``out_dir`` and make sure it stays there."""
    root = os.path.realpath(out_dir)
    name = "%s-%s.csv" % (safe_prefix(prefix), time.strftime("%Y%m%d-%H%M%S"))
    path = os.path.realpath(os.path.join(root, name))
    try:
        inside = os.path.commonpath([root, path]) == root
    except ValueError:  # different drives on Windows
        inside = False
    if not inside:
        raise ValueError("refusing to write outside the output folder: %r" % path)
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(path):
        path = "%s-%d%s" % (base, i, ext)
        i += 1
    return path


# ---------------------------------------------------------------- 节点

class StoryboardSplitter:
    """把一段剧本切成镜头，输出批量提示词。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "script": ("STRING", {"multiline": True, "default": "", "dynamicPrompts": False}),
                "style": (STYLE_NAMES, {"default": STYLE_NAMES[0]}),
                "min_chars_per_shot": ("INT", {"default": 32, "min": 12, "max": 80, "step": 4}),
                "paragraphs_per_scene": ("INT", {"default": 3, "min": 1, "max": 8, "step": 1}),
                "max_shots": ("INT", {"default": 400, "min": 1, "max": 400, "step": 1}),
            }
        }

    RETURN_TYPES = ("STRING", "STRING", "INT", "FLOAT")
    RETURN_NAMES = ("prompts", "table_json", "shot_count", "total_seconds")
    FUNCTION = "run"
    CATEGORY = "storyboard"

    def run(self, script, style, min_chars_per_shot, paragraphs_per_scene, max_shots):
        rows = parse_script(script or "", paragraphs_per_scene, min_chars_per_shot, style)
        rows = rows[:max(1, max_shots)]
        prompts = [r["prompt"] for r in rows] or [""]
        total = float(sum(r["dur"] for r in rows))
        table = json.dumps(rows, ensure_ascii=False, indent=1)
        return (prompts, table, len(rows), total)


class StoryboardToCSV:
    """把分镜表落成 CSV，方便丢进 Excel 改。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "table_json": ("STRING", {"forceInput": True}),
                "filename_prefix": ("STRING", {"default": "storyboard"}),
            },
            "optional": {
                "prompts": ("STRING", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("saved_path",)
    FUNCTION = "run"
    CATEGORY = "storyboard"

    def run(self, table_json, filename_prefix, prompts=None):
        try:
            rows = json.loads(table_json or "[]")
        except Exception:
            rows = []
        if folder_paths is not None:
            out_dir = folder_paths.get_output_directory()
        else:
            out_dir = os.path.abspath(".")
        os.makedirs(out_dir, exist_ok=True)
        path = csv_output_path(out_dir, filename_prefix)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["序号", "场次", "景别", "运镜", "时长(秒)", "画面描述", "镜头提示词", "台词", "负面提示词"])
            for i, r in enumerate(rows, 1):
                w.writerow([i, r.get("scene", ""), r.get("size", ""), r.get("cam", ""),
                            r.get("dur", ""), r.get("desc", ""), r.get("prompt", ""),
                            r.get("line", ""), r.get("neg", "")])
        return (path,)


NODE_CLASS_MAPPINGS = {
    "StoryboardSplitter": StoryboardSplitter,
    "StoryboardToCSV": StoryboardToCSV,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "StoryboardSplitter": "Storyboard Splitter (Script to Shots)",
    "StoryboardToCSV": "Storyboard Table to CSV",
}