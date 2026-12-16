#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# SPDX-FileCopyrightText: 2026 The Jamoma Group, http://jamoma.org
"""Does every Max message handler take what Max sends it? One file, no imports of its own, for
every Max project (2026-12-16: LitterPower's check joined with JamomaCore's check_methods.py;
copies in the other projects, keep them the same).

    check_method_types.py [-v] [--short-argc-ok] [--none-ok] FOLDER_OR_FILE...
    check_method_types.py --self-test

Max calls a handler with the types it was registered with, whatever the (method) cast hides
from the compiler: A_FLOAT/A_DEFFLOAT arrive as a double, A_LONG/A_DEFLONG as t_atom_long,
A_SYM as a pointer, A_GIMME as (symbol, long count, atoms). Checked for class_addmethod, class_new
and LitterPower's LitterAdd.../LitterSetupClass. ERROR:
  - a parameter of another kind. Found: Litter Power's "rel", A_DEFFLOAT with a handler that took
    a float, so it read half of a double (rel 0.5 arrived as 0); lp.chichi's inlet, A_FLOAT with
    an integer handler (garbage); lp.crabelms' "set", A_FLOAT with a list handler (crash);
  - more parameters than Max passes (garbage), or fewer than registered (values lost);
  - a message with more than one typed float: did nothing in Max 9 on Windows (jcom.ramp~, user's
    test 2026-12-13); read it with A_GIMME;
  - A_GIMME with a short or int count (a warning with --short-argc-ok);
  - a type list without its closing 0 (class_addmethod reads past its arguments);
  - a method Max calls itself (save, notify, assist, dsp64, ...) that is not A_CANT; bang, int,
    float, list or anything as A_CANT (typed calls do not reach it);
  - the 32-bit "dsp", dsp_add(), dsp_addv(): Max 9 calls only "dsp64";
  - common symbols (_sym_...) in a file with ext_main that never calls common_symbols_init().
WARN: A_LONG into a long or int (above 2^31 cut off on Windows); shown with -v, always counted.
Min-API messages are typed by the compiler; raw class_addmethod calls in Min projects are not.
Sources are read as written: both branches of an #if. Exit code 1 for errors, 2 for wrong usage or
if nothing is registered (a wrong folder?); --none-ok for projects that only use the Min-API.
"""
import os, re, sys

FLOATS = {'A_FLOAT', 'A_DEFFLOAT'}
INTS = {'A_LONG', 'A_DEFLONG'}
SYMS = {'A_SYM', 'A_DEFSYM'}
POINTERS = SYMS | {'A_OBJ'}
# Methods Max calls itself, with C arguments
CALLED_BY_MAX = set('''save jsave appendtodictionary notify assist inletinfo dblclick dsp64 paint mousedown
    mouseup mousedrag mouseenter mouseleave mousemove mousewheel key keyfilter focusgained focuslost oksize
    getdrawparams patcherview_vis patcherview_invis getvalueof setvalueof preset edclose okclose fileusage
    stdargs acant savestate loadbang closebang attr_modified documentation quickref connectupdate linenotify
    subpatcher parentpatcher'''.split())
PLAIN = {'bang', 'int', 'float', 'list', 'anything'}
SKIP_DIRS = {'.git', 'build', 'max-sdk', 'max-sdk-base', 'c74support', 'min-api', 'min-devkit', 'node_modules',
             '__pycache__'}                             # Cycling '74's own code and generated files
CAST = r'(?:\(\s*(?:\w+::)*method\s*\)|reinterpret_cast\s*<\s*(?:\w+::)*method\s*>\s*)'


def strip_comments(s):
    """Comments and #if 0 blocks out, line numbers kept."""
    def blank(m):
        t = m.group(0)
        return t if t[0] in '"\'' else '\n' * t.count('\n') or ' '
    s = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/', blank, s, flags=re.S)
    return re.sub(r'^[ \t]*#[ \t]*if[ \t]+0\b(?:(?!^[ \t]*#[ \t]*(?:if|endif|else)).)*?^[ \t]*#[ \t]*endif[^\n]*',
                  lambda m: '\n' * m.group(0).count('\n'), s, flags=re.S | re.M)


def split_args(text):
    out, depth, cur = [], 0, ''
    for ch in text:
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
            continue
        depth += (ch in '([') - (ch in ')]')
        cur += ch
    return out + [cur.strip()] if cur.strip() else out


def balanced(code, start):
    """Text between the parenthesis at start and its partner."""
    depth, k = 0, start
    while k < len(code):
        depth += (code[k] == '(') - (code[k] == ')')
        if depth == 0:
            return code[start + 1:k]
        k += 1
    return ''


