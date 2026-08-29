from abc import ABC, abstractmethod
from typing import Dict, Any, List

class ITool(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        pass

    @property
    @abstractmethod
    def parameters_schema(self) -> Dict[str, Any]:
        """
        JSON Schema of the tool parameters for function calling.
        """
        pass

    @abstractmethod
    async def execute(self, arguments: Dict[str, Any]) -> str:
        """
        Run the tool logic with the provided arguments and return execution result as a string.
        """
        pass

class IToolRegistry(ABC):
    @abstractmethod
    def register_tool(self, tool: ITool) -> None:
        pass

    @abstractmethod
    def get_tool(self, name: str) -> ITool:
        pass

    @abstractmethod
    def list_tools(self) -> List[ITool]:
        pass

    @abstractmethod
    async def execute_tool(self, name: str, arguments: Dict[str, Any]) -> str:
        pass
