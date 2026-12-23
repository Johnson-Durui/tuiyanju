# 改了什么 · What has changed

## 3.0.0 · 2026-12-23

推演的核心和界面都重写了。

- **桌上每一句都是一次单独的调用。** 2.0 的圆桌由一次调用写完所有人的话。
- **散场后再问一次。** 每个人单独说桌上没说的，立场变没变由两次记录算出来。
- **一栋房子。** 网页只有一张平面图：关门、开门、上桌、散场，都发生在这张图上。中文和英文都有。
- **录好的真实推演代替“离线演示”。** 2.0 没有 key 的时候会用写好的模板文字，现在没有任何一句是事先写好的。
- **请求原样存档**，可以在网页上看，也可以用 `tuiyanju check` 核对有没有串。
- **比过一次写完所有人的做法。** 十个话题，一次写完也管得住，还便宜得多；分开问，图的是能查。见 [`study/`](study/README.md)。
- **断了能接着来**：`tuiyanju resume`，或者网页上的“接着来”。
- 可以用 `pip install` 安装，命令是 `tuiyanju`。也可以只在终端里用。
- 接口不支持 `response_format`、模型中途断开、答非所问，都有各自的处理和测试。

拿掉的东西（都还在 `5533b0a` 这个提交里）：单次调用的“极速模式”和模板写的“演示模式”；模型给自己打的分、
按关键词算的权力矩阵；长图和两种 PDF 导出，现在用浏览器打印；`evals/` 的打分器，问题清单改写后放进了
`study/`；旧的提示词 `prompts/system.md` 等，换成每一步一个文件；`CORS_ORIGINS` 设置。`.env` 里原来的
三个名字照旧能用。

*The core and the page are new. Every line at the table is now a model call of its own; everybody is asked once
more afterwards; the page is one floor plan, in Chinese and English; recorded sessions replace the canned demo;
requests are kept and can be checked; a study found that one call for everybody keeps people apart as well, so what
separate calls give is that check; a broken session can be continued; `pip install` works. Gone are the single
call mode, the template demo, the scores a model gave itself, the keyword matrix, the poster exports and the old
prompts. All of it is still in commit `5533b0a`. The three names in `.env` still work.*

## 2.0.0 · 2026-11-18

拆成模块，每个人的独白分开调用；加了离线演示、评测题和多种导出。

*Split into modules, one call per monologue; an offline demo, evaluation topics, several exports.*

## 1.0.0 · 2026-04-02

第一版：一次调用写完一场推演，附一份 PDF 样例。

*First version: one call writes a whole session, with a sample report as PDF.*
