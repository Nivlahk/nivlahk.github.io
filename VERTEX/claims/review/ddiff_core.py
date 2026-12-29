"""ddiff: a dependency diff for Python, the data-flow counterpart of `vertex diff`.

For every function it computes, for each SINK (what the function returns, yields or raises; each argument it
passes to a call; each attribute or item it stores), the set of SOURCES that value is built from: parameters
(by position, so renaming them changes nothing), outside names, attributes read, functions called, and, at the
'full' level, the constants and operators used. Local variables are resolved away, so renaming a local, inlining
or extracting a temporary, or reformatting changes nothing. Control dependence (which `if` a statement sits
under) is deliberately left out: that is vertex diff's job.

    python3 ddiff.py old.py new.py            print the dependency changes, function by function
"""
import ast, sys

OPS = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/', ast.FloorDiv: '//', ast.Mod: '%', ast.Pow: '**',
       ast.BitAnd: '&', ast.BitOr: '|', ast.BitXor: '^', ast.LShift: '<<', ast.RShift: '>>', ast.MatMult: '@',
       ast.Eq: '==', ast.NotEq: '!=', ast.Lt: '<', ast.LtE: '<=', ast.Gt: '>', ast.GtE: '>=', ast.Is: 'is',
       ast.IsNot: 'is not', ast.In: 'in', ast.NotIn: 'not in', ast.And: 'and', ast.Or: 'or', ast.Not: 'not',
       ast.USub: 'neg', ast.UAdd: 'pos', ast.Invert: '~'}


def callee(f, local=()):
    if isinstance(f, ast.Name):
        return '<local>' if f.id in local else f.id
    if isinstance(f, ast.Attribute):
        return '.' + f.attr
    return '<expr>'


# ---------------------------------------------------------------- normalizations applied to both versions
# They rewrite code into one canonical form so that equivalent ways of writing the same thing compare equal.

def _is_empty_collection(v):
    """'[]' / '{}' / 'list()' / 'dict()' / 'set()' -> 'list' | 'dict' | 'set' | None"""
    if isinstance(v, ast.List) and not v.elts: return 'list'
    if isinstance(v, ast.Dict) and not v.keys: return 'dict'
    if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and not v.args and not v.keywords and v.func.id in ('list', 'dict', 'set'):
        return v.func.id
    return None


def _names(n):
    return {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}


def _loop_to_comp(init, loop):
    """'x = []' followed by 'for t in it: [if c:] x.append(e)' (also nested loops, x.add, x[k] = v)
    -> the equivalent 'x = [e for t in it if c]' assignment, or None if the pair does not have that shape"""
    if not (isinstance(init, ast.Assign) and len(init.targets) == 1 and isinstance(init.targets[0], ast.Name)): return None
    x, kind = init.targets[0].id, _is_empty_collection(init.value)
    if kind is None or not isinstance(loop, ast.For): return None
    gens, s = [], loop
    while True:
        if isinstance(s, ast.For) and not s.orelse and len(s.body) == 1:
            gens.append(ast.comprehension(target=s.target, iter=s.iter, ifs=[], is_async=0)); s = s.body[0]
        elif isinstance(s, ast.If) and not s.orelse and len(s.body) == 1 and gens:
            gens[-1].ifs.append(s.test); s = s.body[0]
        else:
            break
    if not gens: return None
    if kind in ('list', 'set') and isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) \
            and isinstance(s.value.func, ast.Attribute) and isinstance(s.value.func.value, ast.Name) \
            and s.value.func.value.id == x and s.value.func.attr == ('append' if kind == 'list' else 'add') \
            and len(s.value.args) == 1 and not s.value.keywords:
        elt = s.value.args[0]
        comp = (ast.ListComp if kind == 'list' else ast.SetComp)(elt=elt, generators=gens)
        used = [elt]
    elif kind == 'dict' and isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Subscript) \
            and isinstance(s.targets[0].value, ast.Name) and s.targets[0].value.id == x:
        comp = ast.DictComp(key=s.targets[0].slice, value=s.value, generators=gens)
        used = [s.targets[0].slice, s.value]
    else:
        return None
    for g in gens: used += [g.iter, *g.ifs]
    if any(x in _names(u) for u in used): return None              # the collection refers to itself: not a plain build
    return ast.copy_location(ast.Assign(targets=[ast.Name(x, ast.Store())], value=comp), init)


class _LoopNormalizer(ast.NodeTransformer):
    def generic_visit(self, node):
        super().generic_visit(node)
        for field in ('body', 'orelse', 'finalbody'):
            stmts = getattr(node, field, None)
            if not isinstance(stmts, list) or not stmts or not isinstance(stmts[0], ast.stmt): continue
            out, i = [], 0
            while i < len(stmts):
                rep = _loop_to_comp(stmts[i], stmts[i + 1]) if i + 1 < len(stmts) else None
                if rep is not None: out.append(rep); i += 2
                else: out.append(stmts[i]); i += 1
            setattr(node, field, out)
        return node


def _literal(v):
    """is v a constant expression (a literal, or arithmetic on number literals)?"""
    try:
        ast.literal_eval(v); return True
    except Exception:
        pass
    if isinstance(v, ast.BinOp) and type(v.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Pow, ast.LShift):
        return _literal(v.left) and _literal(v.right)
    return False


def _folded(v):
    """a constant expression as one literal: '1024 * 1024' -> 1048576 (so it equals the literal written out)"""
    import copy
    if isinstance(v, ast.BinOp):
        try:
            val = eval(compile(ast.Expression(copy.deepcopy(v)), '<const>', 'eval'), {'__builtins__': {}}, {})
            if isinstance(val, (int, float)) and abs(val) < 1e18: return ast.Constant(val)
        except Exception:
            pass
    return copy.deepcopy(v)


def _constants(body):
    """NAME -> value node, for names bound exactly once in this statement list, to a literal"""
    count, val = {}, {}
    for s in body:
        targets = s.targets if isinstance(s, ast.Assign) else [s.target] if isinstance(s, (ast.AnnAssign, ast.AugAssign)) else []
        for t in targets:
            for n in ast.walk(t):
                if isinstance(n, ast.Name): count[n.id] = count.get(n.id, 0) + 1
        if isinstance(s, (ast.Assign, ast.AnnAssign)) and getattr(s, 'value', None) is not None and len(targets) == 1 \
                and isinstance(targets[0], ast.Name) and _literal(s.value):
            val[targets[0].id] = s.value
        for n in ast.walk(s) if isinstance(s, (ast.If, ast.Try, ast.For, ast.While, ast.With)) else []:
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store): count[n.id] = count.get(n.id, 0) + 2
    return {k: v for k, v in val.items() if count.get(k) == 1}