def kind(param):
    if '*' in param or '[' in param or '&' in param:
        return 'pointer'
    words = [w for w in re.findall(r'\w+', re.sub(r'\b(?:c74|max|min|std)\s*::', '', param))
             if w not in ('const', 'register', 'struct', 'enum')]
    if not words:
        return 'none'
    if words[0] in ('float', 't_float', 'float_t', 'TTFloat32'):
        return 'float'
    if words[0] in ('double', 't_atom_float', 't_double', 'double_t', 'TTFloat64'):
        return 'double'
    if words[0] == 'method' or words[0].endswith('Ptr'):    # SymbolPtr, AtomPtr, ...
        return 'pointer'
    return 'int'


def params(code, name):
    """Parameters (text) of the function name, from its definition or else its prototype."""
    found = None
    for m in re.finditer(r'(?<![\w.>])%s\s*\(' % re.escape(name), code):
        inner = balanced(code, m.end() - 1)
        after = code[m.end() + len(inner) + 1:].lstrip()[:1]
        before = re.sub(r'(\w+\s*::\s*)+$', '', code[:m.start()][-200:]).rstrip()
        if after not in ('{', ';') or not (before[-1:].isalnum() or before[-1:] in ('*', '_', '&')) \
                or re.search(r'\b(return|else)$', before):
            continue                                    # a call, not a declaration
        got = split_args(inner)
        got = [] if got == ['void'] else got
        if after == '{':
            return got
        if found is None:                               # an empty list is an answer too
            found = got
    return found


def compare(types, got, message, short_argc):
    """(level, text) for registered argument types and the handler's parameters (after the object)."""
    if message and sum(t in FLOATS for t in types) > 1:
        yield 'ERROR', 'more than one typed float: did nothing in Max 9 on Windows, use A_GIMME'
        return
    want = []
    for t in types:
        want += (['double'] if t in FLOATS else ['int'] if t in INTS else ['pointer'] if t in POINTERS
                 else ['pointer', 'int', 'pointer'] if t == 'A_GIMME' else [])
    if len(got) > len(want):
        yield 'ERROR', 'takes %d value(s), Max passes %d' % (len(got), len(want))
        return
    for k, (w, g) in enumerate(zip(want, got)):
        if w != kind(g):
            yield 'ERROR', 'parameter %d is "%s" (%s), Max passes %s' % (k + 1, g, kind(g), w)
            return
    if types == ['A_GIMME']:
        if len(got) > 1 and re.match(r'(unsigned\s+)?(short|int|t_u?int16|t_u?int32)\b', got[1]):
            yield short_argc, 'A_GIMME but the count is "%s", Max passes long' % got[1]
        return
    if len(got) < len(want):
        yield 'ERROR', 'takes only %d of %d registered value(s)' % (len(got), len(want))
    for w, g in zip(want, got):
        if w == 'int' and not re.match(r'(const\s+)?(\w+::)*(t_atom_long|t_ptr_u?int|TTU?Int64|'
                                       r'(unsigned )?long long|u?int64_t|t_u?int64)\b', g):
            yield 'WARN', 'A_LONG but the parameter is "%s", Max passes t_atom_long' % g


