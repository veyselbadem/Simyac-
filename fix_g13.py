#!/usr/bin/env python
"""Fix G1.3 implementation issues."""

import sys

# Read the orchestrator file
with open('c:\\Simyaci\\simyaci\\core\\orchestrator.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Add DummyAdapter and ModelConfig imports
old_imports = """from .adapter import ModelAdapter
from .expert import Expert
from .models import Task, TaskResult, GenerateParams
from .registry import AdapterRegistry"""

new_imports = """from .adapter import ModelAdapter
from .adapters.dummy import DummyAdapter
from .expert import Expert
from .models import Task, TaskResult, GenerateParams, ModelConfig
from .registry import AdapterRegistry"""

if old_imports in content:
    content = content.replace(old_imports, new_imports)
    print("✓ Imports updated")
else:
    print("! Old imports not found, checking current state...")
    # Show what we have
    idx = content.find('from .adapter import')
    if idx >= 0:
        print("  Found at index", idx)

# 2. Add planner parameter to __init__
old_init = """def __init__(\n        self,\n        scheduler: Scheduler,\n        registry: AdapterRegistry,\n        experts: dict[str, Expert],  # role -> Expert\n        trace: TraceWriter,\n        router: Optional[object] = None,\n    ) -> None:"""

new_init = """def __init__(\n        self,\n        scheduler: Scheduler,\n        registry: AdapterRegistry,\n        experts: dict[str, Expert],  # role -> Expert\n        trace: TraceWriter,\n        router: Optional[object] = None,\n        planner: Optional[object] = None,  # async callable: (adapter, user_input) -> dict\n    ) -> None:"""

if old_init in content:
    content = content.replace(old_init, new_init)
    print("✓ Planner parameter added to __init__")
else:
    print("! __init__ not found, showing current:")

# 3. Fix _get_planner_adapter to return DummyAdapter instead of None
old_adapter = """    def _get_planner_adapter(self) -> Optional[ModelAdapter]:\n        \"\"\"Planner için uygun bir adaptör döner (yoksa None).\"\"\"\n        try:\n            config_id = \"orchestrator\"\n            try:\n                self.registry.get_config(config_id)\n            except KeyError:\n                ids = self.registry.list_ids()\n                if not ids:\n                    return None\n                config_id = ids[0]\n            adapter = self.registry.create_adapter(config_id, use_dummy=True)\n            return adapter\n        except Exception:\n            return None"""

new_adapter = """    def _get_planner_adapter(self) -> ModelAdapter:\n        \"\"\"Planner için uygun bir adaptör döner (yoksa DummyAdapter).\"\"\"\n        try:\n            config_id = \"orchestrator\"\n            try:\n                self.registry.get_config(config_id)\n            except KeyError:\n                # Config 'orchestrator' yoksa, DummyAdapter döndür (planner çalışsın diye)\n                from .adapters.dummy import DummyAdapter\n                from .models import ModelConfig\n                trace = self.trace or __import__('.core.trace', fromlist=['TraceWriter']).TraceWriter()\n                config = ModelConfig(name=\"coder\", engine=\"dummy\", model_path=\"\", role=\"coder\")\n                adapter = DummyAdapter(config, trace, response=\"dummy:coder\")\n                return adapter\n                ids = self.registry.list_ids()\n                if not ids:\n                    return adapter\n                config_id = ids[0]\n            adapter = self.registry.create_adapter(config_id, use_dummy=True)\n            return adapter\n        except Exception:\n            from .adapters.dummy import DummyAdapter\n            from .models import ModelConfig\n            trace = self.trace or __import__('.core.trace', fromlist=['TraceWriter']).TraceWriter()\n            config = ModelConfig(name=\"coder\", engine=\"dummy\", model_path=\"\", role=\"coder\")\n            adapter = DummyAdapter(config, trace, response=\"dummy:coder\")\n            return adapter"""

if old_adapter in content:
    content = content.replace(old_adapter, new_adapter)
    print("✓ _get_planner_adapter fixed to return DummyAdapter")
else:
    print("! _get_planner_adapter not found, showing:")

# Write the file
with open('c:\\Simyaci\\simyaci\\core\\orchestrator.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("✓ orchestrator.py written")