def _substitute_constants(tree):
    """replace uses of module constants (NAME) and class constants (self.NAME, cls.NAME, Class.NAME) inside
    functions by their literal value, so moving a literal into a named constant, or back, changes nothing"""
    import copy
    mod = _constants(tree.body)
    declared_global = {g for n in ast.walk(tree) if isinstance(n, ast.Global) for g in n.names}
    mod = {k: v for k, v in mod.items() if k not in declared_global}
    attr_stores = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)}

    def do_function(fn, cls_name, cls_consts):
        a = fn.args
        bound = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs} | {x.arg for x in (a.vararg, a.kwarg) if x}
        bound |= {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        first = (a.posonlyargs + a.args)[0].arg if (a.posonlyargs + a.args) else None

        class T(ast.NodeTransformer):
            def visit_Name(self, n):
                if isinstance(n.ctx, ast.Load) and n.id in mod and n.id not in bound:
                    return ast.copy_location(_folded(mod[n.id]), n)
                return n

            def visit_Attribute(self, n):
                self.generic_visit(n)
                if isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name) and n.attr in cls_consts \
                        and n.attr not in attr_stores and n.value.id in {first, cls_name}:
                    return ast.copy_location(_folded(cls_consts[n.attr]), n)
                return n
        fn.body = [T().visit(s) for s in fn.body]

    def visit(node, cls_name, cls_consts):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                do_function(n, cls_name, cls_consts)
            elif isinstance(n, ast.ClassDef):
                visit(n, n.name, _constants(n.body))
            else:
                visit(n, cls_name, cls_consts)
    visit(tree, None, {})
    return tree


class _ReturnTempNormalizer(ast.NodeTransformer):
    """'x = <expr>' directly followed by 'return x', with x used nowhere else in the function -> 'return <expr>'"""
    def visit_FunctionDef(self, fn):
        counts = {}
        for n in ast.walk(fn):
            if isinstance(n, ast.Name): counts[n.id] = counts.get(n.id, 0) + 1
        def fix(stmts):
            out, i = [], 0
            while i < len(stmts):
                a = stmts[i]; b = stmts[i + 1] if i + 1 < len(stmts) else None
                if isinstance(a, ast.Assign) and len(a.targets) == 1 and isinstance(a.targets[0], ast.Name) \
                        and isinstance(b, ast.Return) and isinstance(b.value, ast.Name) and b.value.id == a.targets[0].id \
                        and counts.get(b.value.id) == 2:
                    out.append(ast.copy_location(ast.Return(value=a.value), b)); i += 2
                else:
                    out.append(a); i += 1
            return out
        for n in ast.walk(fn):
            for field in ('body', 'orelse', 'finalbody'):
                stmts = getattr(n, field, None)
                if isinstance(stmts, list) and stmts and isinstance(stmts[0], ast.stmt): setattr(n, field, fix(stmts))
        return fn
    visit_AsyncFunctionDef = visit_FunctionDef


def normalize(src):
    """parse and canonicalize a module: constants substituted, loop-built collections turned into comprehensions"""
    tree = ast.parse(src)
    tree = _substitute_constants(tree)
    tree = _LoopNormalizer().visit(tree)
    tree = _ReturnTempNormalizer().visit(tree)
    return ast.fix_missing_locations(tree)