def check_code(code, others='', short_argc='ERROR'):
    """Problems (level, line, text), number of handlers checked, handlers not found. `others`:
    further code in which the handlers may be defined."""
    problems, n, missing = [], 0, []
    for m in re.finditer(r'\b(class_addmethod|class_new|LitterSetupClass|LitterSetupClassGimme|'
                         r'LitterAdd(?:Bang|Int|Float|Mess\d|Gimme|Cant))\s*\(', code):
        args, call = split_args(balanced(code, m.end() - 1)), m.group(1)
        at = {'class_addmethod': 1, 'class_new': 1, 'LitterSetupClass': 3,
              'LitterSetupClassGimme': 3}.get(call, 0)
        if len(args) <= at or not re.match(CAST, args[at]):
            continue                                    # a prototype or a wrapper's own body
        line = code.count('\n', 0, m.start()) + 1
        func = re.sub(r'^.*::', '', re.sub(CAST, '', args[at]).strip(' ()&'))
        new = at == 3 or call == 'class_new'
        if call == 'LitterSetupClass':
            arr = re.search(r'\b%s\s*\[?\w*\]?\s*=\s*\{([^}]*)\}' % re.escape(args[6]), code)
            if not arr:
                problems.append(('ERROR', line, '%s: argument types of LitterSetupClass not found' % func))
                continue
            rest = split_args(arr.group(1))
        elif call in ('LitterSetupClassGimme', 'LitterAddGimme'):
            rest = ['A_GIMME']
        elif call == 'LitterAddCant':
            rest = ['A_CANT']
        elif call in ('LitterAddInt', 'LitterAddFloat', 'LitterAddBang'):
            rest = {'Int': ['A_LONG'], 'Float': ['A_FLOAT'], 'Bang': []}[call[9:]]
        else:
            rest = args[5 if new else at + 2:]
        name = args[at + 1] if not new and len(args) > at + 1 else '' if new else call[9:].lower()
        label = 'new object' if new else name.strip('"')
        types = [t for t in (re.sub(r'^.*::', '', a) for a in rest) if re.fullmatch(r'A_[A-Z]+', t)]
        text = '%s (%s, %s): ' % (label, func, ' '.join(types) or 'no arguments')

        def report(level, what):
            problems.append((level, line, text + what))

        if call in ('class_addmethod', 'class_new') and not (
                rest and re.fullmatch(r'0[lL]?|NULL|nullptr|NIL|A_NOTHING|(\w+::)+A_NOTHING|\(\(void ?\*\) ?0\)',
                                      rest[-1])):
            report('ERROR', 'the type list does not end with 0')
        types = [t for t in types if t != 'A_NOTHING']
        if label == 'dsp' and not new:
            report('ERROR', '32-bit "dsp" is never called by Max 9, use "dsp64"')
            continue
        if not new and label in CALLED_BY_MAX and types != ['A_CANT']:
            report('ERROR', 'Max calls this method itself, it must be A_CANT')
            continue
        if not new and label in PLAIN and types == ['A_CANT']:
            report('ERROR', 'as A_CANT it is not reached by typed calls')
        if 'A_CANT' in types:
            n += 1
            continue
        got = params(code, func)
        if got is None and others:
            got = params(others, func)
        if got is None:
            missing.append((line, '%s (%s)' % (label, func)))       # e.g. a function of the SDK
            continue
        n += 1
        for level, what in compare(types, got if new else got[1:], not new, short_argc):
            report(level, what)
    for m in re.finditer(r'(?<![\w.>])dsp_addv?\s*\(', code):
        problems.append(('ERROR', code.count('\n', 0, m.start()) + 1, '32-bit dsp_add/dsp_addv, use dsp_add64'))
    if re.search(r'\bext_main\s*\(', code) and re.search(r'\b_sym_\w+|\b_common_symbols\s*->', code) \
            and not re.search(r'\bcommon_symbols_init\s*\(', code):
        problems.append(('ERROR', 1, 'uses common symbols (_sym_...) without common_symbols_init(): NULL, crash'))
    return problems, n, missing


def source_files(paths):
    for path in paths:
        if os.path.isfile(path):
            yield path
        for base, dirs, names in os.walk(path):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for n in sorted(names):
                if n.endswith(('.c', '.cpp', '.cc', '.h', '.hpp', '.mm')):
                    yield os.path.join(base, n)


