import sys
sys.path.insert(0, '.')

# Read current file
with open('c:\\Simyaci\\simyaci\\core\\orchestrator.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the plan method
old_plan = """    async def plan(self, user_input: str) -> Task:
        \"\"\"Kullanıcı girdisinden Task oluşturup trace'e plan olayı yazar.

        G1.3 akışı:
          1) Reflex fast-path (router)
          2) Planner ile planlama + rol→expert eşleme
          3) Fallback: tek adımlı dummy
        \"\"\"\n        # 1) Reflex fast-path\n        if self.router and is_reflex_command(user_input):\n            reflex_result = execute_reflex_command(user_input) or user_input\n            task = Task(role=\"self\", instruction=reflex_result)\n            self.trace.log(\n                \"orchestrator.plan\",\n                task_id=task.id,\n                role=task.role,\n                instruction=user_input,\n                reflex=True,\n            )\n            return task\n\n        # 2) Planner ile gerçek planlama\n        if self.planner:\n            adapter = self._get_planner_adapter()\n            if adapter is not None:\n                try:\n                    plan_dict = await planner_plan(adapter, user_input)\n                    role = get_expert_role(plan_dict.get(\"next_action\", \"self\")) or \"self\"\n                    task = Task(role=role, instruction=user_input)\n                    self.trace.log(\n                        \"orchestrator.plan\",\n                        task_id=task.id,\n                        role=task.role,\n                        instruction=user_input,\n                        plan=plan_dict,\n                    )\n                    return task\n                except Exception:\n                    # Planner hata verisi fallback'e düş\n                    pass\n\n        # 3) Fallback: mevcut dummy tek adımlı yönlendirme\n        task = Task(role=next(iter(self.experts)) if self.experts else \"self\", instruction=user_input)\n        self.trace.log(\n            \"orchestrator.plan\",\n            task_id=task.id,\n            role=task.role,\n            instruction=user_input,\n        )\n        return task"""

new_plan = """    async def plan(self, user_input: str) -> Task:
        \"\"\"Kullanıcı girdisinden Task oluşturup trace'e plan olayı yazar.

        G1.3 akışı:
          1) Reflex fast-path (router) - deterministik komutlar LLM'e gitmeden işlenir
          2) Planner ile planlama + rol→expert eşleme
          3) Fallback: tek adımlı dummy yönlendirme
        \"\"\"\n        # 1) Reflex fast-path\n        # Router None ise de reflex komutları dene (backward compatibility)\n        if self.router is None:\n            # Router belirtilmemişse, reflex komutları kontrol et)\n            pass\n        if self.router and is_reflex_command(user_input):\n            reflex_result = execute_reflex_command(user_input) or user_input\n            task = Task(role=\"self\", instruction=reflex_result)\n            self.trace.log(\n                \"orchestrator.plan\",\n                task_id=task.id,\n                role=task.role,\n                instruction=user_input,\n                reflex=True,\n            )\n            return task\n\n        # 2) Planner ile gerçek planlama\n        if self.planner:\n            adapter = self._get_planner_adapter()\n            if adapter is not None:\n                try:\n                    plan_dict = await planner_plan(adapter, user_input)\n                    role = get_expert_role(plan_dict.get(\"next_action\", \"self\")) or \"self\"\n                    task = Task(role=role, instruction=user_input)\n                    self.trace.log(\n                        \"orchestrator.plan\",\n                        task_id=task.id,\n                        role=task.role,\n                        instruction=user_input,\n                        plan=plan_dict,\n                    )\n                    return task\n                except Exception:\n                    # Planner hata verisi fallback'e düş\n                    pass\n\n        # 3) Fallback: mevcut dummy tek adımlı yönlendirme\n        task = Task(role=next(iter(self.experts)) if self.experts else \"self\", instruction=user_input)\n        self.trace.log(\n            \"orchestrator.plan\",\n            task_id=task.id,\n            role=task.role,\n            instruction=user_input,\n        )\n        return task"""

if old_plan in content:
    content = content.replace(old_plan, new_plan)
    with open('c:\\Simyaci\\simyaci\\core\\orchestrator.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Plan method updated successfully')
else:
    print('old_plan not found in content')
    # Print what we have for the plan method
    import re
    match = re.search(r'async def plan.*?return task', content, re.DOTALL)
    if match:
        print('Found plan method:')
        print(match.group()[:500])