class Deps:
    """Flow-insensitive def-use over one function: every local's value = union of everything ever assigned to it.
    helpers: functions to look inside instead of treating calls to them as opaque (qualified name -> FunctionDef);
    cls: the qualified prefix of the class this function belongs to ('' for module level)."""

    def __init__(self, fn, helpers=None, cls='', depth=0):
        a = fn.args
        params = [x.arg for x in a.posonlyargs + a.args]
        self.param = {n: f'param{i}' for i, n in enumerate(params)}
        if a.vararg: self.param[a.vararg.arg] = 'param*'
        if a.kwarg: self.param[a.kwarg.arg] = 'param**'
        for x in a.kwonlyargs: self.param[x.arg] = f'kw:{x.arg}'
        self.locals = set()
        for n in ast.walk(fn):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store): self.locals.add(n.id)
            if isinstance(n, ast.arg) and n.arg not in self.param: self.locals.add(n.arg)
            if isinstance(n, ast.ExceptHandler) and n.name: self.locals.add(n.name)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n is not fn: self.locals.add(n.name)
        self.locals -= set(self.param)
        self.env = {v: set() for v in self.locals}       # local -> set of atoms
        self.read = self.env
        self.fn = fn
        self.helpers, self.cls, self.depth = helpers or {}, cls, depth
        self.first = params[0] if params else None
        self.selfnames = {self.first} if (cls and self.first) else set()
        self._summaries = {}

    # ------------------------------------------------ looking inside helpers
    def helper_for(self, call):
        """the FunctionDef a call goes to, if it is one of our helpers: f(...) at module level, self.m(...) in a class"""
        if not self.helpers or self.depth >= 40 or not isinstance(call, ast.Call): return None, False
        f = call.func
        if isinstance(f, ast.Name) and f.id not in self.locals and f.id not in self.param:
            h = self.helpers.get(f.id)
            return (h, False) if h is not None and h is not self.fn else (None, False)
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in self.selfnames and self.cls:
            h = self.helpers.get(self.cls + f.attr)
            return (h, True) if h is not None and h is not self.fn else (None, False)
        return None, False

    CACHE = {}                                            # shared helper summaries; reset by each compare

    def self_param_for(self, h, call):
        """if this call passes our self to a module-level helper h, the name of h's parameter that receives it"""
        if getattr(h, '_vx_cls', '') or not self.cls or call is None or not self.selfnames: return None
        names = [x.arg for x in h.args.posonlyargs + h.args.args]
        for i, a in enumerate(call.args):
            if isinstance(a, ast.Name) and a.id in self.selfnames and i < len(names): return names[i]
        for k in call.keywords:
            if isinstance(k.value, ast.Name) and k.value.id in self.selfnames and k.arg in names: return k.arg
        return None

    def summary(self, h, full, call=None, via_self=False):
        """what helper h does, in terms of its own parameters; computed once per comparison, at any depth.
        A helper that is still being summarised (a cycle) counts as doing nothing visible at that point.
        If the caller passes its own self to a module-level helper, that parameter is self inside the helper."""
        hcls = getattr(h, '_vx_cls', '')
        selfp = self.self_param_for(h, call)
        key = (id(h), full, id(self.helpers), selfp, self.cls if selfp else None)
        c = Deps.CACHE
        if key not in c:
            c[key] = {}                                                       # cycle guard
            d = Deps(h, self.helpers, hcls or (self.cls if selfp else ''), self.depth + 1)
            if selfp: d.selfnames = {selfp}
            c[key] = d.sinks(full)
        return c[key]

    def bind_args(self, h, call, via_self, full, out):
        """helper parameter token ('param0', 'kw:x', ...) -> set of caller paths for the argument passed there"""
        a = h.args
        names = [x.arg for x in a.posonlyargs + a.args]
        m = {}
        extra = {}
        def val(e, tok=None):
            tmp = set(); ps = self._val(e, full, tmp)
            return ps, {a for a in tmp if a.startswith(('const:', 'op:'))}
        pos = ([(self._val(ast.Name(self.first, ast.Load()), full, set()), set())] if via_self else []) + \
              [val(x.value if isinstance(x, ast.Starred) else x) for x in call.args]
        for i, (ps, ex) in enumerate(pos[:len(names)]): m[f'param{i}'] = ps; m[f'+param{i}'] = ex
        for k in call.keywords:
            ps, ex = val(k.value)
            t = f'param{names.index(k.arg)}' if k.arg in names else f'kw:{k.arg}' if k.arg else None
            if t: m[t] = ps; m['+' + t] = ex
        return m

    _TOK = None

    def substitute(self, atoms, m):
        """rewrite helper atoms into caller atoms: each paramN / kw:x token -> each path the caller passed for it"""
        import re, itertools
        if Deps._TOK is None: Deps._TOK = re.compile(r'param\d+(?!\d)|kw:[A-Za-z_]\w*|param\*\*|param\*')
        out = set()
        for a in atoms:
            toks = Deps._TOK.findall(a)
            if not toks: out.add(a); continue
            for t in toks: out |= m.get('+' + t, set())      # an argument's constants travel with it, as in the caller
            choices = [sorted(m.get(t, set()), key=lambda x: (len(x), x))[:64] for t in toks]
            if any(not c for c in choices): continue          # (its constants were added just above)
            if len(out) > 3000: break                          # runaway growth: enough to compare
            for combo in itertools.islice(itertools.product(*choices), 256):
                parts, rest = [], a
                for t, c in zip(toks, combo):
                    i = rest.index(t); parts.append(rest[:i] + c); rest = rest[i + len(t):]
                s = ''.join(parts) + rest
                if len(s) <= self.MAXLEN: out.add(s)
        return out

    # The value of an expression = the set of ACCESS PATHS it is built from: a root (a parameter, an outside name,
    # a call) followed by the steps taken from it: .attr, [] (an item), #i (the i-th element of a tuple),
    # iter(..) (an element of an iterable), f(..) (passed through a call). Arithmetic merges paths; at the 'full'
    # level constants and operators are added as extra atoms. Locals are replaced by the paths assigned to them.
    MAXLEN = 160

    def atoms(self, e, full):
        out = set()
        self._val(e, full, out, top=True)
        return {a for a in out if len(a) <= self.MAXLEN}

    class _ConstSink(set):
        """collects only constants and operators into the real output: the parts of a base expression
        (the 0 in x[0].y, the ' ' in ' '.join(...)) that matter for the value but are not paths"""
        def __init__(self, out): super().__init__(); self._out = out
        def add(self, a):
            if a.startswith(('const:', 'op:')): self._out.add(a)
        def __ior__(self, other):
            for a in other: self.add(a)
            return self
        def update(self, *others):
            for o in others:
                for a in o: self.add(a)

    def _consts_to(self, out):
        return Deps._ConstSink(out)

    def _val(self, n, full, out, top=False):
        """add n's atoms to out and return the set of PATHS (the subset that can be extended with .attr, [] ...)"""
        if n is None:
            return set()
        if isinstance(n, ast.Name):
            if n.id in self.param: p = {self.param[n.id]}
            elif n.id in self.locals: p = {a for a in self.read.get(n.id, set()) if not a.startswith(('const:', 'op:'))}
            else: p = {'name:' + n.id}
            if n.id in self.locals: out |= self.read.get(n.id, set())
            else: out |= p
            return p
        if isinstance(n, ast.Attribute):
            base = self._val(n.value, full, self._consts_to(out))
            p = {f'{b}.{n.attr}' for b in base} or {'.' + n.attr}
            out |= {x for x in p if len(x) <= self.MAXLEN}
            return p
        if isinstance(n, ast.Subscript):
            base = self._val(n.value, full, self._consts_to(out))
            self._val(n.slice, full, out)                     # the index is a source too
            p = {f'{b}[]' for b in base}
            out |= p
            if full: out.add('op:[]')
            return p
        if isinstance(n, ast.Call):
            h, via_self = self.helper_for(n)
            if h is not None:                                  # look inside: the value is what the helper returns
                m = self.bind_args(h, n, via_self, full, out)
                ret = self.substitute(self.summary(h, full, n, via_self).get('return', frozenset()), m)
                out |= ret
                return {a for a in ret if not a.startswith(('const:', 'op:'))}
            name = callee(n.func, self.locals)
            if isinstance(n.func, ast.Attribute):              # method call: obj.m(...) -> path continues from obj
                base = self._val(n.func.value, full, self._consts_to(out))
                p = {f'{b}.{n.func.attr}()' for b in base} or {name + '()'}
            else:
                p = set()
            argpaths = set()
            for a in n.args + [k.value for k in n.keywords]:
                argpaths |= self._val(a.value if isinstance(a, ast.Starred) else a, full, out)
            if not isinstance(n.func, ast.Attribute):
                p = {f'{name}({a})' for a in argpaths} or {name + '()'}
            out |= {x for x in p if len(x) <= self.MAXLEN}
            return p
        if isinstance(n, ast.Constant):
            if full: out.add('const:' + repr(n.value)[:40])
            return set()
        if isinstance(n, (ast.Tuple, ast.List, ast.Set)):
            p = set()
            for i, el in enumerate(n.elts):
                p |= self._val(el, full, out)
            return p
        if full:
            if isinstance(n, (ast.BinOp, ast.UnaryOp, ast.BoolOp)): out.add('op:' + OPS.get(type(n.op), type(n.op).__name__))
            if isinstance(n, ast.Compare): out |= {'op:' + OPS.get(type(o), type(o).__name__) for o in n.ops}
        if isinstance(n, ast.Lambda):
            self._val(n.body, full, out); return set()
        p = set()
        for c in ast.iter_child_nodes(n):
            if isinstance(c, ast.expr): p |= self._val(c, full, out)
            elif isinstance(c, ast.comprehension):
                self._val(c.iter, full, out); [self._val(x, full, out) for x in c.ifs]
        return p

    CAP = 200                                             # atoms kept per local (sorted, so it's deterministic)

    def _cap(self):
        for k, v in self.env.items():
            if len(v) > self.CAP: self.env[k] = set(sorted(v, key=lambda a: (len(a), a))[:self.CAP])

    def bind(self, target, paths_atoms):
        """assign a value (a set of atoms) to a local, by name"""
        if isinstance(target, ast.Name) and target.id in self.locals:
            self.env[target.id] |= paths_atoms

    def assign(self, target, value_atoms, full, value_node=None):
        if isinstance(target, ast.Name):
            if target.id in self.locals: self.env[target.id] |= value_atoms
            return []
        if isinstance(target, (ast.Tuple, ast.List)):
            out = []
            same = isinstance(value_node, (ast.Tuple, ast.List)) and len(value_node.elts) == len(target.elts)
            for i, t in enumerate(target.elts):
                t = t.value if isinstance(t, ast.Starred) else t
                if same:
                    out += self.assign(t, self.atoms(value_node.elts[i], full), full, value_node.elts[i])
                else:
                    el = {f'{a}#{i}' if not a.startswith(('const:', 'op:')) else a for a in value_atoms}
                    out += self.assign(t, {a for a in el if len(a) <= self.MAXLEN}, full)
            return out
        if isinstance(target, ast.Attribute):
            return [('store .' + target.attr, value_atoms | self.atoms(target.value, full))]
        if isinstance(target, ast.Subscript):
            return [('store []', value_atoms | self.atoms(target.value, full) | self.atoms(target.slice, full))]
        return []

    def iter_atoms(self, it, full):
        a = self.atoms(it, full)
        return {f'iter({x})' if not x.startswith(('const:', 'op:')) else x for x in a if len(x) + 6 <= self.MAXLEN}

    def sinks(self, full):
        """-> {sink: frozenset(atoms)}"""
        # fixpoint over the locals. Each pass READS the previous pass's values and WRITES fresh ones, so a value
        # computed before a local was known (e.g. '.casefold()' before x was bound) is dropped, not kept forever.
        self.read = {k: set() for k in self.env}
        for _ in range(25):
            self.env = {k: set() for k in self.read}
            self._walk(full, collect=False)
            self._cap()
            if self.env == self.read: break
            self.read = self.env
        self.read = self.env
        out = {}
        for key, atoms in self._walk(full, collect=True):
            out.setdefault(key, set()).update(atoms)
        a = self.fn.args                                   # default values are outputs too: callers get them
        pos = a.posonlyargs + a.args
        for i, d in enumerate(a.defaults):
            out[f'default of param{len(pos) - len(a.defaults) + i}'] = self.atoms(d, True) or {'const:<expr>'}
        for x, d in zip(a.kwonlyargs, a.kw_defaults):
            if d is not None: out[f'default of kw:{x.arg}'] = self.atoms(d, True) or {'const:<expr>'}
        return {k: frozenset(sorted(v, key=lambda a: (len(a), a))[:4 * self.CAP]) for k, v in out.items()}

    def _walk(self, full, collect):
        res = []
        own = self.fn
        for n in ast.walk(own):
            if n is not own and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(n, ast.Assign):
                v = self.atoms(n.value, full)
                for t in n.targets: res += self.assign(t, v, full, n.value)
            elif isinstance(n, ast.AnnAssign) and n.value is not None:
                res += self.assign(n.target, self.atoms(n.value, full), full)
            elif isinstance(n, ast.AugAssign):
                v = self.atoms(n.value, full) | ({'op:' + OPS.get(type(n.op), '?')} if full else set())
                v |= self.atoms(n.target, full) if not isinstance(n.target, ast.Name) else set()
                res += self.assign(n.target, v, full)
            elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
                res += self.assign(n.target, self.iter_atoms(n.iter, full), full)
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                for it in n.items:
                    if it.optional_vars is not None: res += self.assign(it.optional_vars, self.atoms(it.context_expr, full), full)
            elif isinstance(n, ast.NamedExpr):
                res += self.assign(n.target, self.atoms(n.value, full), full)
            elif isinstance(n, ast.ExceptHandler) and n.name and n.name in self.locals:
                self.env[n.name] |= self.atoms(n.type, full) if n.type else set()
            if not collect:
                continue
            if isinstance(n, ast.Return) and n.value is not None:
                res.append(('return', self.atoms(n.value, full)))
            elif isinstance(n, (ast.Yield, ast.YieldFrom)) and n.value is not None:
                res.append(('yield', self.atoms(n.value, full)))
            elif isinstance(n, ast.Raise) and n.exc is not None:
                res.append(('raise', self.atoms(n.exc, full)))
            elif isinstance(n, ast.Call):
                h, via_self = self.helper_for(n)
                if h is not None:                              # the helper's own outputs happen here, in the caller
                    m = self.bind_args(h, n, via_self, full, set())
                    for k, v in self.summary(h, full, n, via_self).items():
                        if k not in ('return', 'yield') and not k.startswith('default of '):
                            res.append((k, self.substitute(v, m)))
                    continue
                name = callee(n.func, self.locals)
                for i, a in enumerate(n.args):
                    res.append((f'arg{i} of {name}()', self.atoms(a.value if isinstance(a, ast.Starred) else a, full)))
                for k in n.keywords:
                    res.append((f'{k.arg or "**"}= of {name}()', self.atoms(k.value, full)))
        return res


