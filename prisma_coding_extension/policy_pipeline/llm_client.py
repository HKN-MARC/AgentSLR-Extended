# -*- coding: utf-8 -*-
"""
llm_client.py — OpenRouter 统一 LLM 调用封装（与 ..\llm_client.py 完全一致）

政策编码流水线与文献编码流水线各自持有一份本文件（内容相同），是为了让两条
流水线的 `import common` 分别解析到各自目录下的 common.py，互不干扰、可独立
调整配置（例如未来想给政策流水线换模型，只改 policy_pipeline\coding_config.json
即可，不影响文献流水线）。

- 单一密钥来源：从 AgentSLR 的 config.json 读取 openrouter_api_key + base_url
- 双角色模型：primary（主 AI=claude，初始编码）/ secondary（辅助 AI=gpt，批判复核）
- 内置：超时、指数退避重试、请求限流、token 用量与成本累计统计

依赖：pip install openai
"""
import os
import json
import time

from openai import OpenAI

import common


class LLMClient:
    def __init__(self, config=None):
        cfg = config or common.load_coding_config()
        self.cfg = cfg

        # 从 AgentSLR config.json 取密钥与 base_url（单一密钥来源）。
        # agentslr_config_path 若为相对路径，按 coding_config.json 所在目录解析。
        agentslr_path = cfg['agentslr_config_path']
        if not os.path.isabs(agentslr_path):
            agentslr_path = os.path.normpath(
                os.path.join(os.path.dirname(common.CODING_CONFIG), agentslr_path)
            )
        with open(agentslr_path, encoding='utf-8') as f:
            agentslr = json.load(f)
        api_key  = os.environ.get('OPENROUTER_API_KEY') or agentslr.get('openrouter_api_key')
        base_url = agentslr.get('base_url', 'https://openrouter.ai/api/v1')
        if not api_key or api_key.startswith('YOUR_'):
            raise RuntimeError(f'未找到有效的 openrouter_api_key（检查 {agentslr_path}）')

        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=cfg.get('request_timeout_sec', 240),
        )

        self.primary_model   = cfg.get('primary_model',   'anthropic/claude-sonnet-4.6')
        self.secondary_model = cfg.get('secondary_model', 'openai/gpt-5.4')
        self.temperature     = cfg.get('temperature', 0.1)
        self.max_retries     = cfg.get('max_retries', 4)
        self.backoff         = cfg.get('retry_backoff_sec', 5)
        self.rate_sleep      = cfg.get('rate_sleep_sec', 0.5)

        # 用量统计
        self.usage = {}  # model -> {'calls','prompt_tokens','completion_tokens'}

    # ── 底层：单次带重试的调用 ────────────────────────────────────────
    def chat(self, system_prompt, user_msg, model, max_tokens):
        last_err = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.client.chat.completions.create(
                    model=model,
                    messages=[
                        {'role': 'system', 'content': system_prompt},
                        {'role': 'user',   'content': user_msg},
                    ],
                    temperature=self.temperature,
                    max_tokens=max_tokens,
                    extra_headers={
                        'HTTP-Referer': 'https://agentslr.local',
                        'X-Title': 'AgentSLR PRISMA Coding (Policy)',
                    },
                )
                text = resp.choices[0].message.content or ''
                self._track(model, getattr(resp, 'usage', None))
                time.sleep(self.rate_sleep)
                return text
            except Exception as e:  # 网络/限流/服务端错误统一重试
                last_err = e
                wait = self.backoff * attempt
                print(f'    [重试 {attempt}/{self.max_retries}] {model} 调用失败: '
                      f'{type(e).__name__}: {e} → {wait}s 后重试')
                time.sleep(wait)
        raise RuntimeError(f'{model} 连续 {self.max_retries} 次调用失败: {last_err}')

    # ── 语义封装 ──────────────────────────────────────────────────────
    def primary_code(self, system_prompt, user_msg, max_tokens=None):
        mt = max_tokens or self.cfg.get('primary_max_tokens', 4096)
        return self.chat(system_prompt, user_msg, self.primary_model, mt)

    def secondary_review(self, system_prompt, user_msg, max_tokens=None):
        mt = max_tokens or self.cfg.get('secondary_max_tokens', 2048)
        return self.chat(system_prompt, user_msg, self.secondary_model, mt)

    # ── 用量统计 ──────────────────────────────────────────────────────
    def _track(self, model, usage):
        rec = self.usage.setdefault(
            model, {'calls': 0, 'prompt_tokens': 0, 'completion_tokens': 0})
        rec['calls'] += 1
        if usage is not None:
            rec['prompt_tokens']     += getattr(usage, 'prompt_tokens', 0) or 0
            rec['completion_tokens'] += getattr(usage, 'completion_tokens', 0) or 0

    def print_usage(self):
        print('\n── LLM 用量统计 ──')
        for model, r in self.usage.items():
            print(f'  {model}: {r["calls"]} 次调用 | '
                  f'输入 {r["prompt_tokens"]} tok | 输出 {r["completion_tokens"]} tok')


if __name__ == '__main__':
    # 连通性自检：分别 ping 主/辅模型
    c = LLMClient()
    print(f'主模型 : {c.primary_model}')
    print(f'辅模型 : {c.secondary_model}')
    print('\n[主AI] 测试调用...')
    print('  →', c.primary_code('你是测试助手，只回复一个词。', '请回复：主模型OK').strip())
    print('[辅AI] 测试调用...')
    print('  →', c.secondary_review('你是测试助手，只回复一个词。', '请回复：辅模型OK').strip())
    c.print_usage()
