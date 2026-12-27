# gyang.ai

个人网站的源文件。目前只有博客：<https://gyang.ai/blog/>。

## 目录

- `blog/<日期-题目>/zh.md`、`en.md`：文章，一篇一个目录；有哪种语言就写哪份。
- `site/`：构建脚本、页面模板、样式和脚本。
- `site/cast/`：人物形象（gyang、Opus），借自[方舆开发日志](https://fangyu.gyang.ai/log/)的那套角色。
- `tools/check_quotes.py`：核对文章对话框里的原话是否逐字出自会话记录。

## 构建与预览

```bash
uv run site/build.py            # 输出到 dist/
python3 -m http.server -d dist  # 打开 http://localhost:8000/blog/
```

字体用思源宋体、思源黑体、霞鹜文楷，构建时按全站用字切子集；源字体目录由环境变量 `GYANG_FONTS` 指定。

## 语言

中文版在 `/blog/<slug>/`，英文版在 `/blog/<slug>/en/`。默认语言跟随浏览器，读者切换后会记住选择；没有对应语言版本的文章，切换按钮不可用。

## 上线

`scripts/deploy.sh`：构建并上传到 Cloudflare Pages 项目 `gyang-ai`（overcodedllc 账号，备用网址 gyang-ai.pages.dev），域名 gyang.ai。根路径 `/` 由 `_redirects` 跳到 `/blog/`。
