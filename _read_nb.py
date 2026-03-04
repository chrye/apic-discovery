import json
with open(r'c:\Git\AZ\apic-discovery\labs\mcp-from-api\demo.ipynb', encoding='utf-8') as f:
    nb = json.load(f)
cells = nb['cells']
print(f'Total cells: {len(cells)}')
for i, c in enumerate(cells):
    src = c['source']
    first_line = src[0][:120].strip() if src else '(empty)'
    print(f'Cell {i:3d}: {c["cell_type"]:10s} | {first_line}')
