import { expect, test } from 'claude-code/testing'

import { tokenize, toLines } from './register'

const roleOf = (lang: string, src: string, text: string) =>
  tokenize(lang, src)?.find(([, t]) => t === text)?.[0]

test('python roles', async () => {
  const src = 'def f(x):  # note\n    return "s" + str(42) if x else None'
  expect(roleOf('python', src, 'def')).toBe('keyword')
  expect(roleOf('python', src, 'f')).toBe('function')
  expect(roleOf('python', src, '# note')).toBe('comment')
  expect(roleOf('python', src, '"s"')).toBe('string')
  expect(roleOf('python', src, '42')).toBe('number')
  expect(roleOf('python', src, 'None')).toBe('constant')
  expect(roleOf('python', src, 'str')).toBe('type')
})

test('comments and numbers take different roles', async () => {
  const src = 'let n = 7; // seven'
  expect(roleOf('ts', src, '7')).toBe('number')
  expect(roleOf('ts', src, '// seven')).toBe('comment')
})

test('json keys, strings and literals', async () => {
  const src = '{"name": "probe", "n": 42, "ok": true, "none": null}'
  expect(roleOf('json', src, '"name"')).toBe('type')
  expect(roleOf('json', src, '"probe"')).toBe('string')
  expect(roleOf('json', src, '42')).toBe('number')
  expect(roleOf('json', src, 'true')).toBe('constant')
})

test('markdown headings, inline code and lists', async () => {
  const src = '# Title\n- item with `code` and **bold**'
  expect(roleOf('markdown', src, '# Title')).toBe('keyword')
  expect(roleOf('md', src, '`code`')).toBe('string')
  expect(roleOf('md', src, '- ')).toBe('function')
})

test('yaml and toml keys', async () => {
  expect(roleOf('yaml', 'key: value\nflag: true', 'key')).toBe('type')
  expect(roleOf('yaml', 'key: value\nflag: true', 'true')).toBe('constant')
  expect(roleOf('yaml', 'list: [1, "a"]', '1')).toBe('number')
  expect(roleOf('toml', '[package]\nname = "x"', '[package]')).toBe('keyword')
  expect(roleOf('toml', '[package]\nname = "x"', 'name')).toBe('type')
})

test('rust lifetimes, macros and attributes', async () => {
  const src = '#[derive(Debug)]\nfn f<\'a>(x: &\'a str) { println!("{x}"); }'
  expect(roleOf('rust', src, '#[derive(Debug)]')).toBe('keyword')
  expect(roleOf('rust', src, 'println')).toBe('function')
  expect(roleOf('rust', src, "'a")).toBe('type')
})

test('an unknown language falls through to the engine', async () => {
  expect(tokenize('brainfuck', '+++')).toBe(null)
})

test('lines keep blank rows and drop the final newline', async () => {
  const lines = toLines([['plain', 'a\n\nb\n']])
  expect(lines.length).toBe(3)
  expect(lines[1]?.length).toBe(0)
})

test('the mod draws a closed python block in its own tree', async ($, on) => {
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
  const ui = await $.ui.mount({
    plugin: 'openperception-code',
    surface: 'terminal',
    component: 'CodeBlock',
    props: { language: 'python', source: 'def f():\n    return 1', isClosed: true },
  })
  const row = await ui.find({ type: 'Text', text: /return/ })
  expect(row?.text).toBe('    return 1')
  await ui.unmount()
})
