# openperception-code

Recolors each closed fenced code block in a Claude Code reply, in the terminal,
by token role: keyword (bold), type, function, string, number, constant,
comment (italic) and plain text. The colors come from the OpenPerception
`tokens/terminal/mod-palette.json`, whose role pairs keep an Oklab distance of
at least 0.10 under simulated protan, deutan and tritan vision on a black
background (Machado 2009 at severities 0.1 to 1.0, Brettel 1997 and Viénot
1999 for protan and deutan), with text contrast of 7:1 or more under each
simulation (4.5:1 for comments). Under
achromatopsia the roles differ by lightness alone, and several pairs come
close to equal. Languages the lexer does not know fall through to Claude Code's own
rendering. Covered: JavaScript and TypeScript, Rust, Go, C and C++, Java,
Kotlin, Swift, C#, Python, Ruby, Lua, SQL, shell, Lean, JSON, YAML, TOML and
INI, Markdown, diff, HTML and XML, and CSS.
