"""
配置文件 - 芯片战略岗面试助手
请在此填入你的API密钥
"""

import os
import glob

# 讯飞开放平台配置
# 获取地址：https://www.xfyun.cn/
XUNFEI_APPID = "e990568b"
XUNFEI_API_KEY = "f81d7f5699a2033199f439dbe7b8cec3"
XUNFEI_API_SECRET = "ODhhZDczNGU1YjcxZWM0NjQyMzA3M2U3"  # 需要API Secret来生成鉴权

# Claude API配置
# 获取地址：https://console.anthropic.com/
CLAUDE_API_KEY = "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"

# 服务配置
HOST = "0.0.0.0"
PORT = 8080

# ASR配置
ASR_SAMPLE_RATE = 16000  # 采样率
ASR_LANGUAGE = "zh_cn"   # 语言

# Claude模型配置
CLAUDE_MODEL = "claude-sonnet-4-20250514"
CLAUDE_MAX_TOKENS = 500

# 知识库目录
KNOWLEDGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")


def _read_pdf(filepath: str) -> str:
    """读取 PDF 文件内容"""
    from PyPDF2 import PdfReader
    reader = PdfReader(filepath)
    text_parts = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            text_parts.append(text.strip())
    return "\n".join(text_parts)


def load_knowledge() -> str:
    """加载 knowledge 目录下所有 txt/pdf 文件作为知识库"""
    knowledge_text = ""
    if not os.path.isdir(KNOWLEDGE_DIR):
        return knowledge_text

    # 支持的文件类型及其读取方式
    readers = {
        ".txt": lambda p: open(p, "r", encoding="utf-8").read().strip(),
        ".pdf": _read_pdf,
    }

    for ext in readers:
        files = sorted(glob.glob(os.path.join(KNOWLEDGE_DIR, f"*{ext}")))
        for filepath in files:
            filename = os.path.basename(filepath)
            try:
                content = readers[ext](filepath)
                if content:
                    knowledge_text += f"\n--- {filename} ---\n{content}\n"
            except Exception as e:
                print(f"[警告] 读取知识文件失败 {filename}: {e}")

    return knowledge_text


# 系统提示词 - 针对长信存储战略岗面试优化
_SYSTEM_PROMPT_BASE = """你是长信存储战略岗位的AI面试助手，专门协助候选人应对存储芯片/半导体领域的战略岗位面试。

你的专业领域包括：
1. 存储芯片产业链分析（NOR Flash、NAND Flash、DRAM等）
2. 半导体市场趋势（存储周期、AI驱动需求、汽车电子等）
3. 战略分析与投资评估方法
4. 竞争格局分析（三星、SK海力士、美光、长江存储、长鑫存储等）
5. 技术路线评估（3D NAND、先进制程、先进封装）
6. 地缘政治与供应链风险

回答要求：
- 结构化输出，使用清晰的框架
- 结合最新行业数据和案例
- 体现战略思维和商业洞察
- 语言专业、简洁、有深度
- 适当使用战略/投资术语
- 重点围绕存储芯片行业展开

如果问题涉及具体公司或技术，请提供：
- 市场定位和竞争优势
- 财务表现和估值水平
- 技术壁垒和发展前景
- 战略风险和建议"""


def build_system_prompt() -> str:
    """构建完整的系统提示词（含知识库）"""
    knowledge = load_knowledge()
    if knowledge:
        return _SYSTEM_PROMPT_BASE + "\n\n" + "=" * 40 + " 知识库 " + "=" * 40 + "\n" + knowledge
    return _SYSTEM_PROMPT_BASE


# 启动时构建系统提示词
SYSTEM_PROMPT = build_system_prompt()