def self_test():
    cases = [                                           # code, number of errors
        ('void F(tObj*, float); void m(){class_addmethod(c, (method) F, "rel", A_DEFFLOAT, 0);}', 1),
        ('void F(tObj*, double); void m(){class_addmethod(c, (method) F, "rel", A_DEFFLOAT, 0);}', 0),
        ('void F(tObj* me, double v) { } void m(){class_addmethod(c, (method) F, "ft1", A_LONG, 0);}', 1),
        ('void F(tObj* me, t_uint32 v) { } void m(){class_addmethod(c, (method)F, "in1", A_FLOAT, 0);}', 1),
        ('void F(tObj* me, long v) { } void m(){class_addmethod(c, (method) F, "in1", A_LONG, 0);}', 0),
        ('void F(tObj*, t_symbol*, short, t_atom*); void m(){class_addmethod(c, (method) F, "set", A_FLOAT, 0);}', 1),
        ('void F(tObj*, t_symbol*, long, t_atom*); void m(){class_addmethod(c, (method) F, "set", A_GIMME, 0);}', 0),
        ('void F(tObj*, double, double); void m(){class_addmethod(c, (method) F, "set", A_FLOAT, A_FLOAT, 0);}', 1),
        ('void F(tObj*, double); void m(){class_addmethod(c, (method) F, "reset", 0);}', 1),
        ('void F(tObj*); void m(){class_addmethod(c, (method) F, "reset", 0);}', 0),
        ('void* N(double, long); void m(){class_new("x", (method) N, 0, 8, 0, A_DEFFLOAT, A_DEFLONG, 0);}', 0),
        ('void F(tObj*, SymbolPtr, long, AtomPtr); void m(){LitterAddGimme((method) F, "list");}', 0),
        ('void F(tObj*, double); void m(){LitterAddMess1((method) F, "ft1", A_LONG);}', 1),
        ('void* N(float); void m(){class_new("x", (method) N, 0, 8, 0, A_DEFFLOAT, 0);}', 1),
        ('void F(t* x, float v) { } void m(){c74::max::class_addmethod(c, reinterpret_cast<c74::max::method>(&F), '
         '"float", c74::max::A_FLOAT, 0);}', 1),
        ('void F(t* x, double v) { } void m(){class_addmethod(c, reinterpret_cast<method>(F), "float", A_FLOAT, 0);}\n'
         '// class_addmethod(c, (method) F, "int", A_LONG, 0);\n', 0),
        ('void* N(void); void m(){class_new("x", (method) N, 0, 8, 0, A_NOTHING, 0);}', 0),
        ('void F(t* x) { } void m(){class_addmethod(c, (method) F, "in1", A_LONG, 0);}', 1),
        ('void F(t* x, t_symbol* s, short n, t_atom* v) { } void m(){class_addmethod(c, (method) F, "list", A_GIMME, 0);}', 1),
        ('void F(t* x, t_symbol* s, long n, t_atom* v) { } void m(){class_addmethod(c, (method) F, "list", A_GIMME, 0L);}', 0),
        ('void F(t* x, double v) { } void m(){class_addmethod(c, (method) F, "float", A_FLOAT);}', 1),
        ('void F(t* x, void* d) { } void m(){class_addmethod(c, (method) F, "save", A_GIMME, 0);}', 1),
        ('void F(t* x, void* d) { } void m(){class_addmethod(c, (method) F, "save", A_CANT, 0);}', 0),
        ('void F(t* x) { } void m(){class_addmethod(c, (method) F, "bang", A_CANT, 0);}', 1),
        ('void F(t* x, void* p, short* n) { } void m(){class_addmethod(c, (method) F, "dsp", A_CANT, 0);}', 1),
        ('void D(t* x) { dsp_add(P, 2, x, n); } void F(t* x) { } void m(){class_addmethod(c, (method) F, "bang", 0);}', 1),
        ('void F(t* x) { y = _sym_float32; } void ext_main(void* r){class_addmethod(c, (method) F, "bang", 0);}', 1),
        ('void F(t* x) { y = _sym_float32; } void ext_main(void* r){common_symbols_init(); '
         'class_addmethod(c, (method) F, "bang", 0);}', 0),
        ('void t::F(t* x, float v) { } void m(){class_addmethod(c, (method) t::F, "float", A_FLOAT, 0);}', 1),
    ]
    wrong = 0
    for code, expect in cases:
        problems, n, _ = check_code(strip_comments(code))
        if sum(p[0] == 'ERROR' for p in problems) != expect or n > 1 or (n != 1 and not expect):
            wrong += 1
            print('WRONG (%s, %d checked): %s' % (problems, n, code))
    # A handler of the same name in another file must not be taken when the own one has no parameters
    problems, _, _ = check_code('void* N(void) { } void m(){class_new("x", (method) N, 0, 8, 0, 0);}',
                                'void* N(long nn) { }')
    if problems:
        wrong += 1
        print('WRONG (took the other file\'s function): %s' % problems)
    print('self-test: %d examples, %d wrong' % (len(cases) + 1, wrong))
    return 1 if wrong else 0


def main():
    args = sys.argv[1:]
    if args == ['--self-test']:
        return self_test()
    flags, paths = {a for a in args if a in ('-v', '--short-argc-ok', '--none-ok')}, [a for a in args if a[:1] != '-']
    if not paths or len(flags) + len(paths) != len(args) or not all(map(os.path.exists, paths)):
        print('usage: check_method_types.py [-v] [--short-argc-ok] [--none-ok] FOLDER_OR_FILE... | '
              '--self-test', file=sys.stderr)
        return 2
    codes = {}
    for f in source_files(paths):
        with open(f, encoding='utf-8', errors='replace') as h:
            codes[f] = strip_comments(h.read())
    handlers = lost = 0
    count = {'ERROR': 0, 'WARN': 0}
    for f, code in codes.items():
        if not re.search(r'\b(class_addmethod|class_new|dsp_addv?|Litter\w+)\s*\(', code):
            continue
        # A handler may be defined in another file of the same folder
        near = '\n'.join(c for g, c in codes.items()
                         if g != f and os.path.dirname(g) == os.path.dirname(f))
        problems, n, missing = check_code(code, near, 'WARN' if '--short-argc-ok' in flags else 'ERROR')
        handlers += n
        lost += len(missing)
        for level, line, text in problems:
            count[level] += 1
            if level == 'ERROR' or '-v' in flags:
                print('%-5s %s:%d: %s' % (level, f, line, text))
        for line, text in missing if '-v' in flags else []:
            print('note  %s:%d: %s: handler not found, not checked' % (f, line, text))
    print('%d files, %d handlers: %d error(s), %d warning(s), %d handler(s) not found'
          % (len(codes), handlers, count['ERROR'], count['WARN'], lost))
    return 1 if count['ERROR'] else 0 if handlers or '--none-ok' in flags else 2


if __name__ == '__main__':
    sys.stdout.reconfigure(errors='replace')   # Windows console: names with ≈
    sys.exit(main())
