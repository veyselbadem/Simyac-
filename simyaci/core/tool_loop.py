"""ToolLoop: invoke tools via ToolRegistry, log with TraceWriter, max 10 steps."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..tools.base import ToolResult, Tool


class ToolLoop:
    """Run a bounded sequence of tool calls via ToolRegistry.

    - Uses a ToolRegistry to validate and execute tools.
    - Max 10 steps (iterations) to prevent runaway loops.
    - Each step is logged via TraceWriter if available.
    - Returns the final ToolResult and a step-by-step log.
    """

    MAX_STEPS = 10

    def __init__(self, registry: ToolRegistry, trace: Any | None = None) -> None:
        self.registry = registry
        self.trace = trace

    async def run(
        self,
        initial_name: str,
        initial_args: dict[str, Any],
        *,
        step_callback: Optional[
            "Callable[[int, str, dict[str, Any], ToolResult], None]"
        ] = None,
    ) -> Dict[str, Any]:
        """Execute the tool loop starting with *initial_name*.

        Args:
            initial_name: name of the first tool to run
            initial_args: args dict for the first tool
            step_callback: optional callback(step, tool_name, args, result)

        Returns:
            {
                "final_result": ToolResult,
                "steps": List[Dict[str, Any]],  # {step, tool, args, result}
            }
        """
        steps: List[Dict[str, Any]] = []
        name: str = initial_name
        args: dict[str, Any] = dict(initial_args)

        for step in range(1, self.MAX_STEPS + 1):
            # Validate and execute via registry
            result = await self.registry.validate_and_execute(name, args)
            step_entry: Dict[str, Any] = {
                "step": step,
                "tool": name,
                "args": dict(args),
                "result": result,
            }
            steps.append(step_entry)

            # Log via TraceWriter if available
            if self.trace is not None:
                try:
                    self.trace.log(
                        "tool.loop.step",
                        step=step,
                        tool=name,
                        args=dict(args),
                        result_ok=result.ok,
                        result_error=result.error,
                    )
                except Exception:
                    pass

            # Call user callback if provided
            if step_callback is not None:
                try:
                    step_callback(step, name, args, result)
                except Exception:
                    pass

            # Stop if the tool reports ok=False, or if we should terminate
            if not result.ok:
                return {"final_result": result, "steps": steps}

            # TODO: In a full implementation, inspect result.output to decide
            # the next tool/graph transition.  For now we stop after one step.
            # If you need multi-step loops, wire the output to the next args.
            break

        # Max steps reached
        return {"final_result": result, "steps": steps}