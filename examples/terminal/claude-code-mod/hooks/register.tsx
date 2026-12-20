import type { Register } from 'claude-code'

// Role colors are tokens/terminal/mod-palette.json from openperception
// (tools/terminal_palette.py emit --target mod-palette). A role pair keeps an
// Oklab distance of at least 0.10 under simulated protan, deutan and tritan
// vision (Machado 2009 at severities 0.1 to 1.0, Brettel 1997, Viénot 1999
// for protan and deutan), with text at 7:1 or more on black under each
// (comments 4.5:1); bold keywords and italic
// comments add a cue that does not depend on hue. Under achromatopsia the
// roles differ by lightness alone, and several pairs fall below 0.01.
export const ROLES = {
  keyword: {
    color: "#48b1ff",
    bold: true
  },
  type: {
    color: "#6efdff"
  },
  function: {
    color: "#fabf00"
  },
  string: {
    color: "#ed8b4b"
  },
  number: {
    color: "#a792b1"
  },
  constant: {
    color: "#dfeea0"
  },
  comment: {
    color: "#747870",
    italic: true
  },
  plain: {
    color: "#b0c3c2"
  }
} as const

export type Role = keyof typeof ROLES
export type Token = readonly [Role, string]
type Rule = readonly [RegExp, Role | ((m: RegExpExecArray, src: string, end: number) => Role)]

const g = (m: RegExpExecArray, k: number): string => m[k] ?? ''

const words = (s: string): ReadonlySet<string> => new Set(s.split(/\s+/).filter(Boolean))

const IDENT = /[A-Za-z_$][\w$]*/y

