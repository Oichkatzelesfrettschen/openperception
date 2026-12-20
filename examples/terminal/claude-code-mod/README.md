# openperception-code

Recolors each closed fenced code block in a Claude Code reply, in the terminal,
by token role: keyword (bold), type, function, string, number, constant,
comment (italic) and plain text. The colors come from the OpenPerception
`tokens/terminal/mod-palette.json`, whose role pairs keep an Oklab distance of
at least 0.10 under simulated protan, deutan and tritan vision on a black
background. Languages the lexer does not know fall through to Claude Code's own
rendering. Covered: JavaScript and TypeScript, Rust, Go, C and C++, Java,
Kotlin, Swift, C#, Python, Ruby, Lua, SQL, shell, Lean, JSON, YAML, TOML and
INI, Markdown, diff, HTML and XML, and CSS.
