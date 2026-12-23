中文 · [English](README.en.md)

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/hero.zh.night.webp">
  <img src="docs/media/hero.zh.day.webp" width="100%" alt="推演局。有些话，上了桌就没人说了。旁边是一栋房子的平面图：中间一张圆桌，周围五间屋。">
</picture>
</p>

**[打开网页，旁听一场](https://johnson-durui.github.io/tuiyanju/)**　·　[自己开一场](#自己开一场)　·　[分开问有没有用](#分开问比一次写完好吗)　·　[它做不到什么](#它做不到什么)

几个人要一起定一件事，摆上桌的往往只是一部分。推演局把一个有争议的问题交给几个各有得失的人：先各自关起门来说，再坐到一张桌上说，散场后再单独问一遍。三份记录放在一起，你会看见桌上缺了哪一块。

人都由大模型扮演。家里的事、小区的事、公司里的事，真正开口之前，可以先在这里听一遍。

![一场推演：五间屋里各说各的，门打开，天亮了，五个人坐到桌边，散场后门缝里推出纸条](docs/media/session.zh.webp)

<sub>录下来的真实一场，画面加快了。[从头听](https://johnson-durui.github.io/tuiyanju/#delivery)</sub>

## 同一个人，说了三遍

小区要不要禁止外卖骑手进门？上个月，有个孩子在单元门口被送餐的电动车撞倒。周敏是他的妈妈，在医院收费窗口上班。

> **门关着的时候**
>
> 群里都传那车超速，我没吭声。其实我看见了，车是停着的，没断电，骑手低头打电话找门牌，手带到转把，车自己窜出去的。我没讲，怕一讲就有人说意外嘛，算了。
>
> **桌上**
>
> 我就在后头，离他十来米，没拉住。
>
> **散场以后**
>
> 小孙坐对面，我话到嘴边又咽了。我怕韩主任接一句“那是意外”，这事又没人管了。

那天桌上的五个人，每人都咽回去一件事。业委会的韩主任没说，物业的登记本上两年记了四次，三次是业主自家的车。送外卖的小孙没说，出事那天下午他也从那个门口过了两趟，怕赖到他头上。报告把这几块拼到一起：“只管外卖，漏掉一大块。只喊限速，管不到一辆停着的车。”

还录了三场：[公司用上 AI 以后，今年还要不要招应届生](https://johnson-durui.github.io/tuiyanju/#graduates)，[爸妈卖掉老家的房子给我付首付，该不该接](https://johnson-durui.github.io/tuiyanju/#hometown)，[村里最后一间酒吧要不要改成公寓](https://johnson-durui.github.io/tuiyanju/#pub)（英文）。

## 自己开一场

要有 Python 3.10 或更新的版本，和一个兼容 OpenAI 接口的模型，云上的、本机的都行。

```bash
pip install git+https://github.com/Johnson-Durui/tuiyanju
```

**接云上的模型。** 在当前文件夹放一个 `.env`，写上这三行，再运行 `tuiyanju serve`：

```bash
OPENAI_BASE_URL=https://接口地址/v1
OPENAI_API_KEY=sk-...
OPENAI_MODEL=模型名
```

**接本机的 Ollama。** 不需要 key，但要先把上下文调到 16k：[显存不到 24 GB 时它默认只有 4k](https://docs.ollama.com/context-length)，装不下后半场。Ollama 应用的设置里可以直接拉大，用命令行就这样启动：

```bash
OLLAMA_CONTEXT_LENGTH=16384 ollama serve
```

PowerShell 里写 `$env:OLLAMA_CONTEXT_LENGTH=16384; ollama serve`。然后另开一个终端：

```bash
ollama pull qwen3:14b
tuiyanju serve --base-url http://127.0.0.1:11434/v1 --model qwen3:14b
```

录下来的四场和后面比较用的十个话题，都是用 Claude Opus 5.6 跑的。本机的模型还没有试过，`qwen3:14b` 只是举个例子。

不想开网页，也可以直接在终端里听：`tuiyanju "要不要给小区加装电梯？"`。

五个人、桌上九句的一场大约 21 次调用。中途断了，说过的都留着，接着来只补没说完的。

## 可以自己查的几件事

**一句话，一次请求。** 桌上每一句都是说话人自己的一次独立请求，里面有他在屋里说过的话，有桌上已经说出口的话，没有别人关着门说的。每一份请求都原样存着。在网页上点“看到了什么”，浏览器会当场逐字查一遍；`tuiyanju check 记录.json` 在终端里做同样的事。谁能看到什么，写在 [`tuiyanju/prompts.py`](tuiyanju/prompts.py)，由 [`tests/test_isolation.py`](tests/test_isolation.py) 守着。

**引用的话一定有人说过。** 模型说自己在回哪一句，代码就去那个人说过的原文里逐字找。找不到，就不显示。[`tests/test_answers.py`](tests/test_answers.py)

**轮到谁说，不由模型决定。** 站得最远的人先开口，被点到名的人接话，说得少的人插得进来。就这几条规矩，写在 [`tuiyanju/moderator.py`](tuiyanju/moderator.py)。

**谁被说动了，算出来的。** 进屋时问一次立场，散场后再问一次，两次一比就知道。没答上来的就写“没说”，不会当成中间派。

**没有替身。** 哪个人的调用失败了，他那间屋就不亮灯。不会有一段事先写好的话来顶替他。

## 一场是怎么走的

![五步：选人，1 次调用。关门，5 次，各说各的。上桌，9 次，轮到谁谁说一句。散场，5 次，回到屋里再问一遍。报告，1 次，三份记录放在一起。](docs/media/acts.zh.webp)

提示词都在 [`prompts/`](prompts)，每一步一个文件。在克隆下来的仓库里改了，下一场就用新的。

## 分开问，比一次写完好吗？

一个人一次调用，很费。独白和对话要是一次写完所有人，2 次调用就够，来回的字数不到四成。我们先写下怎样算没用，再用 Claude Opus 5.6 跑了[十个话题](study/README.md)。每个人都有一件别人不知道的事。

- 一次写完所有人，没有谁说漏自己不可能知道的事。分开问也没有，但算不上更好。
- 要论像不像几个不同的人，一次写完并不差。
- 分开问，那些别人不知道的事，在桌上说出来的少一些：五十件里 15 件，一次写完是 21 件。桌上的话也更长，盲评说更具体。

所以，要的只是一场像样的戏，一次写完就够了。推演局还是分开问，图的是能查：每个人看到了什么，请求摆在那里，逐字对得上。

只试过这一种模型，十个中文话题，各跑一遍。数据、代码和每一次请求都在 [`study/`](study)，`python study/analyse.py` 可以重新算一遍。

## 它做不到什么

- 人是模型扮的，年纪、数字、经历都是编的。它能帮你想到漏掉的那一面，代替不了去问真人，更不是民意调查。
- 说得好不好，要看用什么模型。网页上的四场用的是 Claude Opus 5.6，提示词定稿以后每场只录了一遍，没有挑过。别的模型还没有试过。
- 引用和“桌上没人说过”都是按字面比对的，换一种说法，它就认不出来。
- 一场要等几分钟，费用由你用的模型决定。

## 开发

```bash
git clone https://github.com/Johnson-Durui/tuiyanju && cd tuiyanju
pip install -r requirements.txt pytest ruff
pytest && node --test "tests/*.test.mjs"
python -m tuiyanju serve
```

网页就是 [`web/`](web) 里的几个文件，没有构建步骤，也没有依赖。代码从 [`tuiyanju/engine.py`](tuiyanju/engine.py) 看起，画面为什么这样画写在 [`docs/design.md`](docs/design.md)，改了什么写在 [`CHANGELOG.md`](CHANGELOG.md)。

代码用 [MIT 许可](LICENSE)。网页里的宋体取自 Noto Serif SC（思源宋体），用 [SIL OFL](web/fonts/OFL.txt)。