def functions(src):
    """qualified name -> FunctionDef, for every function and method (nested ones included). Accepts source or a
    parsed tree. Methods get ._vx_cls = 'Class.' (their class prefix), so helpers can be found via self."""
    out = {}
    def visit(node, prefix, in_class):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = prefix + n.name
                if q in out:                                 # same name again (property setter, redefinition):
                    k = 2                                    # number by order of appearance, which edits elsewhere
                    while f'{q}@{k}' in out: k += 1          # in the file do not shift (line numbers would)
                    q = f'{q}@{k}'
                n._vx_cls = prefix if in_class else ''
                out[q] = n; visit(n, q + '.', False)
            elif isinstance(n, ast.ClassDef):
                visit(n, prefix + n.name + '.', True)
            else:
                visit(n, prefix, in_class)
    visit(src if isinstance(src, ast.AST) else ast.parse(src), '', False)
    return out


def norm(fn):
    """the function's tree with local names, docstrings and formatting normalized away"""
    fn = ast.parse(ast.unparse(fn)).body[0]
    if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(getattr(fn.body[0], 'value', None), ast.Constant) and isinstance(fn.body[0].value.value, str):
        fn.body = fn.body[1:] or [ast.Pass()]
    d = Deps(fn)
    names = {}
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and (n.id in d.locals or n.id in d.param):
            n.id = names.setdefault(n.id, d.param.get(n.id) or f'v{len(names)}')
        if isinstance(n, ast.arg):
            n.arg = names.setdefault(n.arg, d.param.get(n.arg) or f'v{len(names)}')
    fn.name = 'f'
    return ast.dump(fn, annotate_fields=False)