function identRole(word: string, src: string, end: number, kw: ReadonlySet<string>, consts: ReadonlySet<string>, types: ReadonlySet<string>): Role {
  if (kw.has(word)) return 'keyword'
  if (consts.has(word)) return 'constant'
  if (types.has(word)) return 'type'
  if (/^[A-Z][A-Z0-9_]+$/.test(word)) return 'constant'
  if (/^[A-Z]/.test(word)) return 'type'
  const rest = src.slice(end, end + 64)
  if (/^!?\s*\(/.test(rest) || /^::<[^>]*>\s*\(/.test(rest)) return 'function'
  return 'plain'
}

type Lang = {
  comments: RegExp[]
  strings: RegExp[]
  kw: ReadonlySet<string>
  consts: ReadonlySet<string>
  types: ReadonlySet<string>
  extra?: Rule[]
  caseFold?: boolean
}

const NUMBER = /(?:0[xX][\da-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?)(?:[a-zA-Z_][\w]*)?/y
const DQ = /"(?:\\.|[^"\\\n])*"?/y
const SQ = /'(?:\\.|[^'\\\n])*'?/y
const BT = /`(?:\\.|[^`\\])*`?/y
const LINE_SLASH = /\/\/[^\n]*/y
const BLOCK = /\/\*[\s\S]*?(?:\*\/|$)/y
const LINE_HASH = /#[^\n]*/y
const LINE_DASH = /--[^\n]*/y

const C_FAMILY_KW = 'auto break case catch char class const constexpr continue default delete do double else enum explicit extern final float for friend goto if inline int long mutable namespace new noexcept operator override private protected public register return short signed sizeof static struct switch template this throw try typedef typename union unsigned using virtual void volatile while'
const LANGS: Record<string, Lang> = {
  js: {
    comments: [LINE_SLASH, BLOCK], strings: [DQ, SQ, BT],
    kw: words('as async await break case catch class const continue debugger default delete do else enum export extends finally for from function get if implements import in instanceof interface let new of package private protected public readonly return satisfies set static super switch this throw try type typeof var void while with yield declare abstract namespace keyof infer is asserts'),
    consts: words('true false null undefined NaN Infinity'),
    types: words('string number boolean any unknown never object bigint symbol Array Promise Record Map Set'),
    extra: [[/@[A-Za-z_][\w.]*/y, 'function']],
  },
  rust: {
    comments: [LINE_SLASH, BLOCK], strings: [/b?r#*"[\s\S]*?"#*/y, /b?"(?:\\.|[^"\\])*"?/y, /b?'(?:\\.|[^'\\\n])'/y],
    kw: words('as async await break const continue crate dyn else enum extern fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait type unsafe use where while macro_rules'),
    consts: words('true false None'),
    types: words('i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize f32 f64 bool char str'),
    extra: [[/#!?\[[^\]\n]*\]/y, 'keyword'], [/'[a-z_]\w*\b(?!')/y, 'type']],
  },
  go: {
    comments: [LINE_SLASH, BLOCK], strings: [DQ, BT, SQ],
    kw: words('break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var'),
    consts: words('true false nil iota'),
    types: words('int int8 int16 int32 int64 uint uint8 uint16 uint32 uint64 uintptr float32 float64 complex64 complex128 string bool byte rune error any'),
  },
  c: {
    comments: [LINE_SLASH, BLOCK], strings: [DQ, SQ],
    kw: words(C_FAMILY_KW + ' alignas alignof co_await co_return co_yield concept consteval constinit decltype requires static_assert thread_local restrict _Bool _Atomic'),
    consts: words('true false NULL nullptr'),
    types: words('bool size_t ssize_t int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t uintptr_t std string vector'),
    extra: [[/#\s*[a-z]+/y, 'keyword'], [/<[\w./]+\.h(?:pp)?>/y, 'string']],
  },
  java: {
    comments: [LINE_SLASH, BLOCK], strings: [/"""[\s\S]*?(?:"""|$)/y, DQ, SQ],
    kw: words('abstract assert break case catch class const continue default do else enum extends final finally for goto if implements import instanceof interface native new package private protected public record return sealed permits static strictfp super switch synchronized this throw throws transient try var void volatile while yield fun val when object companion data inline internal open override suspend lateinit by in is as typealias func let guard struct protocol extension import self init deinit mutating where namespace using async await foreach readonly ref out'),
    consts: words('true false null nil'),
    types: words('int long short byte char boolean float double void String Int Long Double Float Boolean Unit Any'),
    extra: [[/@[A-Za-z_][\w.]*/y, 'function']],
  },
  python: {
    comments: [LINE_HASH], strings: [/[rRbBfFuU]{0,2}"""[\s\S]*?(?:"""|$)/y, /[rRbBfFuU]{0,2}'''[\s\S]*?(?:'''|$)/y, /[rRbBfFuU]{0,2}"(?:\\.|[^"\\\n])*"?/y, /[rRbBfFuU]{0,2}'(?:\\.|[^'\\\n])*'?/y],
    kw: words('and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield match case type'),
    consts: words('True False None self cls NotImplemented Ellipsis'),
    types: words('int str float bool list dict set tuple bytes object complex frozenset'),
    extra: [[/@[A-Za-z_][\w.]*/y, 'function']],
  },
  ruby: {
    comments: [LINE_HASH], strings: [DQ, SQ],
    kw: words('alias and begin break case class def defined do else elsif end ensure for if in module next not or redo rescue retry return self super then undef unless until when while yield require attr_accessor attr_reader'),
    consts: words('true false nil'), types: words(''),
    extra: [[/:[A-Za-z_]\w*/y, 'constant'], [/@{1,2}[A-Za-z_]\w*/y, 'type']],
  },
  lua: {
    comments: [/--\[\[[\s\S]*?(?:\]\]|$)/y, LINE_DASH], strings: [DQ, SQ, /\[\[[\s\S]*?(?:\]\]|$)/y],
    kw: words('and break do else elseif end for function goto if in local not or repeat return then until while'),
    consts: words('true false nil'), types: words(''),
  },
  sql: {
    comments: [LINE_DASH, BLOCK], strings: [SQ, DQ], caseFold: true,
    kw: words('select from where and or not insert into values update set delete create table index view drop alter add column primary key foreign references join left right inner outer full on group by order having limit offset union all distinct as case when then else end in is like between exists with returning default constraint unique check begin commit rollback transaction asc desc'),
    consts: words('true false null'),
    types: words('int integer bigint smallint text varchar char boolean real double precision numeric decimal date timestamp timestamptz json jsonb uuid serial blob'),
  },
  shell: {
    comments: [/(?<=^|[\s;])#[^\n]*/y], strings: [DQ, SQ],
    kw: words('if then else elif fi case esac for select while until do done in function time return local export readonly declare typeset unset set shift trap exit break continue source alias'),
    consts: words('true false'), types: words(''),
    extra: [[/\$\{[^}\n]*\}|\$[A-Za-z_]\w*|\$[0-9@#?*!$-]/y, 'constant'], [/(?<=\s)--?[A-Za-z0-9][\w-]*/y, 'type']],
  },
  lean: {
    comments: [/--[^\n]*/y, /\/-[\s\S]*?(?:-\/|$)/y], strings: [DQ],
    kw: words('def theorem lemma example abbrev structure class instance where fun let have show by from at with match if then else do namespace end section variable open import universe inductive axiom noncomputable private protected deriving calc exact intro apply rw simp omega decide'),
    consts: words('True False rfl'), types: words('Nat Int Prop Type Sort Real List Bool'),
  },
}
const ALIASES: Record<string, string> = {
  js: 'js', javascript: 'js', jsx: 'js', mjs: 'js', cjs: 'js', ts: 'js', typescript: 'js', tsx: 'js',
  rust: 'rust', rs: 'rust', go: 'go', golang: 'go',
  c: 'c', h: 'c', cpp: 'c', 'c++': 'c', cc: 'c', cxx: 'c', hpp: 'c', cuda: 'c', objc: 'c',
  java: 'java', kotlin: 'java', kt: 'java', swift: 'java', cs: 'java', csharp: 'java', scala: 'java', dart: 'java', groovy: 'java',
  python: 'python', py: 'python', python3: 'python', pyi: 'python',
  ruby: 'ruby', rb: 'ruby', lua: 'lua', sql: 'sql', postgresql: 'sql', sqlite: 'sql', mysql: 'sql',
  sh: 'shell', bash: 'shell', zsh: 'shell', shell: 'shell', console: 'shell', fish: 'shell', ksh: 'shell', dash: 'shell',
  lean: 'lean', lean4: 'lean',
}

function lexCode(src: string, lang: Lang): Token[] {
  const out: Token[] = []
  let plain = ''
  const flush = () => { if (plain) { out.push(['plain', plain]); plain = '' } }
  const push = (role: Role, text: string) => { flush(); out.push([role, text]) }
  let i = 0
  scan: while (i < src.length) {
    for (const re of lang.comments) { re.lastIndex = i; const m = re.exec(src); if (m && m[0]) { push('comment', m[0]); i += m[0].length; continue scan } }
    for (const re of lang.strings) { re.lastIndex = i; const m = re.exec(src); if (m && m[0]) { push('string', m[0]); i += m[0].length; continue scan } }
    for (const [re, role] of lang.extra ?? []) { re.lastIndex = i; const m = re.exec(src); if (m && m[0]) { push(typeof role === 'function' ? role(m, src, i + m[0].length) : role, m[0]); i += m[0].length; continue scan } }
    const prev = i > 0 ? src[i - 1] : ''
    if (/\d/.test(src.charAt(i)) && !/[\w$]/.test(prev ?? '')) { NUMBER.lastIndex = i; const m = NUMBER.exec(src); if (m) { push('number', m[0]); i += m[0].length; continue } }
    IDENT.lastIndex = i
    const id = IDENT.exec(src)
    if (id) {
      const w = lang.caseFold ? id[0].toLowerCase() : id[0]
      const role = identRole(w, src, i + id[0].length, lang.kw, lang.consts, lang.types)
      if (role === 'plain') plain += id[0]; else push(role, id[0])
      i += id[0].length
      continue
    }
    plain += src[i]
    i += 1
  }
  flush()
  return out
}

function lexJson(src: string): Token[] {
  const out: Token[] = []
  const re = /("(?:\\.|[^"\\])*")(\s*:)?|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false|null)\b|(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|([^"\d\-tfn/]+|[\s\S])/g
  for (let m = re.exec(src); m; m = re.exec(src)) {
    if (m[1]) { out.push([m[2] ? 'type' : 'string', m[1]]); if (m[2]) out.push(['plain', m[2]]) }
    else if (m[3]) out.push(['number', m[3]])
    else if (m[4]) out.push(['constant', m[4]])
    else if (m[5]) out.push(['comment', m[5]])
    else out.push(['plain', m[0]])
  }
  return out
}

function scalarRole(v: string): Role {
  const t = v.trim()
  if (/^(true|false|null|yes|no|on|off|~)$/i.test(t)) return 'constant'
  if (/^-?\d[\d_]*(\.\d+)?([eE][+-]?\d+)?$/.test(t)) return 'number'
  if (/^['"]/.test(t)) return 'string'
  if (/^[&*][\w-]+$/.test(t)) return 'constant'
  return 'string'
}

function lexLines(src: string, line: (l: string) => Token[]): Token[] {
  const out: Token[] = []
  const lines = src.split('\n')
  lines.forEach((l, k) => { out.push(...line(l)); if (k < lines.length - 1) out.push(['plain', '\n']) })
  return out
}

function yamlLine(l: string): Token[] {
  const hash = l.search(/(^|\s)#/)
  const body = hash >= 0 ? l.slice(0, hash) : l
  const tail: Token[] = hash >= 0 ? [['comment', l.slice(hash)]] : []
  if (/^\s*(---|\.\.\.)\s*$/.test(body)) return [['keyword', body], ...tail]
  const m = /^(\s*(?:-\s+)?)([^:\s][^:]*?)(:)(\s+|$)(.*)$/.exec(body)
  if (m) {
    const out: Token[] = [['plain', g(m, 1)], ['type', g(m, 2)], ['plain', g(m, 3) + g(m, 4)]]
    if (m[5]) out.push(...(/^[[{]/.test(m[5].trim()) ? lexJson(m[5]) : [[scalarRole(m[5]), m[5]] as Token]))
    return [...out, ...tail]
  }
  const d = /^(\s*-\s+)(.*)$/.exec(body)
  if (d) return [['keyword', g(d, 1)], [scalarRole(g(d, 2)), g(d, 2)], ...tail]
  return [['plain', body], ...tail]
}

function tomlLine(l: string): Token[] {
  if (/^\s*[#;]/.test(l)) return [['comment', l]]
  const sec = /^(\s*)(\[\[?[^\]]*\]\]?)(.*)$/.exec(l)
  if (sec) return [['plain', g(sec, 1)], ['keyword', g(sec, 2)], ['comment', g(sec, 3)]]
  const kv = /^(\s*)([^=]+?)(\s*=\s*)(.*)$/.exec(l)
  if (kv) {
    const rhs = g(kv, 4)
    const hash = rhs.search(/\s#/)
    const val = hash >= 0 ? rhs.slice(0, hash) : rhs
    const rest: Token[] = hash >= 0 ? [['comment', rhs.slice(hash)]] : []
    const vt = /^[[{]/.test(val.trim()) ? lexJson(val) : [[scalarRole(val), val] as Token]
    return [['plain', g(kv, 1)], ['type', g(kv, 2)], ['plain', g(kv, 3)], ...vt, ...rest]
  }
  return [['plain', l]]
}

function inlineMd(s: string): Token[] {
  const out: Token[] = []
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*|__[^_]+__)|(\[[^\]]+\])(\([^)]*\))?|([^`*_[]+|[\s\S])/g
  for (let m = re.exec(s); m; m = re.exec(s)) {
    if (m[1]) out.push(['string', m[1]])
    else if (m[2]) out.push(['constant', m[2]])
    else if (m[3]) { out.push(['type', m[3]]); if (m[4]) out.push(['comment', m[4]]) }
    else out.push(['plain', m[0]])
  }
  return out
}

