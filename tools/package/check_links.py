#!/usr/bin/env python3
"""Links in a Max package: known dead web addresses, links to files that are not there, and (--online) every address for real.

    python3 -I check_links.py PACKAGE_OR_FOLDER...            no network (CI): dead addresses, missing local files
    python3 -I check_links.py --online PACKAGE_OR_FOLDER...   asks every address too (before a release, not in CI: sites fail at times)
    python3 -I check_links.py --self-test

Why (user, 2026-12-16): about half of the web links of Jamoma 0.5.7 and ag.granular.suite were dead, some domains had been sold, and a
help menu with two dead entries was in 306 help files. The lists are in known/links.known beside this file:
    dead HOST[/PATH]   not to come back (a page that is gone, a domain that belongs to someone else)
    hand ADDRESS       refuses programs, works in a browser: --online only names it
Local links: href/src in HTML pages (not the fallback in onError), and the page a jweb or "readfile" message opens by name.
The same file and list in JamomaCore port-tools/, ag.granular.suite-fork scripts/, LitterPower tools/, TapTools-Max scripts/ and
JamomaMax3 tools/package/: change all copies. Exit code 1 = problems.
"""
import concurrent.futures
import html
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
KNOWN = os.path.join(HERE, 'known', 'links.known')
KINDS = ('.maxpat', '.maxhelp', '.xml', '.html', '.json', '.txt', '.md', '.js', '.maxtut')
WEB = re.compile(r'(?:https?://|(?<![\w/.@-])www\.)[^\s"\'<>\;,\]}|]+', re.I)
LOCAL = re.compile(r'''(?<![\w.])(?:href|src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))''', re.I)
PAGE = re.compile(r'"(?:url|text)"\s*:\s*"(?:file://|readfile )([^"/\\]+\.html?)"|"readfile",\s*"([^"/\\]+\.html?)"', re.I)
NOT_LINKS = re.compile(r'https?://(127\.0\.0\.1|localhost|www\.w3\.org/(2001|1999|TR))', re.I)


def known(path):
    lists = {'dead': [], 'hand': []}
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.split(' #')[0].strip()
            if line and line[0] != '#':
                kind, value = line.split(None, 1)
                lists[kind].append(value)
    return lists


def bare(address):
    """host/path, without the scheme and www."""
    return re.sub(r'^(https?://)?(www\.)?', '', address, flags=re.I)


def is_dead(address, dead):
    a = bare(address).lower()
    for d in dead:
        d = bare(d).lower()
        host = '/' not in d
        if a == d or a.startswith(d + ('/' if host else '')) or (host and a.split('/')[0].endswith('.' + d)):
            return True
    return False


def files(tops):
    for top in tops:
        for folder, dirs, names in os.walk(top):
            dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
            for n in sorted(names):
                yield top, os.path.join(folder, n)


def scan(tops, dead):
    """({address: [files]}, problems)"""
    every = list(files(tops))
    names = {os.path.basename(p) for _, p in every}
    web, bad = {}, []
    for top, path in every:
        if not path.endswith(KINDS):
            continue
        with open(path, encoding='utf-8', errors='replace') as f:
            text = f.read().replace('\\/', '/')
        where = os.path.relpath(path, top)
        for a in sorted({m.rstrip('.:\\') for m in WEB.findall(re.sub(r'\\[nrt]', ' ', text))}):
            a = a if a.count('(') == a.count(')') else a.rstrip(').')
            if NOT_LINKS.match(a):
                continue
            web.setdefault(html.unescape(a), []).append(where)
            if is_dead(a, dead) and not os.path.basename(path).lower().startswith('license'):      # a licence text stays as it is
                bad.append('%s: dead link %s' % (where, a))
        if path.endswith('.html'):
            for m in LOCAL.finditer(text):
                t = urllib.parse.unquote((m[1] or m[2] or m[3] or '').split('#')[0].split('?')[0]).strip()
                if t and not re.match(r'[a-z]+:', t, re.I) and not os.path.exists(os.path.join(os.path.dirname(path), t)):
                    bad.append('%s: no file %s' % (where, t))
        for m in PAGE.finditer(text):
            if (m[1] or m[2]) not in names:
                bad.append('%s: no page %s' % (where, m[1] or m[2]))
    return web, bad


def ask(address):
    full = address if '://' in address else 'http://' + address
    r = subprocess.run(['curl', '-sL', '-m', '25', '-o', os.devnull, '-A', 'Mozilla/5.0', '-w', '%{http_code} %{url_effective}', '--', full],
                       capture_output=True, text=True)
    code, _, end = r.stdout.partition(' ')
    return address, code, end


def online(web, hand):
    bad = []
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        for a, code, end in pool.map(ask, sorted(a for a in web if '%s' not in a)):
            if a in hand or code in ('401', '403', '429'):
                print('please check by hand (%s): %s  <- %s' % (code, a, web[a][0]))
            elif not code.startswith('2'):
                bad.append('%s: answers %s: %s' % (web[a][0], code, a))
            elif bare(a).split('/')[0].split('.')[-2:] != bare(end).split('/')[0].split('.')[-2:]:
                print('leads to another site, look at it: %s -> %s' % (a, end))
    return bad


def self_test():
    with tempfile.TemporaryDirectory() as d:
        def put(name, text):
            with open(os.path.join(d, name), 'w', encoding='utf-8') as f:
                f.write(text)
        put('a.maxhelp', r'{ "text" : ";\rmax launchbrowser http://shop.sold.com/x" , "url" : "file://here.html", "t" : "(http://fine.org)." }')
        put('b.maxpat', r'{ "text" : "readfile gone.html", "value" : [ "readfile", "lost.html" ], "c" : "see www.good.org/old.html\nLast", "d" : "<a href=http://esc.org/\\\">j" }')
        put('License.txt', 'by www.sold.com')
        put('here.html', '''<a href="b.maxpat">ok</a><a href=no.html>x</a><img src="here.html" onError="this.src='none.png';">
            <a href="http://www.good.org/old.html.new">other page?</a><a href="http://127.0.0.1/">local</a>''')
        web, bad = scan([d], ['sold.com', 'good.org/old.html'])
        want = ['a.maxhelp: dead link http://shop.sold.com/x', 'b.maxpat: dead link www.good.org/old.html', 'b.maxpat: no page gone.html',
                'b.maxpat: no page lost.html', 'here.html: no file no.html']
        ok = [b for b in bad if 'old.html.new' not in b] == want and 'http://fine.org' in web and 'http://esc.org/' in web and not any('127' in a for a in web)
        ok = ok and not is_dead('http://notsold.com', ['sold.com']) and is_dead('https://sold.com', ['sold.com'])
        if not ok:
            print('\n'.join(bad), sorted(web))
    k = known(KNOWN)
    ok = ok and k['dead'] and not any(is_dead(h, k['dead']) for h in k['hand'])
    print('self-test: %s' % ('ok' if ok else 'FAILED'))
    return 0 if ok else 1


def main(args):
    if args == ['--self-test']:
        return self_test()
    web_too = args[:1] == ['--online']
    args = args[web_too:]
    if not args or any(a.startswith('-') for a in args) or not all(os.path.isdir(a) for a in args):
        print(__doc__)
        return 2
    k = known(KNOWN)
    web, bad = scan(args, k['dead'])
    if web_too:
        bad += online(web, k['hand'])
    print('\n'.join(bad))
    print('%d web addresses, %d problems' % (len(web), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(errors='replace')   # Windows console: names with ≈
    sys.exit(main(sys.argv[1:]))