CONTROL = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Return, ast.Raise,
           ast.Break, ast.Continue, ast.Assert, ast.ExceptHandler, ast.Match)


def calls_helpers(fn, helpers, cls=''):
    if not helpers: return False
    d = Deps(fn, helpers, cls)
    return any(d.helper_for(c)[0] is not None for c in ast.walk(fn) if isinstance(c, ast.Call))


def skeleton(fn, helpers=None, cls='', blind=False, depth=0, maps=(), selfname=None):
    """control-flow shape: control statements and their conditions; plain statements are left out.
    Two versions with the same skeleton differ only in what values are computed, not in which paths run.
    Calls to helpers we look inside are replaced by the helper's own shape. blind: conditions are compared by the
    sources of their values rather than their text (needed when a condition moves between a function and its helper);
    maps rewrite a helper's sources into the terms of its caller."""
    fn = ast.parse(ast.unparse(fn)).body[0]
    d = Deps(fn, helpers, cls, depth)
    if selfname: d.selfnames = {selfname}
    if blind:
        d.sinks(True)                                    # resolves local variables
        def cond(t):
            a = d.atoms(t, True)
            for m in maps: a = d.substitute(a, m)
            return tuple(sorted(a))
    else:
        for n in ast.walk(fn):                   # conditions compare by shape: parameters by position, locals anonymous
            if isinstance(n, ast.Name):
                if n.id in d.param: n.id = d.param[n.id]
                elif n.id in d.locals: n.id = 'L'
        cond = ast.dump

    def helper_shape(s):
        out = []
        if not (helpers and depth < 8): return out
        for c in ast.walk(s):
            if not isinstance(c, ast.Call): continue
            h, via_self = d.helper_for(c)
            if h is None: continue
            m = d.bind_args(h, c, via_self, True, set())
            mk = (id(h), id(helpers), repr(sorted((k, tuple(sorted(v))) for k, v in m.items())), repr(maps), d.self_param_for(h, c))
            hk = Deps.CACHE.get(('skel', mk))
            if hk is None:
                Deps.CACHE[('skel', mk)] = ()                                  # cycle guard
                sp = d.self_param_for(h, c)
                hk = skeleton(h, helpers, getattr(h, '_vx_cls', '') or (cls if sp else ''), True, depth + 1,
                              (m,) + tuple(maps), sp)
                Deps.CACHE[('skel', mk)] = hk
            if not isinstance(s, ast.Return) and hk and hk[-1] == ('return',): hk = hk[:-1]
            out += list(hk)
        return out

    def sk(stmts):
        out = []
        for s in stmts:
            if not isinstance(s, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Match)):
                hs = helper_shape(s)
                if hs:
                    out += hs
                    if isinstance(s, ast.Return): continue      # 'return helper()' == the helper's own returns
            if isinstance(s, ast.If):
                t, b, e = s.test, s.body, s.orelse
                if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not) and e:   # 'if not c: A else: B' == 'if c: B else: A'
                    t, b, e = t.operand, e, b
                out.append(('if', cond(t), sk(b), sk(e)))
            elif isinstance(s, (ast.For, ast.AsyncFor)): out.append(('for', sk(s.body), sk(s.orelse)))
            elif isinstance(s, ast.While): out.append(('while', cond(s.test), sk(s.body), sk(s.orelse)))
            elif isinstance(s, ast.Try): out.append(('try', sk(s.body), tuple((ast.dump(h.type) if h.type else '*', sk(h.body)) for h in s.handlers), sk(s.orelse), sk(s.finalbody)))
            elif isinstance(s, (ast.With, ast.AsyncWith)): out.append(('with', sk(s.body)))
            elif isinstance(s, ast.Return): out.append(('return',))
            elif isinstance(s, ast.Raise): out.append(('raise',))
            elif isinstance(s, ast.Break): out.append(('break',))
            elif isinstance(s, ast.Continue): out.append(('continue',))
            elif isinstance(s, ast.Assert): out.append(('assert', cond(s.test)))
            elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): out.append(('def',))
            elif isinstance(s, ast.Match): out.append(('match', cond(s.subject), tuple((ast.dump(c.pattern), sk(c.body)) for c in s.cases)))
            else:
                # a call statement on its own may be a skipped/added action: keep its callee, not its arguments
                if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and d.helper_for(s.value)[0] is None:
                    out.append(('call', callee(s.value.func, d.locals)))
        return tuple(out)
    return sk(fn.body)


