"""python _regmod.py <ten_module>  - them module vao game.py (import + register) va server.py (_MODS)."""
import sys
mod = sys.argv[1]
p = 'game.py'; s = open(p, encoding='utf-8').read()
line = [l for l in s.split('\n') if l.startswith('import shop, mail')][0]
if f', {mod}' not in line.split('import', 1)[1].split('#')[0] + ',':
    s = s.replace(line, line + f', {mod}')
    s = s.replace("equip.register(sys.modules[__name__])\n", f"equip.register(sys.modules[__name__])\n{mod}.register(sys.modules[__name__])\n")
    open(p, 'w', encoding='utf-8').write(s)
p = 'server.py'; s = open(p, encoding='utf-8').read()
if f"'{mod}'" not in s:
    s = s.replace("'equip', ", f"'equip', '{mod}', "); open(p, 'w', encoding='utf-8').write(s)
print('ok', mod)
