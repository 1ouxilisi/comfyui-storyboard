# comfyui-storyboard

[![tests](https://github.com/1ouxilisi/comfyui-storyboard/actions/workflows/tests.yml/badge.svg)](https://github.com/1ouxilisi/comfyui-storyboard/actions/workflows/tests.yml)

Turn a novel or a screenplay into a shot list, then feed every shot into your sampler as a batch of prompts. Also writes the whole shot list to a CSV you can open in Excel.

Pure Python standard library. No torch import, no pip dependencies, no network.

![pipeline](docs/pipeline.png)

## Why this exists

If you generate AI short drama, the slow part is not the model — it is writing 30 prompts by hand for one scene, and keeping the shot numbering straight when you regenerate shot 14.

This splits the text into scenes and shots with fixed rules, so the same script always produces the same shot list. Reproducible, batchable, and reviewable before you spend GPU time.

## Install

**ComfyUI Manager** — search `storyboard` in *Install Custom Nodes*.

**Manual**

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/1ouxilisi/comfyui-storyboard.git
```

Restart ComfyUI. Two nodes appear under the `storyboard` category.

## Nodes

### StoryboardSplitter — script to shot list

| Input | Type | Notes |
| --- | --- | --- |
| `script` | string (multiline) | novel text or screenplay |
| `style` | Urban Revenge · Live-Action / Xianxia Fantasy · Live-Action / Suspense Thriller · Live-Action / Anime · Cel-Shaded | sets the prompt prefix and lighting words |
| `min_chars_per_shot` | int, default 32 | smaller = more, shorter shots |
| `paragraphs_per_scene` | int, default 3 | only used when the script has no scene headings |
| `max_shots` | int, default 400 | hard cap, keeps long text from hanging |

| Output | Type | Notes |
| --- | --- | --- |
| `prompts` | STRING list | one entry per shot; wire to `CLIPTextEncode` and ComfyUI iterates the list |
| `table_json` | STRING | full shot table, feed to `StoryboardToCSV` |
| `shot_count` | INT | number of shots |
| `total_seconds` | INT | estimated runtime from text length |

### StoryboardToCSV — shot list to file

Feed `table_json` in, set a filename prefix (`filename_prefix`, default `storyboard`), and the CSV lands in `ComfyUI/output/`. UTF-8 with BOM, so Excel opens it without mojibake.

The prefix is used as a plain file stem only: path parts, drive letters and UNC shares are stripped, and the final path is checked to stay inside `ComfyUI/output/` before the file is opened.

## Wiring

```
script ─► StoryboardSplitter ─┬─ prompts  ─► CLIPTextEncode ─► KSampler (batch)
                              └─ table_json ─► StoryboardToCSV ─► output/shots.csv
```

`prompts` is a list: point it at a text encode node and ComfyUI runs once per shot. Pair it with `SaveImage` using a batch index so files come out as `shot_0001`, `shot_0002`, ...

## How it splits (it is not random)

- dialogue → close-up, emotion words → extreme close-up, action words → medium shot, first shot of a scene → wide or full, last shot → pull back
- the same shot size never appears three times in a row
- an unclosed quote is merged back into the previous sentence, so you never get a shot that is a lone closing quote
- scene headings like `第3场 / 日内 客厅` drive the scene split; without them, paragraphs per scene decides

The rules live in `nodes.py` and are the same ones used by the offline web app, so a shot list produced in the browser matches one produced inside ComfyUI.

## Compatibility

Python 3.10+, any recent ComfyUI. Nothing is imported outside the standard library.

## 中文说明

把剧本或小说贴进 `StoryboardSplitter`，输出两种东西：一镜一条的提示词列表（接文本编码节点自动按条跑批），和一份完整分镜表（接 `StoryboardToCSV` 落成 CSV，Excel 直接打开）。

纯标准库实现，不依赖 torch、不装额外包、不联网。切分规则是固定的，同一段文字每次得到同样的分镜，方便对照和返工。

离线网页版（双击即用，不用 ComfyUI）：https://github.com/1ouxilisi/storyboard-toolkit

## License

Free to install and use. Keep the copyright notice when redistributing. The paid workflow pack (see Releases) is a separate, optional product.

---

## Related

- [Storyboard Workbench](https://1ouxilisi.github.io/storyboard-toolkit/lite.html) 鈥?the same rule engine as a single offline HTML file (web version)
- [Author profile](https://github.com/1ouxilisi)