DEPTH = 10      # compare paths up to this many steps; deeper ones only arise from a value feeding itself in a loop


def _steps(a):
    return a.count('(') + a.count('#') + a.count('.') + a.count('[')


def dep_diff(f_old, f_new, full, h_old=None, h_new=None):
    trim = lambda d: {k: frozenset(x for x in v if _steps(x) <= DEPTH) for k, v in d.items()}
    a = trim(Deps(f_old, h_old, getattr(f_old, '_vx_cls', '')).sinks(full))
    b = trim(Deps(f_new, h_new, getattr(f_new, '_vx_cls', '')).sinks(full))
    out = []
    for k in sorted(set(a) | set(b)):
        if k not in a: out.append((k, 'sink added', sorted(b[k]), []))
        elif k not in b: out.append((k, 'sink removed', [], sorted(a[k])))
        elif a[k] != b[k]: out.append((k, 'changed', sorted(b[k] - a[k]), sorted(a[k] - b[k])))
    return out


def compare(old_src, new_src):
    """-> {function: {'kind': 'unchanged'|'added'|'removed'|'changed', 'control': bool, 'basic': [...], 'full': [...]}}
    Functions that exist on only one side (extracted, inlined, renamed) are looked inside wherever they are called
    on their side, so moving code into a new helper, or back, does not count as a change in the caller."""
    Deps.CACHE = {}
    A, B = functions(normalize(old_src)), functions(normalize(new_src))
    key = lambda q, fn: q if not getattr(fn, '_vx_cls', '') and '.' not in q else (q if getattr(fn, '_vx_cls', '') else None)
    h_old = {key(q, f): f for q, f in A.items() if q not in B and key(q, f)}
    h_new = {key(q, f): f for q, f in B.items() if q not in A and key(q, f)}
    res = {}
    for q in sorted(set(A) | set(B)):
        if q not in A: res[q] = {'kind': 'added'}; continue
        if q not in B: res[q] = {'kind': 'removed'}; continue
        fa, fb = A[q], B[q]
        if norm(fa) == norm(fb): continue
        ca, cb = fa._vx_cls, fb._vx_cls
        blind = calls_helpers(fa, h_old, ca) or calls_helpers(fb, h_new, cb)
        control = skeleton(fa, h_old, ca, blind) != skeleton(fb, h_new, cb, blind)
        basic, full = dep_diff(fa, fb, False, h_old, h_new), dep_diff(fa, fb, True, h_old, h_new)
        if not control and not full and blind:
            continue                                     # the difference was only code moving into/out of a helper
        res[q] = {'kind': 'changed', 'control': control, 'basic': basic, 'full': full}
    return res


def show(res):
    for q, r in res.items():
        if r['kind'] != 'changed':
            print(f'{q}: function {r["kind"]}'); continue
        print(f'{q}:  control flow {"CHANGED" if r["control"] else "same"}')
        for k, what, plus, minus in r['full']:
            line = f'    {k}: {what}'
            if plus: line += f'  now also from {", ".join(plus)}'
            if minus: line += f'  no longer from {", ".join(minus)}'
            print(line)


# ---------------------------------------------------------------- the public view
# Judge a change by what code outside the module can observe. Entry points are public functions and methods (plus
# private ones nothing in the file uses, since something elsewhere must). Every private helper an entry point
# reaches is looked inside, on both sides, and private attributes renamed consistently within a class are matched,
# so internal rewiring that cancels out is not reported. Changes are reported only at entry points.

def _private(name):
    return name.startswith('_') and not (name.startswith('__') and name.endswith('__'))


def _referenced_names(tree):
    """every simple name and attribute name that is used (not defined) anywhere in the module"""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load): out.add(n.id)
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load): out.add(n.attr)
    return out


def _inlinable_refs(tree):
    """name -> (number of references, number that are direct calls ddiff can look inside).
    Can look inside: f(...) from inside a function (f module-level), self.m(...) from inside a method."""
    parent = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n): parent[c] = n
    def enclosing_fn(n):
        while n in parent:
            n = parent[n]
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)): return n
        return None
    def enclosing_class(f):
        n = f
        while n in parent:
            n = parent[n]
            if isinstance(n, ast.ClassDef): return n
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)): return None
        return None
    defined_in = {}                                     # method name -> how many classes define it (overrides)
    for c in ast.walk(tree):
        if isinstance(c, ast.ClassDef):
            for m in c.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)): defined_in[m.name] = defined_in.get(m.name, 0) + 1
    refs, ok = {}, {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load): name = n.id
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load): name = n.attr
        else: continue
        refs[name] = refs.get(name, 0) + 1
        p = parent.get(n)
        if not (isinstance(p, ast.Call) and p.func is n): continue
        f = enclosing_fn(n)
        if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
        if isinstance(n, ast.Name): ok[name] = ok.get(name, 0) + 1
        else:
            args = f.args.posonlyargs + f.args.args
            c = enclosing_class(f)
            own = c is not None and any(isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == name for m in c.body)
            if isinstance(n.value, ast.Name) and args and n.value.id == args[0].arg and own and defined_in.get(name, 0) == 1:
                ok[name] = ok.get(name, 0) + 1
    return refs, ok


def entry_points(F, tree):
    """qualified names of the entry points among functions F of a module: public functions and methods, plus any
    private function that is used in a way ddiff cannot look inside (a property, a callback, an alias, a call on
    another object, a call at module level), or not used in the file at all"""
    refs, ok = _inlinable_refs(tree)
    out = set()
    for q, fn in F.items():
        parts = q.split('@')[0].split('.')
        name = parts[-1]
        if not fn._vx_cls and len(parts) > 1: out.add(q); continue      # nested function: it escapes its parent
        private = any(_private(p) for p in parts[:-1]) or _private(name)
        if not private: out.add(q); continue
        if fn.decorator_list: out.add(q); continue                      # property, cached, registered...
        if refs.get(name, 0) == 0 or ok.get(name, 0) < refs.get(name, 0): out.add(q)
    return out


