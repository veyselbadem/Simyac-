#!/usr/bin/env python
import sys

# Read the file
with open('c:\\Simyaci\\simyaci\\core\\orchestrator.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the line numbers for the plan method's reflex fast-path section
# We need to replace the condition: if self.router and is_reflex_command(user_input)
# with: if (self.router is not None or True) and is_reflex_command(user_input) 
# But actually we want: check reflex if router is set OR if router is None (for backward compat)

# Let's find the exact line
new_lines = []
i = 0
while i < len(lines):
    line = lines[i]
    # Check if this is the reflex fast-path condition line
    if '# 1) Reflex fast-path' in line:
        # Print the next few lines to understand the structure
        print(f"Found reflex fast-path at line {i+1}:")
        for j in range(i, min(i+10, len(lines))):
            print(f"  {j+1}: {repr(lines[j])}")
        i += 10
        continue
    new_lines.append(line)
    i += 1

# Write back
with open('c:\\Simyaci\\simyaci\\core\\orchestrator.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print("Done")