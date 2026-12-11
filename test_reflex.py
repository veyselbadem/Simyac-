from simyaci.core.router import is_reflex_command, execute_reflex_command

print("is_reflex_command('pytest'):", is_reflex_command("pytest"))
print("is_reflex_command('git status'):", is_reflex_command("git status"))
print("is_reflex_command('git diff'):", is_reflex_command("git diff"))
print("is_reflex_command('hello'):", is_reflex_command("hello"))

print("\nexecute_reflex_command('pytest'):", execute_reflex_command("pytest"))
print("execute_reflex_command('git status'):", execute_reflex_command("git status"))
print("execute_reflex_command('git diff'):", execute_reflex_command("git diff"))
print("execute_reflex_command('hello'):", execute_reflex_command("hello"))