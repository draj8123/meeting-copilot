from typing import Dict, List, Any
from src.application.interfaces.tool_registry import ITool, IToolRegistry
from src.infrastructure.logger import get_logger

logger = get_logger("ToolRegistry")

class ToolRegistry(IToolRegistry):
    def __init__(self):
        self._tools: Dict[str, ITool] = {}

    def register_tool(self, tool: ITool) -> None:
        if tool.name in self._tools:
            logger.warning(f"Overwriting already registered tool: {tool.name}")
        self._tools[tool.name] = tool
        logger.info(f"Registered tool: {tool.name}")

    def get_tool(self, name: str) -> ITool:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' is not registered.")
        return self._tools[name]

    def list_tools(self) -> List[ITool]:
        return list(self._tools.values())

    async def execute_tool(self, name: str, arguments: Dict[str, Any]) -> str:
        try:
            tool = self.get_tool(name)
            logger.info(f"Executing tool '{name}' with arguments: {arguments}")
            result = await tool.execute(arguments)
            return result
        except KeyError as ke:
            logger.error(f"Execution failed. Tool not found: {name}")
            return f"Error: Tool '{name}' not found."
        except Exception as e:
            logger.error(f"Error executing tool '{name}': {e}")
            return f"Error during tool execution: {str(e)}"
