"""The reader's mind on GitHub Copilot's decision models instead of Jev. Same questions, same kind of answers.

Preview since 2026-12-12, names and format may still change: https://github.blog/changelog/2026-12-12-decision-models-in-github-copilot-cli-and-sdk/
"""

import asyncio
import logging
import os
import tempfile
import time

RETRY = {"rateLimited", "overloaded", "timeout", "unavailable"}


def question(name, q):
    """A question as the reader asks Jev -> as Copilot wants it."""
    kind = {"noul": "boolean", "choice": "choice", "score": "score"}[q["type"]]
    out = {"kind": kind, "name": name, "instructions": q["instructions"]}
    if kind == "choice":
        out["options"] = [{"value": value, "description": text} for value, text in q["criteria"].items()]
    if kind == "score":
        out["levels"] = [{"label": str(i), "description": text} for i, text in enumerate(q["criteria"])]
    return out


class CopilotMind:
    def __init__(self, model, at_once=4):
        self.model, self.tokens, self.retries, self.gate = model, 0, 0, asyncio.Semaphore(at_once)
        self.pause_until = 0.0  # when Copilot says "too many", every question waits, not only the refused one

    async def __aenter__(self):
        from copilot import CopilotClient

        logging.getLogger("copilot").setLevel(logging.CRITICAL)  # else a page of errors for every "too many", which is retried anyway

        os.environ.pop("COPILOT_CLI_PATH", None)  # set inside Copilot, but the SDK needs the runtime it brings itself
        # The runtime that SDK 1.0.35 brings along still has decision models switched off.
        flags = ",".join(filter(None, [os.environ.get("COPILOT_CLI_ENABLED_FEATURE_FLAGS"), "DECISIONS_API"]))
        self.client = CopilotClient(working_directory=tempfile.mkdtemp(), env={**os.environ, "COPILOT_CLI_ENABLED_FEATURE_FLAGS": flags})
        await self.client.start()
        return self

    async def __aexit__(self, *_):
        await self.client.stop()

    async def models(self):
        return (await self.client._client.request("models.list", {})).get("decisionModels", [])

    async def ask(self, state, questions, picture=None):
        from copilot._jsonrpc import JsonRpcError

        if picture:
            raise ValueError("Copilot's decision models can't look at pictures")
        body = {"model": self.model, "context": {"kind": "json", "value": state}, "timeoutMs": 30000,
                "questions": [question(name, q) for name, q in questions.items()]}
        for attempt in range(6):
            try:
                async with self.gate:
                    while (wait := self.pause_until - time.monotonic()) > 0:
                        await asyncio.sleep(wait)
                    got = await self.client._client.request("decisions.ask", body)
                break
            except JsonRpcError as e:
                data = e.data or {}
                if data.get("kind") not in RETRY or attempt == 5:
                    raise RuntimeError(f"{self.model}: {data or e}") from e
                self.retries += 1
                self.pause_until = max(self.pause_until, time.monotonic() + (data.get("retryAfterMs") or 2000 * 2**attempt) / 1000)
        usage = got.get("usage") or {}
        self.tokens += usage.get("inputTokens", 0) + usage.get("outputTokens", 0)
        return {a["name"]: self.answer(a) for a in got["answers"]}

    @staticmethod
    def answer(a):
        if a["kind"] == "refused":
            raise RuntimeError(f"the model refused to answer {a['name']!r}")
        return a[{"boolean": "probability", "choice": "value", "score": "score"}[a["kind"]]]
