import os
os.makedirs('C:\\Simyaci\\simyaci\\web\\static', exist_ok=True)
with open('C:\\Simyaci\\simyaci\\web\\static\\index.html', 'w', encoding='utf-8') as f:
    f.write('<!DOCTYPE html>\n<html lang="tr">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1.0">\n<title>Simyacı Web</title>\n<style>\n:root{--bg:#0a0a0f;--bg-secondary:#12121a;--fg:#e8e8f0;--muted:#6b6b80;--accent:#00d4aa;--card:#1a1a24;--border:#2a2a3a}\n</style>\n</head>\n<body><h1>Simyacı Web</h1></body>\n</html>')
print('HTML written successfully')