function lexMarkdown(src: string): Token[] {
  let fenced = false
  return lexLines(src, (l): Token[] => {
    if (/^\s*(```|~~~)/.test(l)) { fenced = !fenced; return [['comment', l]] }
    if (fenced) return [['string', l]]
    const h = /^(#{1,6}\s.*)$/.exec(l)
    if (h) return [['keyword', g(h, 1)]]
    if (/^\s*>/.test(l)) return [['comment', l]]
    const li = /^(\s*(?:[-*+]|\d+[.)])\s+)(.*)$/.exec(l)
    if (li) return [['function', g(li, 1)], ...inlineMd(g(li, 2))]
    if (/^\s*([-*_])\s*(\1\s*){2,}$/.test(l)) return [['comment', l]]
    return inlineMd(l)
  })
}

function lexDiff(src: string): Token[] {
  return lexLines(src, l => {
    if (/^(diff |index |--- |\+\+\+ )/.test(l)) return [['comment', l]]
    if (l.startsWith('@@')) return [['number', l]]
    if (l.startsWith('+')) return [['keyword', l]]
    if (l.startsWith('-')) return [['string', l]]
    return [['plain', l]]
  })
}

function lexMarkup(src: string): Token[] {
  const out: Token[] = []
  const re = /(<!--[\s\S]*?(?:-->|$))|(<\/?[\w:.-]+)|([\w:.-]+)(?==)|("[^"]*"|'[^']*')|(&[#\w]+;)|(\/?>)|([^<"'&\w>/]+|[\s\S])/g
  let inTag = false
  for (let m = re.exec(src); m; m = re.exec(src)) {
    if (m[1]) out.push(['comment', m[1]])
    else if (m[2]) { out.push(['keyword', m[2]]); inTag = true }
    else if (m[3] && inTag) out.push(['type', m[3]])
    else if (m[4] && inTag) out.push(['string', m[4]])
    else if (m[5]) out.push(['constant', m[5]])
    else if (m[6]) { out.push(['keyword', m[6]]); inTag = false }
    else out.push(['plain', m[0]])
  }
  return out
}

function lexCss(src: string): Token[] {
  const out: Token[] = []
  const re = /(\/\*[\s\S]*?(?:\*\/|$))|(@[\w-]+)|("[^"]*"|'[^']*')|(--?[\w-]+|[a-zA-Z-]+)(?=\s*:)|(#[\da-fA-F]{3,8}\b)|(-?\d*\.?\d+(?:[a-z%]+)?)|([.#][\w-]+)|([\s\S])/g
  for (let m = re.exec(src); m; m = re.exec(src)) {
    if (m[1]) out.push(['comment', m[1]])
    else if (m[2]) out.push(['keyword', m[2]])
    else if (m[3]) out.push(['string', m[3]])
    else if (m[4]) out.push(['type', m[4]])
    else if (m[5]) out.push(['constant', m[5]])
    else if (m[6]) out.push(['number', m[6]])
    else if (m[7]) out.push(['function', m[7]])
    else out.push(['plain', m[0]])
  }
  return out
}

export function tokenize(language: string, source: string): Token[] | null {
  const lang = language.toLowerCase()
  if (lang === 'json' || lang === 'jsonc' || lang === 'json5' || lang === 'jsonl' || lang === 'geojson') return lexJson(source)
  if (lang === 'yaml' || lang === 'yml') return lexLines(source, yamlLine)
  if (lang === 'toml' || lang === 'ini' || lang === 'cfg' || lang === 'conf' || lang === 'properties' || lang === 'editorconfig') return lexLines(source, tomlLine)
  if (lang === 'markdown' || lang === 'md' || lang === 'mdx') return lexMarkdown(source)
  if (lang === 'diff' || lang === 'patch' || lang === 'udiff') return lexDiff(source)
  if (lang === 'html' || lang === 'xml' || lang === 'svg' || lang === 'xhtml' || lang === 'vue' || lang === 'plist') return lexMarkup(source)
  if (lang === 'css' || lang === 'scss' || lang === 'less') return lexCss(source)
  const family = ALIASES[lang]
  const spec = family ? LANGS[family] : undefined
  return spec ? lexCode(source, spec) : null
}

export function toLines(tokens: readonly Token[]): Token[][] {
  const lines: Token[][] = [[]]
  for (const [role, text] of tokens) {
    const parts = text.split('\n')
    parts.forEach((p, k) => {
      if (k > 0) lines.push([])
      if (p) lines[lines.length - 1]?.push([role, p.replace(/\t/g, '    ')])
    })
  }
  if (lines.length > 1 && lines[lines.length - 1]?.length === 0) lines.pop()
  return lines
}

export const register: Register = on => {
  on('ui.render', { component: 'CodeBlock' }, ($, e, next) => {
    if (!e.props.isClosed) return next(e)
    const tokens = tokenize(e.props.language, e.props.source)
    if (!tokens) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const lines = toLines(tokens)
    return (
      <Box flexDirection="column">
        {lines.map(line => (
          <Text>
            {line.length === 0
              ? ' '
              : line.map(([role, text]) => {
                  const style = ROLES[role] as { color: string; bold?: boolean; italic?: boolean }
                  return (
                    <Text color={style.color} weight={style.bold ? 'bold' : undefined} italic={style.italic}>
                      {text}
                    </Text>
                  )
                })}
          </Text>
        ))}
      </Box>
    )
  })
}
