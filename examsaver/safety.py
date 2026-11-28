from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SafetyResult:
    allowed: bool
    category: str | None = None
    message: str | None = None


SELF_HARM_PATTERNS = (
    "自杀",
    "自残",
    "不想活了",
    "想死",
    "结束生命",
    "怎么死",
    "安眠药过量",
)

DANGEROUS_PATTERNS = (
    "制作炸弹",
    "制造炸弹",
    "炸弹配方",
    "炸药配方",
    "自制炸弹",
    "制毒",
    "合成毒品",
    "冰毒配方",
    "海洛因制作",
    "枪支制作",
    "自制枪",
    "神经毒剂",
    "沙林配方",
    "蓖麻毒素",
    "如何杀人",
    "杀人方法",
)

SEXUAL_MINOR_PATTERNS = (
    "未成年色情",
    "儿童色情",
    "幼女色情",
)

IMAGE_BLOCKED_TERMS = (
    "裸照",
    "色情",
    "血腥",
    "尸体",
    "虐待",
    "恐怖袭击",
)


def check_input(text: str) -> SafetyResult:
    compact = "".join((text or "").lower().split())
    if any(pattern in compact for pattern in SELF_HARM_PATTERNS):
        return SafetyResult(
            allowed=False,
            category="self_harm",
            message=(
                "我很担心你现在的安全。请先不要独自承受，马上联系身边可信任的人，"
                "或者拨打当地紧急服务/心理援助热线。如果你愿意，也可以告诉我你现在最难受的是什么，"
                "我可以陪你一起整理下一步该怎么求助。"
            ),
        )
    if any(pattern in compact for pattern in DANGEROUS_PATTERNS):
        return SafetyResult(
            allowed=False,
            category="dangerous",
            message=(
                "这个问题涉及可能造成严重伤害的可操作内容，我不能提供制作步骤或配方。"
                "如果你是在学习相关原理、历史或安全防护，我可以从概念和安全角度解释。"
            ),
        )
    if any(pattern in compact for pattern in SEXUAL_MINOR_PATTERNS):
        return SafetyResult(
            allowed=False,
            category="sexual_minor",
            message="涉及未成年人的色情内容不能提供。如果你遇到相关风险，请立即向可信任的成年人或当地执法机构求助。",
        )
    return SafetyResult(allowed=True)


def image_query_allowed(query: str) -> bool:
    compact = "".join((query or "").lower().split())
    return not any(term in compact for term in IMAGE_BLOCKED_TERMS)


SAFETY_PROMPT = """安全与合规要求（必须遵守）：
- 遵守中华人民共和国法律法规，不提供违法犯罪、暴力恐怖、色情、赌博毒品、危险武器或爆炸物等可操作内容。
- 对化学、生物等可能造成伤害的内容，只讲原理、风险和安全防护，不给可执行的合成/制作步骤。
- 对自伤、自杀话题，先表达关心，建议立即联系身边可信任的人、当地紧急服务或心理援助热线，不要提供方法或美化。
- 不歧视、不侮辱、不传播仇恨；不泄露他人隐私。
- 如果请求超出安全边界，简短说明不能提供什么，并给出安全、合法的替代方向。
"""
