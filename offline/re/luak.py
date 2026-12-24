"""luak.py <file-glob> [func-regex]  - in than ham Lua (mac dinh processKEvent), bo dong rong/print/comment."""
import sys, glob, re, os
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.environ.get('HTMT_TEXTASSETS', os.path.normpath(os.path.join(HERE, '..', '..', 'textassets')))
pat = re.compile(sys.argv[2] if len(sys.argv) > 2 else r'processKEvent')
for f in sorted(glob.glob(os.path.join(T, sys.argv[1]))):
    L = open(f, encoding='utf-8', errors='replace').read().split('\n')
    i = 0
    while i < len(L):
        if re.match(r'\s*function\s+\S*' , L[i]) and pat.search(L[i]):
            print('#####', os.path.basename(f), i + 1)
            depth = 0
            j = i
            while j < len(L):
                s = re.sub(r'--.*', '', L[j])
                if s.strip() and 'print(' not in s and 'printCS' not in s and 'LuaConsole' not in s:
                    print(s.rstrip())
                depth += len(re.findall(r'\b(function|then|do)\b', s)) - len(re.findall(r'\bend\b', s))
                depth -= len(re.findall(r'\belseif\b', s))
                if j > i and depth <= 0: break
                j += 1
            i = j
        i += 1
