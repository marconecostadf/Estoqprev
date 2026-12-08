import { doisNomes } from '../formatos'

test('mostra só os dois primeiros nomes do operador', () => {
  expect(doisNomes('Maria Aparecida Souza Lima')).toBe('Maria Aparecida')
  expect(doisNomes('João da Silva Santos')).toBe('João da Silva')
  expect(doisNomes('Ana dos Santos')).toBe('Ana dos Santos')
  expect(doisNomes('Carlos Souza')).toBe('Carlos Souza')
  expect(doisNomes('  Pedro  ')).toBe('Pedro')
  expect(doisNomes(null)).toBe(null)
})
