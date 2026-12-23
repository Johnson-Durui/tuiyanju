中文 · [English](README.en.md)

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/hero.zh.night.webp">
  <img src="docs/media/hero.zh.day.webp" width="100%" alt="推演局。有些话，上了桌就没人说了。旁边是一栋房子的平面图：中间一张圆桌，周围五间屋。">
</picture>
</p>

**[打开网页，旁听一场](https://johnson-durui.github.io/tuiyanju/)**　·　[自己开一场](#自己开一场)　·　[一场是怎么走的](#一场是怎么走的)　·　[它做不到什么](#它做不到什么)

几个人要一起定一件事，摆上桌的往往只是一部分。推演局把一个有争议的问题交给几个各有得失的人：先各自关起门来说，再坐到一张桌上说，散场后再单独问一遍。三份记录放在一起，你会看见桌上缺了哪一块。

人都由大模型扮演。家里的事、小区的事、公司里的事，真正开口之前，可以先在这里听一遍。

![一场推演：五间屋里各说各的，门打开，天亮了，五个人坐到桌边，散场后门缝里推出纸条](docs/media/session.zh.webp)

<sub>录下来的真实一场，画面加快了。[从头听](https://johnson-durui.github.io/tuiyanju/#delivery)</sub>

## 同一个人，说了三遍

小区要不要禁止外卖骑手进门？上个月有个孩子在楼下被电动车撞倒。罗建平是骑手，跑这一片两年多。

> **门关着的时候**
>
> 我一天进来二十来回，两年多没碰过谁，哪儿有坎哪儿拐弯我闭着眼都知道，我快我心里有数。
>
> **桌上**
>
> 孩子的妈妈问他：那要是你家孩子站那儿呢，你还拧那么快？
>
> 他说：我家孩子在老家，没站过这种门口，这个我没法跟你比。
>
> **散场以后**
>
> 何姐问我家孩子站那儿我还拧不拧那么快，我拿老家岔过去了。其实我手上剩两分钟的时候也拧，没比那小伙子慢多少。

那天桌上的五个人，每人都咽回去一件事。孩子的妈妈没说，孩子是从两辆占道的车中间钻出来的，有一辆是邻居的。报告最后写道：“车挡了视线，骑手在赶时间，点餐的人在催。桌上谈的却几乎全是骑手。”

## 自己开一场

要有 Python 3.10 或更新的版本，和一个兼容 OpenAI 接口的模型，云上的、本机的都行。

```bash
pip install git+https://github.com/Johnson-Durui/tuiyanju
tuiyanju serve --base-url http://127.0.0.1:11434/v1 --model qwen3:14b
```

这两行接的是本机的 Ollama，不需要 key。换成云上的模型，就在当前文件夹放一个 `.env`，再运行 `tuiyanju serve`：

```bash
OPENAI_BASE_URL=https://接口地址/v1
OPENAI_API_KEY=你的key
OPENAI_MODEL=模型名
```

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

提示词都在 [`prompts/`](prompts)，每一步一个文件，改了就生效。

“分开问”究竟有没有用，也可以测：同样的人、同样的问题，和一次调用写完所有人比一比。怎么比、怎样算没用，事先写在 [`study/`](study) 里。

## 它做不到什么

- 人是模型扮的，年纪、数字、经历都是编的。它能帮你想到漏掉的那一面，代替不了去问真人，更不是民意调查。
- 说得好不好，要看用什么模型。网页上录好的几场，用的是 Claude Opus 5.6。
- 引用和“桌上没人说过”都是按字面比对的，换一种说法，它就认不出来。
- 一场要等几分钟，费用由你用的模型决定。
- 用本机的 Ollama，先把上下文调到 16k 以上，比如 `OLLAMA_CONTEXT_LENGTH=16384 ollama serve`。显存不到 24 GB 时它默认只有 4k，装不下后半场。

## 开发

```bash
git clone https://github.com/Johnson-Durui/tuiyanju && cd tuiyanju
pip install -r requirements.txt pytest ruff
pytest && node --test "tests/*.test.mjs"
python -m tuiyanju serve
```

网页就是 [`web/`](web) 里的几个文件，没有构建步骤，也没有依赖。代码从 [`tuiyanju/engine.py`](tuiyanju/engine.py) 看起，画面为什么这样画写在 [`docs/design.md`](docs/design.md)，改了什么写在 [`CHANGELOG.md`](CHANGELOG.md)。

代码用 [MIT 许可](LICENSE)。网页里的宋体取自 Noto Serif SC（思源宋体），用 [SIL OFL](web/fonts/OFL.txt)。