def _private_attr_uses(cls_node):
    """private attribute name -> frozenset of (method, 'r'|'w') where self.<name> is used, for one class"""
    uses = {}
    for m in cls_node.body:
        if not isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
        args = m.args.posonlyargs + m.args.args
        if not args: continue
        me = args[0].arg
        for n in ast.walk(m):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == me and _private(n.attr):
                uses.setdefault(n.attr, set()).add((m.name, 'w' if isinstance(n.ctx, (ast.Store, ast.Del)) else 'r'))
    return {k: frozenset(v) for k, v in uses.items()}


def _match_attr_renames(old_tree, new_tree):
    """rename private attributes in old_tree to their new names, where a class consistently renamed one: an
    attribute that disappeared and one that appeared, used by exactly the same methods in the same way"""
    new_classes = {n.name: n for n in ast.walk(new_tree) if isinstance(n, ast.ClassDef)}
    renames = []
    for c in [n for n in ast.walk(old_tree) if isinstance(n, ast.ClassDef)]:
        if c.name not in new_classes: continue
        uo, un = _private_attr_uses(c), _private_attr_uses(new_classes[c.name])
        methods = {m.name for cl in (c, new_classes[c.name]) for m in cl.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))}
        uo = {k: v for k, v in uo.items() if k not in methods}; un = {k: v for k, v in un.items() if k not in methods}
        gone = {k: v for k, v in uo.items() if k not in un}
        came = {k: v for k, v in un.items() if k not in uo}
        def jac(a, b): return len(a & b) / len(a | b) if a | b else 0
        best = {}
        for k, v in gone.items():                       # the clearly best match, if it shares most of its usage
            scored = sorted(((jac(v, w), c) for c, w in came.items()), reverse=True)
            if scored and scored[0][0] >= 0.5 and (len(scored) == 1 or scored[1][0] < scored[0][0]): best[k] = scored[0][1]
        taken = [b for b in best.values()]
        mapping = {k: b for k, b in best.items() if taken.count(b) == 1}
        if not mapping: continue
        for n in ast.walk(c):
            if isinstance(n, ast.Attribute) and n.attr in mapping: n.attr = mapping[n.attr]
        renames += [(c.name, a, b) for a, b in mapping.items()]
    return renames


