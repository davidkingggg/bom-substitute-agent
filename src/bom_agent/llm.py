"""LLM 解读层（可选增强）：器件归一化、替代理由与风险解读。

设计边界：硬约束判定与参数重算走确定性引擎（matcher/recalc），
LLM 只做文本归一化与解释，避免幻觉选型。无 API key 时自动降级为
离线模式，核心链路仍可复现；配置环境变量后启用：

    BOM_AGENT_LLM_BASE_URL  OpenAI 兼容接口，如 https://api.deepseek.com/v1
    BOM_AGENT_LLM_API_KEY   密钥（只从环境读，不写文件）
    BOM_AGENT_LLM_MODEL     模型名，如 deepseek-chat
"""
from __future__ import annotations

import json
import os
import urllib.request


def llm_configured() -> bool:
    return bool(os.environ.get("BOM_AGENT_LLM_API_KEY"))


def explain_substitute(orig_mpn: str, cand_mpn: str, reasons: list[str],
                       warnings: list[str]) -> str:
    """生成一段替代理由/风险解读；未配置 LLM 时返回模板文本并标注离线。"""
    if not llm_configured():
        parts = [f"{orig_mpn} → {cand_mpn}：" + "；".join(reasons or ["参数满足硬约束"])]
        if warnings:
            parts.append("风险：" + "；".join(warnings))
        return "（离线模板解读）" + "。".join(parts)

    base = os.environ.get("BOM_AGENT_LLM_BASE_URL", "https://api.deepseek.com/v1")
    model = os.environ.get("BOM_AGENT_LLM_MODEL", "deepseek-chat")
    prompt = (
        f"你是硬件工程师。用三句话说明把 {orig_mpn} 替代为 {cand_mpn} 的理由与风险，"
        f"已知匹配理由：{reasons}；已知警告：{warnings}。不要编造参数。")
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
    }).encode()
    req = urllib.request.Request(
        f"{base}/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.environ['BOM_AGENT_LLM_API_KEY']}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
    return data["choices"][0]["message"]["content"].strip()
