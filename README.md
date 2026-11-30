# comfyui-storyboard

把一段剧本切成镜头，直接输出**批量提示词**给 ComfyUI 的采样/生成节点用，同时能把分镜表落成 CSV。

纯 Python 标准库实现，无第三方依赖，不需要联网。

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/1ouxilisi/comfyui-storyboard.git
```

或者直接把 `comfyui-storyboard` 文件夹拷进 `custom_nodes/`。

重启 ComfyUI，在节点列表搜「分镜」即可看到两个节点，分类在 `storyboard` 下。

## 节点一：剧本转分镜（提示词批量）

输入：

| 参数 | 说明 |
| --- | --- |
| `script` | 剧本/小说正文，多行文本 |
| `风格` | 都市逆袭 / 古风仙侠 / 悬疑惊悚 / 国漫漫剧 |
| `镜头密度_每镜最少字数` | 越小切得越碎，默认 32 |
| `每场段落数` | 没有场次标题时，按此自动分场 |
| `每镜最多生成条数` | 上限 400，防止长文本卡住 |

输出：

| 输出 | 说明 |
| --- | --- |
| `prompts` | 字符串**列表**，一镜一条，接 CLIP 文本编码会被逐条迭代 |
| `table_json` | 完整分镜表 JSON，接「分镜表存 CSV」 |
| `shot_count` | 镜头数 |
| `total_seconds` | 按文字节奏估算的总时长 |

`prompts` 是列表输出：把它接到 `CLIPTextEncode` 之类的节点，ComfyUI 会自动按条数跑批。

## 节点二：分镜表存 CSV

把 `table_json` 接进来，填个文件名前缀，CSV 会写到 `ComfyUI/output/` 下，UTF-8 BOM 编码，Excel 直接打开不乱码。

## 切片规则（不是随机填）

- 对白 → 近景，情绪词 → 特写，动作词 → 中景，场景首镜 → 远景或全景，收尾 → 拉远
- 同一景别不会连续出现三次
- 引号未闭合的句子会并回上一句，避免切出半句话
- 有「第X场 / 日内 客厅」这类标题时按标题分场，没有才按段落数自动分

## 相关

离线网页版（无需 ComfyUI，双击即用）：https://github.com/1ouxilisi/storyboard-toolkit

## 许可

本节点包随完整版授权使用；单独分发请保留版权说明。