def _apply_function_renames(old_tree, A, B):
    """a function that disappeared and one that appeared with the same body (same nesting level) is a rename:
    rename it, and every reference to it, in old_tree, so both sides use the new name"""
    def body(fn):                                       # a function's references to its own name don't count
        import copy
        f = copy.deepcopy(fn)
        for n in ast.walk(f):
            if isinstance(n, ast.Name) and n.id == fn.name: n.id = '__self__'
            elif isinstance(n, ast.Attribute) and n.attr == fn.name: n.attr = '__self__'
        return norm(f)
    gone = [q for q in A if q not in B]; came = [q for q in B if q not in A]
    by_body = {}
    for q in came: by_body.setdefault((body(B[q]), q.count('.')), []).append(q)
    mapping = {}
    for q in gone:
        c = by_body.get((body(A[q]), q.count('.')), [])
        if len(c) == 1 and q.split('.')[:-1] == c[0].split('.')[:-1]:
            mapping[q.split('.')[-1].split('@')[0]] = c[0].split('.')[-1].split('@')[0]
    taken = {q.split('.')[-1] for q in A}
    mapping = {a: b for a, b in mapping.items() if b not in taken}           # never merge two existing names
    if not mapping: return []
    for n in ast.walk(old_tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in mapping: n.name = mapping[n.name]
        elif isinstance(n, ast.Name) and n.id in mapping: n.id = mapping[n.id]
        elif isinstance(n, ast.Attribute) and n.attr in mapping: n.attr = mapping[n.attr]
    return [('function', a, b) for a, b in mapping.items()]


def align_renames(old_src, new_src, private_only=True):
    """old source with consistent renames applied (private fields of a class; functions with an unchanged body),
    so that comparing it with new_src does not count renames as changes. -> (aligned old source, renames)"""
    ta, tb = normalize(old_src), normalize(new_src)
    renames = _match_attr_renames(ta, tb)
    A, B = functions(ta), functions(tb)
    if private_only:
        A_priv = {q: f for q, f in A.items() if _private(q.split('.')[-1].split('@')[0])}
        B_priv = {q: f for q, f in B.items() if _private(q.split('.')[-1].split('@')[0])}
        renames += _apply_function_renames(ta, A_priv, B_priv)
    else:
        renames += _apply_function_renames(ta, A, B)
    return ast.unparse(ta), renames


def _helper_key(q, fn):
    if fn._vx_cls: return q                                      # method: 'Class.m' (found via self.m)
    return q if '.' not in q else None                           # module-level function: 'f'


def _calls_graph(F):
    """qualified name -> set of names it calls or references (simple names and attribute names)"""
    g = {}
    for q, fn in F.items():
        s = set()
        for n in ast.walk(fn):
            if isinstance(n, ast.Name): s.add(n.id)
            elif isinstance(n, ast.Attribute): s.add(n.attr)
        g[q] = s
    return g


def public_compare(old_src, new_src):
    """-> {'entries': {entry: {'kind', 'control', 'full', 'via'}}, 'renames': [...], 'internal_changed': [...]}
    kind: 'changed' | 'added' | 'removed'. Only entry points whose observable behaviour changed are listed."""
    Deps.CACHE = {}
    ta, tb = normalize(old_src), normalize(new_src)
    renames = _match_attr_renames(ta, tb)
    A, B = functions(ta), functions(tb)
    renames += _apply_function_renames(ta, A, B)
    A = functions(ta)
    ea, eb = entry_points(A, ta), entry_points(B, tb)
    both = ea | eb                                       # an entry point on either side is one on both sides,
    ea, eb = {q for q in A if q in both}, {q for q in B if q in both}   # so the two sides treat it the same way
    h_old = {_helper_key(q, f): f for q, f in A.items() if q not in ea and _helper_key(q, f)}
    h_new = {_helper_key(q, f): f for q, f in B.items() if q not in eb and _helper_key(q, f)}
    # private functions that differ between the sides (changed, added or removed)
    priv = (set(A) | set(B)) - ea - eb
    changed_priv = {q for q in priv if q not in A or q not in B or norm(A[q]) != norm(B[q])}
    changed_names = {q.split('.')[-1].split('@')[0] for q in changed_priv}
    ga, gb = _calls_graph(A), _calls_graph(B)

    def reaches(q, g, F, seen=None):
        """names of changed private functions reachable from q"""
        seen = seen if seen is not None else set()
        out = set()
        for name in g.get(q, ()):
            if name in changed_names: out.add(name)
            for p in priv:
                if p.split('.')[-1] == name and p in F and p not in seen:
                    seen.add(p); out |= reaches(p, g, F, seen)
        return out

    # renamed functions: one disappeared, one appeared, same body -> the same function (nested ones follow)
    gone = [q for q in A if q not in B]; came = [q for q in B if q not in A]
    by_body = {}
    for q in came: by_body.setdefault((norm(B[q]), q.count('.')), []).append(q)
    pair = {}
    for q in gone:
        c = by_body.get((norm(A[q]), q.count('.')), [])
        if len(c) == 1: pair[q] = c[0]
    for q, nq in list(pair.items()):                     # nested functions of a renamed function
        for g in gone:
            if g.startswith(q + '.') and g not in pair and nq + g[len(q):] in B: pair[g] = nq + g[len(q):]
    renamed_to = {v: k for k, v in pair.items()}

    def public_name(q):
        parts = q.split('@')[0].split('.')
        return not any(_private(p) for p in parts) and (A.get(q) or B.get(q))._vx_cls != '' or \
               (not any(_private(p) for p in parts) and len(parts) == 1)

    def inheriting(tree, F):
        """methods of classes that inherit from something: adding or removing one can change which code runs"""
        cls_bases = {}
        def visit(node, prefix):
            for n in ast.iter_child_nodes(node):
                if isinstance(n, ast.ClassDef):
                    cls_bases[prefix + n.name + '.'] = any(not (isinstance(b, ast.Name) and b.id == 'object') for b in n.bases)
                    visit(n, prefix + n.name + '.')
                elif not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)): visit(n, prefix)
        visit(tree, '')
        return {q for q, f in F.items() if f._vx_cls and cls_bases.get(f._vx_cls)}
    inheriting_methods_a, inheriting_methods_b = inheriting(ta, A), inheriting(tb, B)
    # an added/removed private method of an inheriting class is an entry point (it may be an override)
    ea |= {q for q in inheriting_methods_a if q not in B}; eb |= {q for q in inheriting_methods_b if q not in A}

    entries = {}
    for q in sorted((ea - set(pair)) | eb):
        if q in renamed_to:
            fa, fb = A[renamed_to[q]], B[q]
            if norm(fa) == norm(fb) and not (reaches(renamed_to[q], ga, A) | reaches(q, gb, B)): continue
        elif q in ea and q not in eb:
            if q in B: continue                          # still exists, now used only internally
            if public_name(q): entries[q] = {'kind': 'removed'}
            elif q in inheriting_methods_a: entries[q] = {'kind': 'removed (may change which inherited version runs)'}
            continue                                     # otherwise a private function disappearing is internal
        elif q in eb and q not in ea:
            if q in A: entries[q] = {'kind': 'now public'} if public_name(q) else None
            elif public_name(q): entries[q] = {'kind': 'added'}
            elif q in inheriting_methods_b: entries[q] = {'kind': 'added (may override an inherited version)'}
            entries = {k: v for k, v in entries.items() if v}
            continue
        else:
            fa, fb = A[q], B[q]
        via = sorted(reaches(renamed_to.get(q, q), ga, A) | reaches(q, gb, B))
        if norm(fa) == norm(fb) and not via: continue
        ca, cb = fa._vx_cls, fb._vx_cls
        blind = calls_helpers(fa, h_old, ca) or calls_helpers(fb, h_new, cb)
        try:
            control = skeleton(fa, h_old, ca, blind) != skeleton(fb, h_new, cb, blind)
            full = dep_diff(fa, fb, True, h_old, h_new)
        except RecursionError:
            control, full = True, [('?', 'too deep to analyse', [], [])]
        if not control and not full: continue
        own = norm(fa) != norm(fb)
        entries[q] = {'kind': 'changed', 'control': control, 'full': full, 'via': via, 'own': own}
    return {'entries': entries, 'renames': renames, 'internal_changed': sorted(changed_priv), 'causes': causes(entries)}


def causes(entries):
    """group reported entry points by root cause: an entry point whose own code changed is its own cause;
    one whose code is unchanged changed only through private helpers, grouped under those helpers"""
    out = []
    shared = {}
    for q, e in entries.items():
        if e['kind'] != 'changed' or e.get('own', True) or not e.get('via'): out.append(('entry', q, [q]))
        else: shared.setdefault(tuple(e['via']), []).append(q)
    out += [('helpers', ', '.join(v), qs) for v, qs in shared.items()]
    return out


def show_public(r):
    for c, a, b in r['renames']:
        print(f'(matched rename: {a} -> {b})' if c == 'function' else f'(matched rename in {c}: self.{a} -> self.{b})')
    if not r['entries']:
        print('public behaviour unchanged' + (f' ({len(r["internal_changed"])} private functions changed internally)' if r['internal_changed'] else ''))
    grouped = {q for kind, _, qs in r.get('causes', []) if kind == 'helpers' for q in qs}
    for kind, what, qs in r.get('causes', []):
        if kind == 'helpers':
            print(f'private {what} changed; this reaches {len(qs)} public entry point(s): {", ".join(qs[:8])}' + (' ...' if len(qs) > 8 else ''))
    for q, e in r['entries'].items():
        if q in grouped: continue
        if e['kind'] != 'changed': print(f'{q}: {e["kind"]}'); continue
        via = f'  (through {", ".join(e["via"])})' if e['via'] else ''
        print(f'{q}:  control flow {"CHANGED" if e["control"] else "same"}{via}')
        for k, what, plus, minus in e['full']:
            line = f'    {k}: {what}'
            if plus: line += f'  now also from {", ".join(plus[:6])}'
            if minus: line += f'  no longer from {", ".join(minus[:6])}'
            print(line)


if False:  # command line lives in ddiff.cli
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--public' in sys.argv: show_public(public_compare(open(args[0]).read(), open(args[1]).read()))
    else: show(compare(open(args[0]).read(), open(args[1]).read()))
