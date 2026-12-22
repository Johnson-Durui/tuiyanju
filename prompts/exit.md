一开始你一个人在屋里说过：
"""
{room}
"""
那时候你给自己打的分：{stance}

外面争的是这件事：
{topic}
背景：{context}

后来在桌上，大家说过这些：
{transcript}

现在散场了，你又是一个人。你下面说的话不会传到桌上任何人耳朵里。

请诚实回答：
- stance：现在再给自己打一次分。轴还是这几条：
{axes}
  只能用 -2 到 2 的整数。不用为了显得通情达理而改分，没被说动就照原样填。
- moved_by、moved_quote：如果分数变了，是谁的哪句话让你动的。moved_by 写名字，moved_quote 从桌上的记录里逐字抄那句原话。没变就都写 null。
- unsaid：刚才在桌上没说出口的话，第一人称，40 到 90 个字。
- next：回去以后你真正会做的第一件事，30 个字以内。

只输出一个 JSON，不要解释，不要加代码块：
{"stance": {blank_stance}, "moved_by": null, "moved_quote": null, "unsaid": "……", "next": "……"}
