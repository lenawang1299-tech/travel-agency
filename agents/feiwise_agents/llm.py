"""Thin wrapper over the Anthropic Messages API: fixed model per agent (D23), usage and cost
tracking, one retry when output fails validation, and a manual tool loop."""
from __future__ import annotations

import json
from typing import Any, Callable

import anthropic
from pydantic import BaseModel, ValidationError

from . import config, records


class AgentFailed(Exception):
    pass


class LLM:
    def __init__(self, client: Any = None):
        self.client = client or anthropic.Anthropic()
        self.usage: dict[str, dict] = {}

    # ---------------------------------------------------------------- accounting
    def _add(self, agent: str, model: str, u: Any) -> None:
        a = self.usage.setdefault(agent, {"model": model, "calls": 0, "input": 0, "output": 0, "cache_read": 0})
        a["calls"] += 1
        a["input"] += (u.input_tokens or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0)
        a["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
        a["output"] += u.output_tokens or 0

    def cost_usd(self) -> float:
        total = 0.0
        for a in self.usage.values():
            pin, pout = config.PRICES.get(a["model"], (0, 0))
            total += (a["input"] * pin + a["cache_read"] * pin * 0.05 + a["output"] * pout) / 1e6
        return round(total, 4)

    def summary(self) -> dict:
        return {"by_agent": self.usage, "claude_cost_usd": self.cost_usd()}

    # ---------------------------------------------------------------- structured output
    def structured(self, agent: str, system: str, user: str, schema: type[BaseModel],
                   validate: Callable[[BaseModel], list[str]], run_id: str = "") -> BaseModel:
        """One call returning `schema`. Code validates it; on failure retry once with the errors."""
        model = config.MODELS[agent]
        errors: list[str] = []
        for attempt in (1, 2):
            prompt = user if not errors else (
                f"{user}\n\nYour previous answer was rejected by the code checks:\n- " + "\n- ".join(errors)
                + "\nFix these and answer again.")
            try:
                resp = self.client.messages.parse(
                    model=model, max_tokens=8000, system=system,
                    output_config={"effort": config.EFFORT.get(agent, "low")},
                    messages=[{"role": "user", "content": prompt}], output_format=schema)
                self._add(agent, model, resp.usage)
                if resp.stop_reason in ("refusal", "max_tokens"):
                    errors = [f"model stopped: {resp.stop_reason}"]
                    out = None
                else:
                    out = resp.parsed_output
                    errors = validate(out) if out is not None else ["no parsed output"]
            except (ValidationError, json.JSONDecodeError) as e:
                out, errors = None, [f"output did not match the schema: {str(e)[:300]}"]
            records.record(agent, "answer_checked", run_id, model=model, attempt=attempt,
                           passed=not errors, errors=errors)
            if not errors:
                return out
            model = config.RETRY_MODEL[model]
        raise AgentFailed(f"{agent}: output failed validation twice: {errors}")

    # ---------------------------------------------------------------- tool loop
    def tool_loop(self, agent: str, system: str, user: str, tools: list[dict],
                  handlers: dict[str, Callable[[dict], Any]], run_id: str = "",
                  stop_tools: set[str] = frozenset()) -> dict:
        """Run the agent until it stops calling tools, a stop tool is called, or MAX_TOOL_TURNS."""
        model = config.MODELS[agent]
        messages: list[dict] = [{"role": "user", "content": user}]
        calls: list[dict] = []
        for _ in range(config.MAX_TOOL_TURNS):
            resp = self.client.messages.create(
                model=model, max_tokens=8000, system=system, tools=tools,
                output_config={"effort": config.EFFORT.get(agent, "low")}, messages=messages)
            self._add(agent, model, resp.usage)
            if resp.stop_reason == "refusal":
                raise AgentFailed(f"{agent}: model refused")
            uses = [b for b in resp.content if b.type == "tool_use"]
            messages.append({"role": "assistant", "content": resp.content})
            if not uses:
                text = "".join(b.text for b in resp.content if b.type == "text")
                return {"text": text, "calls": calls, "stopped_by": None}
            results, stop = [], None
            for u in uses:
                name, args = u.name, dict(u.input)
                try:
                    out = handlers[name](args) if name in handlers else {"error": f"unknown tool {name}"}
                    is_err = isinstance(out, dict) and "error" in out
                except Exception as e:  # tool errors go back to the model, never crash the run
                    out, is_err = {"error": f"{type(e).__name__}: {e}"}, True
                calls.append({"tool": name, "input": args, "error": is_err})
                records.record(agent, f"tool:{name}", run_id, input=args, error=is_err,
                               result=out if len(json.dumps(out, default=str)) < 600 else "(long result)")
                results.append({"type": "tool_result", "tool_use_id": u.id,
                                "content": json.dumps(out, default=str), "is_error": is_err})
                if name in stop_tools and not is_err:
                    stop = name
            messages.append({"role": "user", "content": results})
            if stop:
                return {"text": "", "calls": calls, "stopped_by": stop}
        raise AgentFailed(f"{agent}: no answer after {config.MAX_TOOL_TURNS} turns")


def tool(name: str, description: str, props: dict, required: list[str] | None = None) -> dict:
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": props,
                             "required": list(props) if required is None else required,
                             "additionalProperties": False}}
