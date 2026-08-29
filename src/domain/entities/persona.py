from dataclasses import dataclass, field
from typing import List

@dataclass
class Persona:
    key: str
    name: str
    role_description: str
    system_prompt: str
    allowed_tools: List[str] = field(default_factory=list)

    def is_tool_allowed(self, tool_name: str) -> bool:
        return tool_name in self.allowed_tools
